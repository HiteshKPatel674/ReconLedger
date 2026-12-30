from django.contrib import admin
from .models import Merchant, Customer

@admin.register(Merchant)
class MerchantAdmin(admin.ModelAdmin):
    list_display = ('business_name', 'owner', 'email', 'phone_number', 'is_active', 'created_at')
    search_fields = ('business_name', 'email', 'phone_number', 'owner__email')
    list_filter = ('is_active', 'business_type', 'currency')
    readonly_fields = ('id', 'created_at', 'updated_at')

@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ('name', 'merchant', 'phone_number', 'email', 'is_active', 'created_at')
    search_fields = ('name', 'email', 'phone_number', 'merchant__business_name')
    list_filter = ('is_active',)
    readonly_fields = ('id', 'created_at', 'updated_at')
