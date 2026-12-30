from rest_framework import serializers
from .models import ReconciliationRecord, ReconciliationAuditLog
from invoices.models import Invoice
from payments.models import PaymentTransaction

class MinimalInvoiceSerializer(serializers.ModelSerializer):
    customer_name = serializers.CharField(source='customer.name', read_only=True)
    
    class Meta:
        model = Invoice
        fields = ('id', 'invoice_number', 'status', 'total_amount', 'issue_date', 'due_date', 'notes', 'customer_name')
        read_only_fields = fields

class MinimalPaymentSerializer(serializers.ModelSerializer):
    unapplied_amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = PaymentTransaction
        fields = ('id', 'transaction_reference', 'status', 'amount', 'applied_amount', 'unapplied_amount', 'source', 'provider', 'payment_method', 'payment_timestamp', 'created_at')
        read_only_fields = fields

class ReconciliationRecordSerializer(serializers.ModelSerializer):
    invoice = MinimalInvoiceSerializer(read_only=True)
    payment = MinimalPaymentSerializer(read_only=True)
    candidate_invoice = MinimalInvoiceSerializer(read_only=True)
    invoice_payments = serializers.SerializerMethodField()
    refund_summary = serializers.SerializerMethodField()
    invoice_balance = serializers.SerializerMethodField()

    class Meta:
        model = ReconciliationRecord
        fields = (
            'id', 'merchant', 'invoice', 'payment', 'candidate_invoice', 'invoice_payments', 'invoice_balance', 'match_type', 'status',
            'expected_amount', 'received_amount', 'difference_amount', 'refund_summary',
            'confidence_score', 'matching_reason', 'match_signals', 'alternative_candidates', 'matched_at',
            'created_at', 'updated_at'
        )
        read_only_fields = fields

    def get_invoice_payments(self, obj):
        from payments.models import PaymentTransactionStatus
        if obj.invoice:
            payments = [
                payment for payment in obj.invoice.transactions.all()
                if payment.status in [PaymentTransactionStatus.SUCCESS, PaymentTransactionStatus.REFUNDED]
            ]
            payments.sort(key=lambda payment: payment.payment_timestamp or payment.created_at)
            return MinimalPaymentSerializer(payments, many=True).data
        elif obj.payment:
            return [MinimalPaymentSerializer(obj.payment).data]
        return []

    def get_invoice_balance(self, obj):
        invoice = obj.invoice or obj.candidate_invoice
        if invoice is None and obj.payment_id:
            invoice = obj.payment.invoice
        if invoice is None:
            return None

        balances = self.context.get('invoice_balances', {})
        balance = balances.get(invoice.pk)
        if balance is None:
            from payments.balances import calculate_invoice_balance
            balance = calculate_invoice_balance(invoice)
        return {
            'gross_received': balance['gross_received'],
            'applied_amount': balance['applied_amount'],
            'unapplied_amount': balance['unapplied_amount'],
            'successful_refunds': balance['successful_refunds'],
            'refunded_from_applied': balance['refunded_from_applied'],
            'net_applied': balance['net_applied'],
            'outstanding': balance['outstanding'],
            'overpayment': balance['overpayment'],
            'pending_refund_due': balance['pending_refund_due'],
        }

    def get_refund_summary(self, obj):
        from payments.models import Refund
        from payments.balances import calculate_payment_refund_balance

        invoice = obj.invoice or (obj.payment.invoice if obj.payment_id else None)
        if invoice:
            refunds = list(invoice.refunds.all())
            balance_map = self.context.get('invoice_balances', {})
            balance = balance_map.get(invoice.pk)
            if balance is None:
                from payments.balances import calculate_invoice_balance
                balance = calculate_invoice_balance(invoice)
            total_refunded = balance['successful_refunds']
            total_pending = balance['pending_refund_due']
        elif obj.payment_id:
            try:
                refunds = [obj.payment.refund_obligation]
            except Refund.DoesNotExist:
                refunds = []
            refund_totals = calculate_payment_refund_balance(obj.payment)
            total_refunded = refund_totals['successful_refunds']
            total_pending = refund_totals['pending_refund_due']
        else:
            refunds = []

        if refunds:
            refunds.sort(key=lambda refund: refund.created_at, reverse=True)
            refunds_list = [{
                'id': str(refund.id),
                'amount': str(refund.amount),
                'status': refund.status,
                'reference': refund.reference,
                'processed_at': refund.processed_at,
            } for refund in refunds]
            return {
                'total_refunded': str(total_refunded),
                'total_pending': str(total_pending),
                'refunds': refunds_list
            }
            
        return None

class ReconciliationSummarySerializer(serializers.Serializer):
    total_invoices = serializers.IntegerField()
    unpaid_invoices = serializers.IntegerField()
    partially_paid_invoices = serializers.IntegerField()
    matched_invoices = serializers.IntegerField()
    overpaid_invoices = serializers.IntegerField()
    unmatched_payments = serializers.IntegerField()
    total_expected = serializers.CharField()
    total_received = serializers.CharField()
    total_applied = serializers.CharField()
    total_net_applied = serializers.CharField()
    total_unapplied = serializers.CharField()
    total_refunded = serializers.CharField()
    pending_refund_due = serializers.CharField()
    total_outstanding = serializers.CharField()
    total_overpaid = serializers.CharField()

class ReconciliationAuditLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = ReconciliationAuditLog
        fields = (
            'id', 'record', 'action', 'old_status', 'new_status',
            'notes', 'created_at', 'created_by'
        )
        read_only_fields = fields
