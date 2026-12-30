from typing import Optional, Dict, Any, List
from decimal import Decimal
from django.db import transaction, IntegrityError
from django.utils import timezone
import uuid
import csv
from io import StringIO
from .models import PaymentTransaction, PaymentTransactionStatus, PaymentSource
from .balances import ensure_overpayment_refund, get_amount_to_apply
from customers.models import Merchant
from invoices.models import Invoice, InvoiceStatus
from common.services import FinancialAuditService

class PaymentIngestionService:
    @staticmethod
    def _idempotent_match(existing, *, amount, currency, source, payment_method, provider,
                          provider_transaction_id, transaction_reference, target_invoice, status):
        fields_match = (
            existing.amount == amount
            and existing.currency == currency
            and existing.source == source
            and existing.payment_method == payment_method
            and existing.provider == provider
            and existing.provider_transaction_id == provider_transaction_id
            and existing.invoice_id == (target_invoice.pk if target_invoice else None)
            and existing.status == status
            and (
                bool(provider_transaction_id)
                or not transaction_reference
                or existing.transaction_reference == transaction_reference
            )
        )
        if not fields_match:
            raise ValueError("Idempotency key was already used with a conflicting payment payload")
        existing._is_new = False
        return existing

    @staticmethod
    @transaction.atomic
    def ingest_transaction(
        merchant: Merchant,
        amount: Decimal,
        currency: str,
        source: str,
        payment_method: str,
        provider: str,
        provider_transaction_id: str,
        transaction_reference: str,
        received_at: Optional[timezone.datetime] = None,
        metadata: Optional[Dict[str, Any]] = None,
        target_invoice: Optional[Invoice] = None,
        status: str = PaymentTransactionStatus.SUCCESS
    ) -> PaymentTransaction:
        if amount <= Decimal('0.00'):
            raise ValueError("Amount must be greater than zero")

        if currency != merchant.currency:
            raise ValueError("Payment currency must match the merchant currency")
            
        if target_invoice:
            # Lock the invoice before reading its balance. This is the serialization
            # point shared with reconciliation and other direct payment captures.
            target_invoice = Invoice.objects.select_for_update().get(pk=target_invoice.pk)
            if target_invoice.merchant != merchant:
                raise ValueError("Invoice does not belong to this merchant")
            if target_invoice.currency != currency:
                raise ValueError("Payment currency must match the invoice currency")
            if target_invoice.customer_id and target_invoice.customer.merchant_id != merchant.pk:
                raise ValueError("Invoice customer does not belong to this merchant")
            if target_invoice.status in (InvoiceStatus.DRAFT, InvoiceStatus.CANCELLED):
                raise ValueError("Cannot process payment against a draft or cancelled invoice")
                
        # Idempotency check: provider + provider_transaction_id
        if provider_transaction_id:
            existing_tx = PaymentTransaction.objects.filter(
                merchant=merchant,
                provider=provider,
                provider_transaction_id=provider_transaction_id
            ).first()
            if existing_tx:
                return PaymentIngestionService._idempotent_match(
                    existing_tx, amount=amount, currency=currency, source=source,
                    payment_method=payment_method, provider=provider,
                    provider_transaction_id=provider_transaction_id,
                    transaction_reference=transaction_reference, target_invoice=target_invoice, status=status,
                )
                
        # Idempotency check: transaction_reference
        if transaction_reference:
            existing_tx_ref = PaymentTransaction.objects.filter(
                merchant=merchant,
                transaction_reference=transaction_reference
            ).first()
            if existing_tx_ref:
                return PaymentIngestionService._idempotent_match(
                    existing_tx_ref, amount=amount, currency=currency, source=source,
                    payment_method=payment_method, provider=provider,
                    provider_transaction_id=provider_transaction_id,
                    transaction_reference=transaction_reference, target_invoice=target_invoice, status=status,
                )
                
        if not transaction_reference:
            transaction_reference = f"TXN-{uuid.uuid4().hex[:10].upper()}"

        applied_amount = Decimal("0.00")
        if target_invoice and status == PaymentTransactionStatus.SUCCESS:
            applied_amount = get_amount_to_apply(target_invoice, amount)
            
        try:
            # A savepoint lets a concurrent unique-key winner be read without
            # leaving the outer ingestion transaction unusable.
            with transaction.atomic():
                tx = PaymentTransaction.objects.create(
                    merchant=merchant,
                    invoice=target_invoice,
                    customer=target_invoice.customer if target_invoice else None,
                    amount=amount,
                    applied_amount=applied_amount,
                    currency=currency,
                    source=source,
                    payment_method=payment_method,
                    provider=provider,
                    provider_transaction_id=provider_transaction_id,
                    transaction_reference=transaction_reference,
                    payment_timestamp=received_at or timezone.now(),
                    status=status,
                    metadata=metadata or {}
                )
        except IntegrityError:
            retry = None
            if provider_transaction_id:
                retry = PaymentTransaction.objects.filter(
                    merchant=merchant, provider=provider,
                    provider_transaction_id=provider_transaction_id,
                ).first()
            if retry is None and transaction_reference:
                retry = PaymentTransaction.objects.filter(
                    merchant=merchant, transaction_reference=transaction_reference,
                ).first()
            if retry is None:
                raise
            return PaymentIngestionService._idempotent_match(
                retry, amount=amount, currency=currency, source=source,
                payment_method=payment_method, provider=provider,
                provider_transaction_id=provider_transaction_id,
                transaction_reference=transaction_reference, target_invoice=target_invoice, status=status,
            )
        tx._is_new = True

        if target_invoice and status == PaymentTransactionStatus.SUCCESS:
            ensure_overpayment_refund(
                tx,
                target_invoice,
                "Customer overpayment (Direct Invoice Payment)",
            )
        
        FinancialAuditService.record(
            event_type='PAYMENT_CREATED',
            entity_type='PAYMENT',
            entity_id=tx.id,
            merchant=merchant,
            metadata={
                "provider": provider,
                "provider_transaction_id": provider_transaction_id,
                "amount": str(amount),
                "source": source
            }
        )
        
        return tx
