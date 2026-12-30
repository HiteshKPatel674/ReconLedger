import uuid
import base64
import qrcode
from io import BytesIO
from decimal import Decimal, InvalidOperation
from urllib.parse import quote, urlencode
from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone
from .models import PaymentRequest, PaymentTransaction, PaymentRequestStatus, PaymentTransactionStatus, PaymentSource, Refund, RefundStatus
from customers.models import Merchant, Customer
from invoices.models import Invoice, InvoiceStatus
from notifications.services import create_notification
from notifications.models import NotificationType
from .ingestion import PaymentIngestionService
from .balances import calculate_invoice_balance
from .balances import CAPTURED_STATUSES
from reconciliation.tasks import run_reconciliation_task


@transaction.atomic
def collect_invoice_payment(*, merchant: Merchant, invoice: Invoice, amount: Decimal, payment_method: str, idempotency_key: str, actor=None) -> PaymentTransaction:
    """Record a merchant-confirmed collection against one invoice atomically.

    This operation deliberately records an already received payment (for
    example cash or an externally completed transfer), not a gateway charge.
    Locking the invoice serializes concurrent collection attempts and keeps the
    balance check and canonical ingestion in the same transaction.
    """
    invoice = Invoice.objects.select_for_update().select_related("customer").get(pk=invoice.pk)
    if invoice.merchant_id != merchant.pk:
        raise ValueError("Invoice does not belong to this merchant")
    if invoice.customer_id and invoice.customer.merchant_id != merchant.pk:
        raise ValueError("Invoice customer does not belong to this merchant")
    if invoice.status in (InvoiceStatus.DRAFT, InvoiceStatus.CANCELLED):
        raise ValueError("Payments can only be collected against an issued invoice")
    try:
        amount = Decimal(str(amount))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError("Collection amount must be a valid decimal value")
    if amount != amount.quantize(Decimal("0.01")):
        raise ValueError("Collection amount cannot have more than two decimal places")
    if amount <= Decimal("0.00"):
        raise ValueError("Collection amount must be greater than zero")
    if payment_method not in ("CASH", "UPI", "CARD", "BANK", "OTHER"):
        raise ValueError("Unsupported payment method")
    if not idempotency_key or not str(idempotency_key).strip() or len(str(idempotency_key).strip()) > 100:
        raise ValueError("A valid idempotency key is required")
    idempotency_key = str(idempotency_key).strip()

    reference = f"COL-{idempotency_key}"
    existing = PaymentTransaction.objects.filter(
        merchant=merchant, provider="merchant_recorded", provider_transaction_id=reference,
    ).first()
    if existing:
        return PaymentIngestionService.ingest_transaction(
            merchant=merchant, amount=amount, currency=invoice.currency,
            source=payment_method if payment_method in PaymentSource.values else PaymentSource.OTHER,
            payment_method=payment_method, provider="merchant_recorded",
            provider_transaction_id=reference, transaction_reference=reference,
            target_invoice=invoice,
            metadata={"confirmation_method": "merchant_recorded_collection", "confirmed_by_user_id": str(actor.pk) if actor else None},
        )
    if amount > calculate_invoice_balance(invoice)["outstanding"]:
        raise ValueError("Collection amount exceeds the current outstanding invoice balance")
    tx = PaymentIngestionService.ingest_transaction(
        merchant=merchant,
        amount=amount,
        currency=invoice.currency,
        source=payment_method if payment_method in PaymentSource.values else PaymentSource.OTHER,
        payment_method=payment_method,
        provider="merchant_recorded",
        provider_transaction_id=reference,
        transaction_reference=reference,
        target_invoice=invoice,
        received_at=timezone.now(),
        metadata={
            "confirmation_method": "merchant_recorded_collection",
            "confirmed_by_user_id": str(actor.pk) if actor else None,
        },
    )
    if getattr(tx, "_is_new", False):
        from common.services import FinancialAuditService
        FinancialAuditService.record(
            event_type="INVOICE_PAYMENT_COLLECTED",
            entity_type="PAYMENT",
            entity_id=tx.pk,
            merchant=merchant,
            actor=actor,
            metadata={
                "invoice_id": str(invoice.pk),
                "invoice_number": invoice.invoice_number,
                "amount": str(amount),
                "payment_method": payment_method,
                "reference": reference,
                "confirmation_method": "merchant_recorded_collection",
            },
        )
        transaction.on_commit(
            lambda merchant_id=merchant.pk: run_reconciliation_task.delay(merchant_id),
            robust=True,
        )
    if calculate_invoice_balance(invoice)["outstanding"] == Decimal("0.00") and invoice.status in (InvoiceStatus.ISSUED, InvoiceStatus.OVERDUE):
        from invoices.services import mark_paid
        mark_paid(invoice)
    return tx

def get_successful_payment_total(invoice: Invoice) -> Decimal:
    transactions = PaymentTransaction.objects.filter(invoice=invoice, status__in=CAPTURED_STATUSES)
    return sum((t.amount for t in transactions), Decimal('0.00'))

@transaction.atomic
def create_payment_request(merchant: Merchant, amount: Decimal, customer: Customer = None, invoice: Invoice = None) -> PaymentRequest:
    if amount <= Decimal('0.00'):
        raise ValueError("Amount must be greater than zero")

    if customer and customer.merchant != merchant:
        raise ValueError("Customer does not belong to this merchant")

    if amount < Decimal('0.01'):
        raise ValueError("Payment request amount must be positive")

    if invoice:
        invoice = Invoice.objects.select_for_update().get(pk=invoice.pk)
        if invoice.merchant != merchant:
            raise ValueError("Invoice does not belong to this merchant")
        if invoice.status in (InvoiceStatus.DRAFT, InvoiceStatus.CANCELLED):
            raise ValueError("Payment requests require an issued invoice")
        if invoice.currency != merchant.currency:
            raise ValueError("Invoice currency must match the merchant currency")
        if invoice.customer_id and invoice.customer.merchant_id != merchant.pk:
            raise ValueError("Invoice customer does not belong to this merchant")
        if customer and invoice.customer != customer:
            raise ValueError("Invoice customer does not match the provided customer")
        
        # Determine remaining receivable
        now = timezone.now()
        reserved = PaymentRequest.objects.filter(
            invoice=invoice,
            status__in=[PaymentRequestStatus.CREATED, PaymentRequestStatus.ACTIVE],
        ).filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now)).aggregate(
            total=Sum('amount')
        )['total'] or Decimal('0.00')
        remaining_amount = max(Decimal('0.00'), calculate_invoice_balance(invoice)["outstanding"] - reserved)
        
        if amount > remaining_amount:
            raise ValueError(f"Requested amount ({amount}) exceeds remaining invoice balance ({remaining_amount})")

    reference = f"PREQ-{uuid.uuid4().hex[:10].upper()}"
    
    payment_request = PaymentRequest.objects.create(
        merchant=merchant,
        customer=customer,
        invoice=invoice,
        amount=amount,
        currency=merchant.currency,
        reference=reference,
        status=PaymentRequestStatus.CREATED
    )
    return payment_request

def generate_payment_request_qr_uri(payment_request: PaymentRequest) -> str:
    merchant = payment_request.merchant
    upi_id = merchant.merchant_upi_id
    
    if not upi_id:
        raise ValueError("Merchant UPI ID is not configured.")
        
    business_name = merchant.business_name
    amount_str = f"{payment_request.amount:.2f}"

    query = urlencode(
        {"pa": upi_id, "pn": business_name, "am": amount_str, "cu": payment_request.currency},
        quote_via=quote,
    )
    uri = f"upi://pay?{query}"
    return uri

def generate_payment_request_qr_base64(payment_request: PaymentRequest) -> str:
    uri = generate_payment_request_qr_uri(payment_request)
    
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_L,
        box_size=10,
        border=4,
    )
    qr.add_data(uri)
    qr.make(fit=True)
    
    img = qr.make_image(fill_color="black", back_color="white")
    buffered = BytesIO()
    img.save(buffered, format="PNG")
    img_str = base64.b64encode(buffered.getvalue()).decode('utf-8')
    return f"data:image/png;base64,{img_str}"

@transaction.atomic
def cancel_payment_request(payment_request: PaymentRequest) -> PaymentRequest:
    payment_request = PaymentRequest.objects.select_for_update().get(pk=payment_request.pk)
    if payment_request.status in [PaymentRequestStatus.COMPLETED, PaymentRequestStatus.CANCELLED]:
        raise ValueError("Cannot cancel a completed or already cancelled request")
        
    payment_request.status = PaymentRequestStatus.CANCELLED
    payment_request.save()
    return payment_request

class MockPaymentProvider:
    @staticmethod
    @transaction.atomic
    def simulate_success(payment_request: PaymentRequest, provider_transaction_id: str, utr: str) -> PaymentTransaction:
        # Lock the payment request to prevent concurrent modifications
        payment_request = PaymentRequest.objects.select_for_update().get(id=payment_request.id)
        
        # Idempotency check: Does a transaction with this provider_transaction_id already exist?
        existing_tx = PaymentTransaction.objects.filter(
            merchant=payment_request.merchant,
            provider_transaction_id=provider_transaction_id, 
            provider='internal_simulator',
        ).first()
        
        if existing_tx:
            expected_invoice_id = payment_request.invoice_id
            existing_utr = (existing_tx.metadata or {}).get("utr")
            existing_request_id = (existing_tx.metadata or {}).get("payment_request_id")
            if (
                existing_tx.status != PaymentTransactionStatus.SUCCESS
                or existing_tx.amount != payment_request.amount
                or existing_tx.currency != payment_request.currency
                or existing_tx.invoice_id != expected_invoice_id
                or existing_utr != utr
                or existing_request_id != str(payment_request.id)
            ):
                raise ValueError("Provider transaction ID was already used with a conflicting payment payload")
            return existing_tx
            
        if payment_request.status == PaymentRequestStatus.EXPIRED:
            raise ValueError("Payment request has expired")
        if payment_request.status in [PaymentRequestStatus.COMPLETED, PaymentRequestStatus.CANCELLED]:
            raise ValueError("Payment request is already completed or cancelled")
        if payment_request.expires_at and payment_request.expires_at <= timezone.now():
            raise ValueError("Payment request has expired")
            
        tx_reference = f"TXN-{uuid.uuid4().hex[:10].upper()}"
        
        tx = PaymentIngestionService.ingest_transaction(
            merchant=payment_request.merchant,
            amount=payment_request.amount,
            currency=payment_request.currency,
            source=PaymentSource.PAYMENT_GATEWAY,
            payment_method='UPI',
            provider='internal_simulator',
            provider_transaction_id=provider_transaction_id,
            transaction_reference=tx_reference,
            received_at=timezone.now(),
            target_invoice=payment_request.invoice,
            metadata={"utr": utr, "payment_request_id": str(payment_request.id)}
        )
        tx_metadata = tx.metadata or {}
        if (
            tx_metadata.get("payment_request_id") != str(payment_request.id)
            or tx_metadata.get("utr") != utr
        ):
            raise ValueError("Provider transaction ID is already associated with another request payload")
        
        payment_request.status = PaymentRequestStatus.COMPLETED
        payment_request.save()
        
        transaction.on_commit(
            lambda merchant_id=payment_request.merchant_id: run_reconciliation_task.delay(merchant_id),
            robust=True,
        )
        
        return tx

@transaction.atomic
def process_refund_in_dev(refund_id, merchant, method, reference):
    """
    Simulates processing a refund in development mode.
    Since we are not integrating a real payment gateway, this will
    immediately transition the refund to REFUNDED and emit a notification.
    """
    try:
        refund_snapshot = Refund.objects.select_related("invoice", "original_payment").get(
            id=refund_id, merchant=merchant
        )
    except Refund.DoesNotExist:
        raise ValueError("Refund not found or does not belong to this merchant.")

    # The global financial lock order is reconciliation record, invoice,
    # payment, then refund. Read the IDs first, then reacquire and validate.
    from reconciliation.models import ReconciliationRecord
    record_scope = Q(payment_id=refund_snapshot.original_payment_id)
    if refund_snapshot.invoice_id:
        record_scope |= Q(invoice_id=refund_snapshot.invoice_id)
    list(ReconciliationRecord.objects.select_for_update().filter(
        merchant=merchant,
    ).filter(record_scope).order_by('pk'))
    invoice = None
    if refund_snapshot.invoice_id:
        invoice = Invoice.objects.select_for_update().get(pk=refund_snapshot.invoice_id)
        if invoice.merchant_id != merchant.pk:
            raise ValueError("Refund invoice does not belong to this merchant")
    payment = PaymentTransaction.objects.select_for_update().get(pk=refund_snapshot.original_payment_id)
    refund = Refund.objects.select_for_update(of=('self',)).select_related("invoice").get(pk=refund_id, merchant=merchant)
        
    if refund.status == RefundStatus.REFUNDED:
        raise ValueError("Refund is already processed.")
    if refund.status not in (RefundStatus.PENDING, RefundStatus.PROCESSING):
        raise ValueError("Only pending or processing refunds can be completed.")
    if refund.merchant_id != payment.merchant_id:
        raise ValueError("Refund and original payment merchants must match")
    if payment.status != PaymentTransactionStatus.SUCCESS:
        raise ValueError("Only captured, not-fully-refunded payments can be refunded")
    if refund.amount <= Decimal("0.00"):
        raise ValueError("Refund amount must be greater than zero")
    already_refunded = Refund.objects.filter(
        original_payment=payment,
        status=RefundStatus.REFUNDED,
    ).exclude(pk=refund.pk).aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    remaining_refundable = max(Decimal("0.00"), payment.amount - already_refunded)
    if refund.amount > remaining_refundable:
        raise ValueError("Refund exceeds the remaining refundable amount")
    if refund.invoice_id != payment.invoice_id:
        raise ValueError("Refund invoice must match the original payment invoice")
    if invoice and payment.currency != invoice.currency:
        raise ValueError("Refund payment and invoice currencies must match")
    if refund.customer_id and refund.customer.merchant_id != merchant.pk:
        raise ValueError("Refund customer does not belong to this merchant")
    if payment.customer_id and payment.customer.merchant_id != merchant.pk:
        raise ValueError("Original payment customer does not belong to this merchant")
        
    refund.status = RefundStatus.REFUNDED
    refund.method = method
    refund.reference = reference
    refund.processed_at = timezone.now()
    refund.save(update_fields=['status', 'method', 'reference', 'processed_at', 'updated_at'])

    if already_refunded + refund.amount >= payment.amount:
        payment.status = PaymentTransactionStatus.REFUNDED
        payment.save(update_fields=['status', 'updated_at'])
    
    # Emit notification
    create_notification(
        merchant=merchant,
        notification_type=NotificationType.REFUND_PROCESSED,
        title="Refund Processed",
        message=f"Refund of ₹{refund.amount} for overpayment has been successfully processed.",
        related_invoice=refund.invoice,
        idempotency_key=f"REFUND_PROCESSED_{refund.id}"
    )
    
    # Audit log
    from reconciliation.services import append_refund_audit_log
    append_refund_audit_log(
        merchant=merchant,
        refund=refund,
        action='REFUND_PROCESSED',
        notes=f"Refund of ₹{refund.amount} processed via {method}. Ref: {reference}"
    )

    # Keep the persisted invoice lifecycle projection in sync with the now
    # successful refund. The balance readers themselves use the canonical service.
    if refund.invoice_id:
        if invoice.status == InvoiceStatus.PAID:
            from .balances import calculate_invoice_balance
            if calculate_invoice_balance(invoice)["outstanding"] > Decimal("0.00"):
                invoice.status = (
                    InvoiceStatus.OVERDUE
                    if invoice.due_date and invoice.due_date < timezone.localdate()
                    else InvoiceStatus.ISSUED
                )
                invoice.save(update_fields=["status", "updated_at"])
        from reconciliation.services import run_reconciliation_for_merchant
        transaction.on_commit(lambda: run_reconciliation_for_merchant(merchant))
    
    return refund
