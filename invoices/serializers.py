from rest_framework import serializers
from .models import Invoice, InvoiceItem
from customers.serializers import CustomerSerializer
from customers.models import Customer

class InvoiceItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = InvoiceItem
        fields = ('id', 'name', 'description', 'quantity', 'unit_price', 'total_price')
        read_only_fields = ('id', 'total_price')

class InvoiceSerializer(serializers.ModelSerializer):
    items = InvoiceItemSerializer(many=True, read_only=True)
    customer_detail = CustomerSerializer(source='customer', read_only=True)
    outstanding_amount = serializers.SerializerMethodField()
    gross_received = serializers.SerializerMethodField()
    applied_amount = serializers.SerializerMethodField()
    unapplied_amount = serializers.SerializerMethodField()
    successful_refunds = serializers.SerializerMethodField()
    refunded_from_applied = serializers.SerializerMethodField()
    net_applied = serializers.SerializerMethodField()
    overpayment = serializers.SerializerMethodField()
    pending_refund_due = serializers.SerializerMethodField()

    class Meta:
        model = Invoice
        fields = (
            'id', 'invoice_number', 'customer', 'customer_detail', 'items',
            'subtotal', 'tax_amount', 'discount_amount', 'total_amount',
            'currency', 'status', 'issue_date', 'due_date', 'notes',
            'created_at', 'updated_at', 'outstanding_amount', 'gross_received',
            'applied_amount', 'unapplied_amount', 'successful_refunds',
            'refunded_from_applied', 'net_applied', 'overpayment', 'pending_refund_due'
        )
        read_only_fields = (
            'id', 'subtotal', 'total_amount', 'currency', 'status',
            'issue_date', 'created_at', 'updated_at', 'outstanding_amount', 'gross_received',
            'applied_amount', 'unapplied_amount', 'successful_refunds',
            'refunded_from_applied', 'net_applied', 'overpayment', 'pending_refund_due'
        )

    def _get_balance(self, obj):
        from payments.balances import calculate_invoice_balance

        balances = self.context.get('invoice_balances', {})
        if obj.pk in balances:
            return balances[obj.pk]
        if not hasattr(obj, '_canonical_balance'):
            obj._canonical_balance = calculate_invoice_balance(obj)
        return obj._canonical_balance

    def get_outstanding_amount(self, obj):
        return self._get_balance(obj)['outstanding']

    def get_gross_received(self, obj):
        return self._get_balance(obj)['gross_received']

    def get_applied_amount(self, obj):
        return self._get_balance(obj)['applied_amount']

    def get_unapplied_amount(self, obj):
        return self._get_balance(obj)['unapplied_amount']

    def get_successful_refunds(self, obj):
        return self._get_balance(obj)['successful_refunds']

    def get_refunded_from_applied(self, obj):
        return self._get_balance(obj)['refunded_from_applied']

    def get_net_applied(self, obj):
        return self._get_balance(obj)['net_applied']

    def get_overpayment(self, obj):
        return self._get_balance(obj)['overpayment']

    def get_pending_refund_due(self, obj):
        return self._get_balance(obj)['pending_refund_due']

class CreateInvoiceSerializer(serializers.Serializer):
    customer = serializers.PrimaryKeyRelatedField(queryset=Customer.objects.all())
    invoice_number = serializers.CharField(max_length=50, required=False, allow_blank=True)
    tax_amount = serializers.DecimalField(max_digits=12, decimal_places=2, required=False, min_value=0)
    discount_amount = serializers.DecimalField(max_digits=12, decimal_places=2, required=False, min_value=0)
    due_date = serializers.DateField(required=False, allow_null=True)
    notes = serializers.CharField(required=False, allow_blank=True)
    save_as_draft = serializers.BooleanField(required=False, default=False)
    items = InvoiceItemSerializer(many=True, write_only=True)

    def validate_items(self, items):
        if not items:
            raise serializers.ValidationError("Invoice must have at least one item.")
        return items
        
class UpdateInvoiceSerializer(serializers.Serializer):
    tax_amount = serializers.DecimalField(max_digits=12, decimal_places=2, required=False, min_value=0)
    discount_amount = serializers.DecimalField(max_digits=12, decimal_places=2, required=False, min_value=0)
    due_date = serializers.DateField(required=False, allow_null=True)
    notes = serializers.CharField(required=False, allow_blank=True)
