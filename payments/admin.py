from django.contrib import admin
from .models import PaymentRequest, PaymentTransaction

@admin.register(PaymentRequest)
class PaymentRequestAdmin(admin.ModelAdmin):
    list_display = ('reference', 'merchant', 'customer', 'invoice', 'amount', 'currency', 'status', 'created_at')
    list_filter = ('status', 'currency')
    search_fields = ('reference', 'merchant__business_name', 'customer__name', 'invoice__invoice_number')
    readonly_fields = ('id', 'reference', 'created_at', 'updated_at')

@admin.register(PaymentTransaction)
class PaymentTransactionAdmin(admin.ModelAdmin):
    list_display = ('transaction_reference', 'merchant', 'amount', 'currency', 'status', 'provider', 'provider_transaction_id', 'utr', 'payment_timestamp')
    list_filter = ('status', 'provider', 'currency')
    search_fields = ('transaction_reference', 'provider_transaction_id', 'utr', 'merchant__business_name', 'customer__name')
    readonly_fields = ('id', 'transaction_reference', 'created_at', 'updated_at')
