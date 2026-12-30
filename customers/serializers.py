from rest_framework import serializers
from django.db import models
from .models import Merchant, Customer
import re

class MerchantSerializer(serializers.ModelSerializer):
    class Meta:
        model = Merchant
        fields = (
            'id', 'business_name', 'business_type', 'phone_number', 'email',
            'address', 'city', 'state', 'pincode', 'currency', 'timezone',
            'merchant_upi_id', 'is_active', 'created_at', 'updated_at'
        )
        read_only_fields = ('id', 'is_active', 'created_at', 'updated_at')

    def validate_merchant_upi_id(self, value):
        if value and not re.match(r'^[\w.-]+@[\w.-]+$', value):
            raise serializers.ValidationError("Invalid UPI ID format")
        return value

class CustomerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Customer
        fields = (
            'id', 'name', 'phone_number', 'email', 'notes',
            'is_active', 'created_at', 'updated_at'
        )
        read_only_fields = ('id', 'is_active', 'created_at', 'updated_at')

    def validate_name(self, value):
        if not value.strip():
            raise serializers.ValidationError("Customer name cannot be blank")
        return value

    def create(self, validated_data):
        # We assume `merchant` will be injected into serializer's context or `save()` by the view
        merchant = self.context.get('merchant')
        if not merchant:
            raise serializers.ValidationError("Merchant context is missing")
        validated_data['merchant'] = merchant
        return super().create(validated_data)

class CustomerDetailSerializer(CustomerSerializer):
    total_invoiced = serializers.SerializerMethodField()
    total_received = serializers.SerializerMethodField()
    total_applied = serializers.SerializerMethodField()
    unapplied_amount = serializers.SerializerMethodField()
    successful_refunds = serializers.SerializerMethodField()
    refunded_from_applied = serializers.SerializerMethodField()
    net_applied = serializers.SerializerMethodField()
    refund_due = serializers.SerializerMethodField()
    outstanding_amount = serializers.SerializerMethodField()
    overpayment_amount = serializers.SerializerMethodField()
    payment_status = serializers.SerializerMethodField()
    invoices = serializers.SerializerMethodField()
    payments = serializers.SerializerMethodField()
    overdue_amount = serializers.SerializerMethodField()
    successful_payment_count = serializers.SerializerMethodField()

    class Meta(CustomerSerializer.Meta):
        fields = CustomerSerializer.Meta.fields + (
            'total_invoiced', 'total_received', 'total_applied', 'unapplied_amount',
            'successful_refunds', 'refunded_from_applied', 'net_applied', 'refund_due', 'outstanding_amount',
            'overpayment_amount', 'payment_status', 'invoices', 'payments',
            'overdue_amount', 'successful_payment_count'
        )
        read_only_fields = CustomerSerializer.Meta.read_only_fields + (
            'total_invoiced', 'total_received', 'total_applied', 'unapplied_amount',
            'successful_refunds', 'refunded_from_applied', 'net_applied', 'refund_due', 'outstanding_amount',
            'overpayment_amount', 'payment_status', 'invoices', 'payments',
            'overdue_amount', 'successful_payment_count'
        )

    def _get_financials(self, obj):
        if hasattr(obj, '_cached_financials'):
            return obj._cached_financials
        from payments.balances import calculate_customer_financials

        precomputed = self.context.get('customer_financials', {})
        obj._cached_financials = precomputed.get(obj.pk) or calculate_customer_financials(obj)
        return obj._cached_financials

    def get_total_invoiced(self, obj):
        return self._get_financials(obj)['total_invoiced']

    def get_total_received(self, obj):
        return self._get_financials(obj)['total_received']
        
    def get_total_applied(self, obj):
        return self._get_financials(obj)['total_applied']

    def get_unapplied_amount(self, obj):
        return self._get_financials(obj)['unapplied_amount']

    def get_successful_refunds(self, obj):
        return self._get_financials(obj)['successful_refunds']

    def get_refunded_from_applied(self, obj):
        return self._get_financials(obj)['refunded_from_applied']

    def get_net_applied(self, obj):
        return self._get_financials(obj)['net_applied']
        
    def get_refund_due(self, obj):
        return self._get_financials(obj)['refund_due']

    def get_outstanding_amount(self, obj):
        return self._get_financials(obj)['outstanding_amount']

    def get_overpayment_amount(self, obj):
        return self._get_financials(obj)['overpayment_amount']

    def get_payment_status(self, obj):
        return self._get_financials(obj)['payment_status']

    def get_invoices(self, obj):
        from invoices.models import InvoiceStatus
        from payments.balances import calculate_invoice_balances

        invoices = list(obj.invoices.filter(merchant_id=obj.merchant_id).order_by('-created_at'))
        balances = calculate_invoice_balances(invoices)
        data = []
        for inv in invoices:
            balance = balances[inv.pk]
            if inv.status in (InvoiceStatus.DRAFT, InvoiceStatus.CANCELLED):
                inv_payment_status = 'NOT_APPLICABLE'
            elif balance['outstanding'] == 0:
                inv_payment_status = 'PAID'
            elif balance['net_applied'] > 0:
                inv_payment_status = 'PARTIALLY_PAID'
            else:
                inv_payment_status = 'UNPAID'
            data.append({
                'id': str(inv.id),
                'invoice_number': inv.invoice_number,
                'total_amount': inv.total_amount,
                'status': inv.status,
                'created_at': inv.created_at,
                'due_date': inv.due_date,
                'payment_status': inv_payment_status,
                'outstanding': balance['outstanding'],
                'gross_received': balance['gross_received'],
                'applied_amount': balance['applied_amount'],
                'net_applied': balance['net_applied'],
                'unapplied_amount': balance['unapplied_amount'],
                'successful_refunds': balance['successful_refunds'],
                'refunded_from_applied': balance['refunded_from_applied'],
                'overpayment': balance['overpayment'],
                'refund_due': balance['pending_refund_due'],
            })
        return data

    def get_payments(self, obj):
        from payments.models import PaymentTransaction, Refund

        payments = PaymentTransaction.objects.filter(merchant_id=obj.merchant_id).filter(
            models.Q(customer_id=obj.pk) | models.Q(invoice__customer_id=obj.pk)
        ).select_related('invoice', 'refund_obligation').order_by('-payment_timestamp', '-created_at')
        result = []
        for payment in payments:
            refund_data = None
            try:
                refund = payment.refund_obligation
                refund_data = {
                    'id': str(refund.pk), 'amount': refund.amount,
                    'status': refund.status, 'method': refund.method,
                    'reference': refund.reference, 'processed_at': refund.processed_at,
                }
            except Refund.DoesNotExist:
                pass
            result.append({
                'id': str(payment.pk), 'transaction_reference': payment.transaction_reference,
                'amount': payment.amount, 'applied_amount': payment.applied_amount,
                'payment_method': payment.payment_method, 'source': payment.source,
                'status': payment.status, 'invoice_id': str(payment.invoice_id) if payment.invoice_id else None,
                'invoice_number': payment.invoice.invoice_number if payment.invoice_id else None,
                'payment_timestamp': payment.payment_timestamp, 'created_at': payment.created_at,
                'refund': refund_data,
            })
        return result

    def get_overdue_amount(self, obj):
        from decimal import Decimal
        from django.utils import timezone
        from invoices.models import Invoice, InvoiceStatus
        from payments.balances import calculate_invoice_balances

        invoices = list(Invoice.objects.filter(
            merchant_id=obj.merchant_id, customer_id=obj.pk,
            due_date__lt=timezone.localdate(),
        ).exclude(status__in=(InvoiceStatus.DRAFT, InvoiceStatus.CANCELLED)))
        balances = calculate_invoice_balances(invoices)
        return sum((balances[invoice.pk]['outstanding'] for invoice in invoices), Decimal('0.00'))

    def get_successful_payment_count(self, obj):
        from django.db.models import Q
        from payments.models import PaymentTransaction, PaymentTransactionStatus

        return PaymentTransaction.objects.filter(merchant_id=obj.merchant_id).filter(
            Q(customer_id=obj.pk) | Q(invoice__customer_id=obj.pk),
            status__in=(PaymentTransactionStatus.SUCCESS, PaymentTransactionStatus.REFUNDED),
        ).distinct().count()
