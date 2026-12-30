from rest_framework import serializers
from reconciliation.models import ReconciliationRecord
from invoices.models import Invoice
from payments.models import PaymentTransaction
from ai_engine.models import AIExplanation
from reconciliation.priority import calculate_review_priority

class ReviewQueueInvoiceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Invoice
        fields = ['id', 'invoice_number', 'total_amount', 'due_date', 'status']

class ReviewQueuePaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = PaymentTransaction
        fields = ['id', 'amount', 'payment_timestamp', 'status']

class ReviewQueueRecordSerializer(serializers.ModelSerializer):
    candidate_invoice = ReviewQueueInvoiceSerializer()
    payment = ReviewQueuePaymentSerializer()
    review_priority = serializers.SerializerMethodField()
    ai_explanation = serializers.SerializerMethodField()

    class Meta:
        model = ReconciliationRecord
        fields = [
            'id', 'match_type', 'status', 'expected_amount', 'received_amount', 
            'confidence_score', 'candidate_invoice', 'payment', 
            'review_priority', 'ai_explanation', 'created_at'
        ]

    def get_review_priority(self, obj):
        return calculate_review_priority(obj)

    def get_ai_explanation(self, obj):
        try:
            return obj.ai_explanation.explanation
        except AIExplanation.DoesNotExist:
            return None
