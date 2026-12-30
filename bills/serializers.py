from rest_framework import serializers
from decimal import Decimal
from .models import HandwrittenBill


class BillCorrectionItemSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=255, allow_blank=False)
    description = serializers.CharField(required=False, allow_blank=True, default='')
    quantity = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal('0.01'))
    unit_price = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal('0.00'))


class BillCorrectionSerializer(serializers.Serializer):
    invoice_number = serializers.CharField(max_length=50, allow_blank=False)
    items = BillCorrectionItemSerializer(many=True, allow_empty=False, max_length=100)
    tax_amount = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal('0.00'), default=Decimal('0.00'))
    discount_amount = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal('0.00'), default=Decimal('0.00'))
    total_amount = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal('0.01'))
    currency = serializers.CharField(max_length=10, default='INR')
    customer = serializers.UUIDField(required=False, allow_null=True)

    def validate(self, attrs):
        subtotal = sum((item['quantity'] * item['unit_price'] for item in attrs['items']), Decimal('0.00')).quantize(Decimal('0.01'))
        if attrs['discount_amount'] > subtotal + attrs['tax_amount']:
            raise serializers.ValidationError({'discount_amount': 'Discount cannot exceed subtotal plus tax.'})
        expected_total = subtotal + attrs['tax_amount'] - attrs['discount_amount']
        if abs(expected_total - attrs['total_amount']) > Decimal('0.01'):
            raise serializers.ValidationError({'total_amount': f'Expected {expected_total:.2f} from item totals, tax, and discount.'})
        attrs['subtotal'] = subtotal
        return attrs

class HandwrittenBillSerializer(serializers.ModelSerializer):
    class Meta:
        model = HandwrittenBill
        fields = [
            'id', 'merchant', 'customer', 'image', 'status', 
            'extracted_data', 'error_info', 'invoice', 
            'confidence_score', 'created_at', 'updated_at'
        ]
        read_only_fields = [
            'id', 'merchant', 'status', 'extracted_data', 
            'error_info', 'invoice', 'confidence_score', 
            'created_at', 'updated_at'
        ]

