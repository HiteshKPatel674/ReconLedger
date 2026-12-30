from decimal import Decimal
from django.db import transaction
from django.utils import timezone
from .models import Invoice, InvoiceItem, InvoiceStatus
from customers.models import Merchant, Customer
from common.services import FinancialAuditService
from reconciliation.tasks import run_reconciliation_task
import uuid

def _lock_invoice(invoice: Invoice) -> Invoice:
    """Reload the current invoice state under the transaction's row lock."""
    return Invoice.objects.select_for_update().select_related('merchant').get(pk=invoice.pk)


def calculate_invoice_totals(invoice: Invoice) -> Invoice:
    items = invoice.items.all()
    subtotal = sum((item.quantity * item.unit_price for item in items), Decimal('0.00'))
    total = subtotal + invoice.tax_amount - invoice.discount_amount
    
    if total < Decimal('0.00'):
        raise ValueError("Total amount cannot be negative")
        
    invoice.subtotal = subtotal
    invoice.total_amount = total
    return invoice

@transaction.atomic
def create_invoice(merchant: Merchant, customer: Customer, invoice_data: dict, items_data: list, status: str = InvoiceStatus.ISSUED) -> Invoice:
    if customer.merchant != merchant:
        raise ValueError("Customer does not belong to this merchant")

    if not items_data:
        raise ValueError("Invoice must have at least one item")

    # Validate and calculate the prospective total before creating any rows.
    # InvoiceItem.save() recalculates Invoice totals, whose database constraint
    # rejects negative totals before the old post-save ValueError could run.
    tax_amount = Decimal(str(invoice_data.get('tax_amount', '0.00')))
    discount_amount = Decimal(str(invoice_data.get('discount_amount', '0.00')))
    if tax_amount < 0 or discount_amount < 0:
        raise ValueError("Tax and discount cannot be negative")

    validated_items = []
    subtotal = Decimal('0.00')
    for item_data in items_data:
        quantity = Decimal(str(item_data['quantity']))
        unit_price = Decimal(str(item_data['unit_price']))
        if quantity <= 0 or unit_price < 0:
            raise ValueError("Invalid quantity or unit price")
        validated_items.append((item_data, quantity, unit_price))
        subtotal += quantity * unit_price

    if subtotal + tax_amount - discount_amount < Decimal('0.00'):
        raise ValueError("Total amount cannot be negative")
        
    invoice_number = invoice_data.get('invoice_number')
    if not invoice_number:
        # Simplistic unique-enough invoice number generation for prototype
        invoice_number = f"INV-{uuid.uuid4().hex[:6].upper()}"
        
    invoice = Invoice(
        merchant=merchant,
        customer=customer,
        invoice_number=invoice_number,
        tax_amount=tax_amount,
        discount_amount=discount_amount,
        due_date=invoice_data.get('due_date'),
        notes=invoice_data.get('notes', ''),
        currency=merchant.currency,
        status=status,
    )
    
    if status == InvoiceStatus.ISSUED:
        invoice.issue_date = timezone.now().date()
        
    invoice.save()
    
    FinancialAuditService.record(
        event_type='INVOICE_CREATED',
        entity_type='INVOICE',
        entity_id=invoice.id,
        merchant=merchant
    )
    
    for item_data, quantity, unit_price in validated_items:
        InvoiceItem.objects.create(
            invoice=invoice,
            name=item_data['name'],
            description=item_data.get('description', ''),
            quantity=quantity,
            unit_price=unit_price
        )
        
    invoice = calculate_invoice_totals(invoice)
    invoice.save()
    
    if status == InvoiceStatus.ISSUED:
        transaction.on_commit(
            lambda merchant_id=merchant.id: run_reconciliation_task.delay(merchant_id),
            robust=True,
        )
        
    return invoice

def get_invoice_for_merchant(merchant: Merchant, invoice_id) -> Invoice:
    return Invoice.objects.get(merchant=merchant, id=invoice_id)

@transaction.atomic
def update_invoice(invoice: Invoice, update_data: dict) -> Invoice:
    invoice = _lock_invoice(invoice)
    if invoice.status != InvoiceStatus.DRAFT:
        raise ValueError("Cannot update an invoice that is not in DRAFT status")
        
    if 'tax_amount' in update_data:
        invoice.tax_amount = Decimal(str(update_data['tax_amount']))
    if 'discount_amount' in update_data:
        invoice.discount_amount = Decimal(str(update_data['discount_amount']))
    if 'due_date' in update_data:
        invoice.due_date = update_data['due_date']
    if 'notes' in update_data:
        invoice.notes = update_data['notes']
        
    if invoice.tax_amount < 0 or invoice.discount_amount < 0:
        raise ValueError("Tax and discount cannot be negative")
        
    invoice = calculate_invoice_totals(invoice)
    invoice.save()
    return invoice

@transaction.atomic
def issue_invoice(invoice: Invoice) -> Invoice:
    invoice = _lock_invoice(invoice)
    if invoice.status != InvoiceStatus.DRAFT:
        raise ValueError("Only DRAFT invoices can be issued")
    
    invoice.status = InvoiceStatus.ISSUED
    invoice.issue_date = timezone.now().date()
    invoice.save()
    
    FinancialAuditService.record(
        event_type='INVOICE_ISSUED',
        entity_type='INVOICE',
        entity_id=invoice.id,
        merchant=invoice.merchant
    )
    
    transaction.on_commit(
        lambda merchant_id=invoice.merchant_id: run_reconciliation_task.delay(merchant_id),
        robust=True,
    )
    
    return invoice

@transaction.atomic
def cancel_invoice(invoice: Invoice) -> Invoice:
    invoice = _lock_invoice(invoice)
    if invoice.status not in [InvoiceStatus.DRAFT, InvoiceStatus.ISSUED, InvoiceStatus.OVERDUE]:
        raise ValueError("Invoice cannot be cancelled from current status")
        
    invoice.status = InvoiceStatus.CANCELLED
    invoice.save()
    
    FinancialAuditService.record(
        event_type='INVOICE_CANCELLED',
        entity_type='INVOICE',
        entity_id=invoice.id,
        merchant=invoice.merchant
    )
    return invoice

@transaction.atomic
def mark_overdue(invoice: Invoice) -> Invoice:
    invoice = _lock_invoice(invoice)
    if invoice.status != InvoiceStatus.ISSUED:
        raise ValueError("Only ISSUED invoices can be marked overdue")
        
    invoice.status = InvoiceStatus.OVERDUE
    invoice.save()
    
    FinancialAuditService.record(
        event_type='INVOICE_OVERDUE',
        entity_type='INVOICE',
        entity_id=invoice.id,
        merchant=invoice.merchant
    )
    return invoice

@transaction.atomic
def mark_paid(invoice: Invoice) -> Invoice:
    invoice = _lock_invoice(invoice)
    if invoice.status not in [InvoiceStatus.ISSUED, InvoiceStatus.OVERDUE]:
        raise ValueError("Only ISSUED or OVERDUE invoices can be marked paid")
        
    invoice.status = InvoiceStatus.PAID
    invoice.save()
    
    FinancialAuditService.record(
        event_type='INVOICE_PAID',
        entity_type='INVOICE',
        entity_id=invoice.id,
        merchant=invoice.merchant
    )
    return invoice

@transaction.atomic
def delete_invoice(invoice: Invoice):
    # Use the same invoice-row serialization point as payment ingestion and
    # reconciliation before checking linked applications. This also avoids
    # relying on SET_NULL to detach a payment that is protected by the
    # applied-requires-invoice database constraint.
    invoice = Invoice.objects.select_for_update().get(pk=invoice.pk)

    if invoice.status != InvoiceStatus.DRAFT:
        raise ValueError("Only DRAFT invoices can be deleted. Cancel issued invoices instead.")

    from payments.models import PaymentTransaction
    if PaymentTransaction.objects.filter(
        invoice_id=invoice.pk,
        applied_amount__gt=Decimal("0.00"),
    ).exists():
        raise ValueError("Cannot delete an invoice with applied payment history.")

    invoice.delete()
