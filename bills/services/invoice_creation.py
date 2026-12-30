from decimal import Decimal
from django.db import transaction
from django.utils import timezone
from bills.models import HandwrittenBill, BillStatus
from invoices.models import Invoice, InvoiceItem
from customers.models import Customer
from .validation import _get_val

@transaction.atomic
def create_invoice_from_bill(bill: HandwrittenBill) -> Invoice:
    if bill.status != BillStatus.VALIDATED:
        raise ValueError("Cannot create an invoice from a bill that is not VALIDATED.")
        
    data = bill.extracted_data
    merchant = bill.merchant
    
    invoice_num_str = _get_val(data, 'invoice_number')
    if not invoice_num_str:
        raise ValueError("Cannot create invoice: Missing invoice number in extracted data.")
        
    # Check for duplicate invoice
    # We must lock or just rely on the unique constraint (merchant, invoice_number) which will throw IntegrityError.
    # We'll explicitly check to provide a cleaner error.
    if Invoice.objects.filter(merchant=merchant, invoice_number=invoice_num_str).exists():
        raise ValueError(f"Duplicate invoice: Invoice number '{invoice_num_str}' already exists for this merchant.")
        
    # Customer resolution logic
    # If the bill already has a customer assigned (maybe during manual review), use it
    # Else, try to resolve it from the extracted data
    resolved_customer = bill.customer
    
    if not resolved_customer:
        cust_data = data.get('customer', {})
        phone = cust_data.get('phone_number')
        email = cust_data.get('email')
        
        if phone:
            resolved_customer = Customer.objects.filter(merchant=merchant, phone_number=phone).first()
        elif email:
            resolved_customer = Customer.objects.filter(merchant=merchant, email=email).first()
            
    if not resolved_customer:
        # User requested: "do not automatically create a customer... prefer customer = NULL and status = REVIEW_REQUIRED"
        # However, at this point, if it's already VALIDATED, what do we do?
        # Invoice requires a customer. Let's raise an error or create a generic customer?
        # "Invoice requires a customer". In invoices.models, customer is NOT null.
        raise ValueError("Cannot create invoice: Customer could not be resolved. Please manually assign a customer to the bill before creating the invoice.")
        
    # Create the Invoice
    # Safely get tax/discount if available
    tax_str = _get_val(data, 'tax_amount') or '0'
    discount_str = _get_val(data, 'discount_amount') or '0'
    
    invoice = Invoice.objects.create(
        merchant=merchant,
        customer=resolved_customer,
        invoice_number=invoice_num_str,
        tax_amount=Decimal(str(tax_str)),
        discount_amount=Decimal(str(discount_str)),
        currency=data.get('currency', 'INR'),
        issue_date=timezone.now().date(),
        due_date=timezone.now().date()
    )
    
    # Create Items
    items = data.get('items', [])
    for item in items:
        qty = Decimal(str(item.get('quantity', '1')))
        price = Decimal(str(item.get('unit_price', '0')))
        
        InvoiceItem.objects.create(
            invoice=invoice,
            name=item.get('name', 'Unknown Item'),
            description=item.get('description', ''),
            quantity=qty,
            unit_price=price
        )
        
    # Re-fetch and re-calculate totals using the authoritative logic
    # Actually, InvoiceItem.save() automatically triggers invoice.save() with recalculated subtotal and total_amount.
    # We just need to refresh it.
    invoice.refresh_from_db()
    
    # Update Bill
    bill.invoice = invoice
    bill.status = BillStatus.INVOICE_CREATED
    bill.save(update_fields=['invoice', 'status', 'updated_at'])
    
    return invoice
