from decimal import Decimal
from rest_framework import serializers
from .models import PaymentRequest, PaymentTransaction, StatementImportJob
from customers.models import Customer
from invoices.models import Invoice
from .models import Refund

class PaymentRequestSerializer(serializers.ModelSerializer):
    class Meta:
        model = PaymentRequest
        fields = (
            'id', 'merchant', 'customer', 'invoice', 'amount', 'currency',
            'reference', 'status', 'expires_at', 'metadata', 'created_at', 'updated_at'
        )
        read_only_fields = (
            'id', 'merchant', 'reference', 'status', 'created_at', 'updated_at'
        )

class CreatePaymentRequestSerializer(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal('0.01'))
    customer = serializers.PrimaryKeyRelatedField(queryset=Customer.objects.all())
    invoice = serializers.PrimaryKeyRelatedField(queryset=Invoice.objects.all())

class PaymentTransactionSerializer(serializers.ModelSerializer):
    reconciliation_state = serializers.SerializerMethodField()
    match_type = serializers.SerializerMethodField()
    reconciliation_record_id = serializers.SerializerMethodField()
    candidate_matches = serializers.SerializerMethodField()
    unapplied_amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    effective_customer_id = serializers.SerializerMethodField()
    customer_name = serializers.SerializerMethodField()
    customer_email = serializers.SerializerMethodField()
    invoice_number = serializers.SerializerMethodField()
    invoice_total_amount = serializers.SerializerMethodField()

    class Meta:
        model = PaymentTransaction
        fields = (
            'id', 'merchant', 'customer', 'effective_customer_id', 'customer_name', 'customer_email',
            'invoice', 'invoice_number', 'invoice_total_amount',
            'amount', 'applied_amount', 'unapplied_amount', 'currency',
            'transaction_reference', 'provider_transaction_id', 'utr', 'provider',
            'source', 'status', 'payment_method', 'payment_timestamp', 'metadata',
            'reconciliation_state', 'match_type', 'reconciliation_record_id', 'candidate_matches',
            'created_at', 'updated_at'
        )
        read_only_fields = (
            'id', 'merchant', 'effective_customer_id', 'customer_name', 'customer_email',
            'invoice_number', 'invoice_total_amount',
            'transaction_reference', 'applied_amount', 'unapplied_amount', 'created_at', 'updated_at',
            'reconciliation_state', 'match_type', 'reconciliation_record_id', 'candidate_matches',
            'source', 'provider', 'payment_method',
            'provider_transaction_id'
        )

    def _effective_customer(self, obj):
        if obj.invoice_id and obj.invoice and obj.invoice.customer_id:
            return obj.invoice.customer
        return obj.customer

    def get_effective_customer_id(self, obj):
        customer = self._effective_customer(obj)
        return str(customer.pk) if customer else None

    def get_customer_name(self, obj):
        customer = self._effective_customer(obj)
        return customer.name if customer else None

    def get_customer_email(self, obj):
        customer = self._effective_customer(obj)
        return customer.email if customer else None

    def get_invoice_number(self, obj):
        return obj.invoice.invoice_number if obj.invoice_id and obj.invoice else None

    def get_invoice_total_amount(self, obj):
        if obj.invoice_id and obj.invoice and obj.invoice.total_amount is not None:
            return f"{obj.invoice.total_amount:.2f}"
        return None

    def get_reconciliation_state(self, obj):
        if hasattr(obj, 'reconciliation_record') and obj.reconciliation_record:
            return obj.reconciliation_record.status
        if obj.invoice and hasattr(obj.invoice, 'reconciliation_record') and obj.invoice.reconciliation_record:
            return obj.invoice.reconciliation_record.status
        return 'Not processed'

    def get_match_type(self, obj):
        if hasattr(obj, 'reconciliation_record') and obj.reconciliation_record:
            return obj.reconciliation_record.match_type
        if obj.invoice and hasattr(obj.invoice, 'reconciliation_record') and obj.invoice.reconciliation_record:
            return obj.invoice.reconciliation_record.match_type
        return None

    def get_reconciliation_record_id(self, obj):
        record = getattr(obj, 'reconciliation_record', None)
        return str(record.pk) if record else None

    def get_candidate_matches(self, obj):
        if obj.invoice_id or obj.status not in ('SUCCESS', 'REFUNDED'):
            return []
        record = getattr(obj, 'reconciliation_record', None)
        if not record or record.match_type not in ('POSSIBLE_MATCH', 'UNMATCHED_PAYMENT'):
            return []
        matches = []
        if record.candidate_invoice_id:
            invoice = record.candidate_invoice
            matches.append({
                'invoice_id': str(invoice.pk),
                'invoice_number': invoice.invoice_number,
                'customer_name': invoice.customer.name if invoice.customer_id else None,
                'amount': str(invoice.total_amount),
                'score': record.confidence_score,
                'primary': True,
            })
        matches.extend({**candidate, 'primary': False} for candidate in (record.alternative_candidates or []))
        return matches

class MockSimulateSuccessSerializer(serializers.Serializer):
    provider_transaction_id = serializers.CharField(max_length=255)
    utr = serializers.CharField(max_length=100)

class StatementImportJobSerializer(serializers.ModelSerializer):
    class Meta:
        model = StatementImportJob
        fields = ['id', 'provider', 'filename', 'status', 'total_rows', 'created', 'debits_skipped', 'duplicates', 'failed', 'errors', 'created_at']

class DevelopmentPaymentSimulateSerializer(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal('0.01'))
    transaction_reference = serializers.CharField(max_length=100)
    status = serializers.ChoiceField(choices=['SUCCESS', 'PENDING', 'FAILED'])
    invoice = serializers.PrimaryKeyRelatedField(queryset=Invoice.objects.all(), required=False, allow_null=True)
    payment_timestamp = serializers.DateTimeField(required=False, allow_null=True)
    
    source = serializers.ChoiceField(
        choices=['PAYMENT_GATEWAY', 'BANK', 'MANUAL', 'IMPORT', 'CASH', 'OTHER'], 
        default='PAYMENT_GATEWAY'
    )
    provider = serializers.CharField(max_length=50, default='internal_simulator')
    payment_method = serializers.ChoiceField(
        choices=['UPI', 'NEFT', 'RTGS', 'IMPS', 'CARD', 'CASH', 'NET_BANKING', 'WALLET', 'UNKNOWN'],
        default='UPI'
    )
    
    def validate(self, data):
        source = data.get('source')
        provider = data.get('provider')
        
        valid_providers = {
            'BANK': ['HDFC', 'ICICI', 'SBI', 'AXIS'],
            'PAYMENT_GATEWAY': ['internal_simulator', 'Razorpay', 'Paytm'],
            'MANUAL': ['manual_entry'],
            'IMPORT': ['bank_statement_import'],
            'CASH': ['manual_cash']
        }
        
        if source in valid_providers:
            if provider not in valid_providers[source]:
                raise serializers.ValidationError(
                    {
                        "provider": f"Invalid provider '{provider}' for source '{source}'. Valid providers are: {', '.join(valid_providers[source])}"
                    }
                )
        return data

class RefundSerializer(serializers.ModelSerializer):
    customer_name = serializers.CharField(source='customer.name', read_only=True)
    invoice_number = serializers.CharField(source='invoice.invoice_number', read_only=True)
    original_payment_reference = serializers.CharField(source='original_payment.transaction_reference', read_only=True)

    class Meta:
        model = Refund
        fields = (
            'id', 'merchant', 'customer', 'customer_name', 'original_payment', 
            'original_payment_reference', 'invoice', 'invoice_number', 
            'amount', 'status', 'method', 'reference', 'reason', 
            'failure_reason', 'processed_at', 'created_at', 'updated_at'
        )
        read_only_fields = (
            'id', 'merchant', 'original_payment', 'created_at', 'updated_at', 'processed_at'
        )


class RefundDetailSerializer(RefundSerializer):
    """Merchant-readable refund explanation backed exclusively by persisted records."""

    origin_type = serializers.SerializerMethodField()
    explanation = serializers.SerializerMethodField()
    financial_breakdown = serializers.SerializerMethodField()
    customer_detail = serializers.SerializerMethodField()
    reconciliation_summary = serializers.SerializerMethodField()
    audit_timeline = serializers.SerializerMethodField()
    settlement_disclaimer = serializers.SerializerMethodField()

    class Meta(RefundSerializer.Meta):
        fields = RefundSerializer.Meta.fields + (
            'origin_type', 'explanation', 'financial_breakdown',
            'customer_detail', 'reconciliation_summary', 'audit_timeline',
            'settlement_disclaimer',
        )
        read_only_fields = fields

    def _get_reconciliation(self, obj):
        if hasattr(obj, '_cached_reconciliation'):
            return obj._cached_reconciliation
        from reconciliation.models import ReconciliationRecord

        record = None
        if obj.invoice_id:
            record = ReconciliationRecord.objects.filter(
                merchant_id=obj.merchant_id, invoice_id=obj.invoice_id
            ).first()
        if record is None and obj.original_payment_id:
            record = ReconciliationRecord.objects.filter(
                merchant_id=obj.merchant_id, payment_id=obj.original_payment_id
            ).first()
        obj._cached_reconciliation = record
        return record

    def get_origin_type(self, obj):
        reason = (obj.reason or '').lower()
        if 'overpayment' in reason or 'excess' in reason:
            return 'OVERPAYMENT'
        return 'MANUAL_OR_OTHER'

    def get_explanation(self, obj):
        payment = obj.original_payment
        origin = self.get_origin_type(obj)
        inv_label = f"invoice {obj.invoice.invoice_number}" if obj.invoice_id else "an unlinked receipt"
        if origin == 'OVERPAYMENT':
            base = (
                f"A payment of ₹{payment.amount:.2f} ({payment.transaction_reference}) exceeded the "
                f"outstanding balance applied to {inv_label} (₹{payment.applied_amount:.2f} applied). "
                f"The resulting refund obligation is ₹{obj.amount:.2f}."
            )
        else:
            base = (
                f"Refund obligation of ₹{obj.amount:.2f} linked to payment "
                f"{payment.transaction_reference} (₹{payment.amount:.2f}) and {inv_label}."
            )
        status_notes = {
            'REFUND_PENDING': 'Current status is pending: no payout or external settlement has been recorded.',
            'REFUND_PROCESSING': 'Current status is processing: external completion is not yet confirmed.',
            'REFUNDED': 'Marked refunded in the internal ledger only; external bank/provider settlement is not independently verified.',
            'REFUND_FAILED': 'Recorded as failed; review failure details before retrying.',
            'CANCELLED': 'This refund obligation was cancelled in the internal ledger.',
        }
        return f"{base} {status_notes.get(obj.status, '')}".strip()

    def get_financial_breakdown(self, obj):
        from django.db.models import Sum
        from payments.balances import calculate_invoice_balance
        from .models import Refund, RefundStatus

        payment = obj.original_payment
        zero = Decimal('0.00')
        unapplied = max(zero, (payment.amount or zero) - (payment.applied_amount or zero))
        already_refunded = Refund.objects.filter(
            original_payment=payment,
            status=RefundStatus.REFUNDED,
        ).aggregate(total=Sum('amount'))['total'] or zero
        remaining_refundable = max(zero, (payment.amount or zero) - already_refunded)

        invoice_total = None
        invoice_status = None
        invoice_outstanding = None
        if obj.invoice_id:
            invoice_total = obj.invoice.total_amount
            invoice_status = obj.invoice.status
            invoice_outstanding = calculate_invoice_balance(obj.invoice)['outstanding']

        return {
            'original_payment_amount': f"{payment.amount:.2f}",
            'original_payment_applied_amount': f"{payment.applied_amount:.2f}",
            'original_payment_unapplied_amount': f"{unapplied:.2f}",
            'original_payment_status': payment.status,
            'original_payment_method': payment.payment_method or payment.source,
            'original_payment_provider': payment.provider,
            'invoice_total_amount': f"{invoice_total:.2f}" if invoice_total is not None else None,
            'invoice_status': invoice_status,
            'invoice_outstanding_amount': f"{invoice_outstanding:.2f}" if invoice_outstanding is not None else None,
            'refund_amount': f"{obj.amount:.2f}",
            'already_refunded_on_payment': f"{already_refunded:.2f}",
            'remaining_refundable_amount': f"{remaining_refundable:.2f}",
            'is_full_refund': obj.amount >= payment.amount,
        }

    def get_customer_detail(self, obj):
        if not obj.customer_id:
            return None
        customer = obj.customer
        return {
            'id': str(customer.pk),
            'name': customer.name,
            'email': customer.email,
            'phone_number': customer.phone_number,
        }

    def get_reconciliation_summary(self, obj):
        record = self._get_reconciliation(obj)
        if not record:
            return None
        return {
            'id': str(record.pk),
            'match_type': record.match_type,
            'status': record.status,
            'expected_amount': f"{record.expected_amount:.2f}",
            'received_amount': f"{record.received_amount:.2f}",
            'difference_amount': f"{record.difference_amount:.2f}",
            'confidence_score': record.confidence_score,
            'matching_reason': record.matching_reason,
        }

    def get_audit_timeline(self, obj):
        from common.models import FinancialAuditLog
        from reconciliation.models import ReconciliationAuditLog

        events = []
        payment = obj.original_payment
        pay_ts = payment.payment_timestamp or payment.created_at
        if pay_ts:
            events.append({
                'event': 'PAYMENT_RECEIVED',
                'label': 'Original payment recorded',
                'detail': f"{payment.transaction_reference} · ₹{payment.amount:.2f} ({payment.payment_method or payment.source}, {payment.status})",
                'timestamp': pay_ts.isoformat(),
                'actor': None,
            })

        record = self._get_reconciliation(obj)
        if record:
            rec_logs = ReconciliationAuditLog.objects.filter(record=record).select_related('created_by').order_by('created_at', 'pk')
            for log in rec_logs:
                events.append({
                    'event': log.action,
                    'label': str(log.action).replace('_', ' ').title(),
                    'detail': log.notes or f"Status: {log.new_status}",
                    'timestamp': log.created_at.isoformat() if log.created_at else None,
                    'actor': getattr(log.created_by, 'email', None) if log.created_by_id else None,
                })

        audit_logs = FinancialAuditLog.objects.filter(
            merchant_id=obj.merchant_id,
            entity_type__in=('PAYMENT', 'REFUND'),
            entity_id__in=[str(payment.pk), str(obj.pk)],
        ).select_related('actor').order_by('timestamp', 'pk')
        for audit in audit_logs:
            events.append({
                'event': audit.event_type,
                'label': str(audit.event_type).replace('_', ' ').title(),
                'detail': (audit.metadata or {}).get('notes') or f"Entity: {audit.entity_type}",
                'timestamp': audit.timestamp.isoformat() if audit.timestamp else None,
                'actor': getattr(audit.actor, 'email', None) if audit.actor_id else None,
            })

        if obj.created_at:
            events.append({
                'event': 'REFUND_OBLIGATION_CREATED',
                'label': 'Refund obligation created',
                'detail': f"₹{obj.amount:.2f} · {obj.reason or 'Customer overpayment'}",
                'timestamp': obj.created_at.isoformat(),
                'actor': None,
            })
        if obj.processed_at:
            events.append({
                'event': 'REFUND_PROCESSED_RECORDED',
                'label': 'Refund processing recorded (internal ledger)',
                'detail': f"Method: {obj.method or '—'} · Ref: {obj.reference or '—'}",
                'timestamp': obj.processed_at.isoformat(),
                'actor': None,
            })
        if obj.status == 'REFUND_FAILED' and obj.failure_reason:
            events.append({
                'event': 'REFUND_FAILED',
                'label': 'Refund failed',
                'detail': obj.failure_reason,
                'timestamp': obj.updated_at.isoformat() if obj.updated_at else None,
                'actor': None,
            })

        events.sort(key=lambda item: item['timestamp'] or '')
        return events

    def get_settlement_disclaimer(self, obj):
        return (
            "Internal ledger status only. Real payment-provider webhooks and independent "
            "bank settlement confirmation are not integrated in this local demo environment."
        )


class InvoiceCollectionSerializer(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal('0.01'))
    payment_method = serializers.ChoiceField(choices=['CASH', 'UPI', 'CARD', 'BANK', 'OTHER'])
    idempotency_key = serializers.CharField(max_length=100, trim_whitespace=True)
