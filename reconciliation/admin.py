from django.contrib import admin
from .models import ReconciliationRecord

@admin.register(ReconciliationRecord)
class ReconciliationRecordAdmin(admin.ModelAdmin):
    list_display = ('id', 'merchant', 'match_type', 'status', 'expected_amount', 'received_amount', 'difference_amount', 'confidence_score', 'matched_at')
    list_filter = ('match_type', 'status')
    search_fields = ('merchant__business_name', 'invoice__invoice_number', 'payment__transaction_reference')
    readonly_fields = ('id', 'expected_amount', 'received_amount', 'difference_amount', 'created_at', 'updated_at')
