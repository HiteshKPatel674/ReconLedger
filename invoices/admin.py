from django.contrib import admin
from .models import Invoice, InvoiceItem

class InvoiceItemInline(admin.TabularInline):
    model = InvoiceItem
    extra = 0
    readonly_fields = ('total_price', 'created_at', 'updated_at')

@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = ('invoice_number', 'merchant', 'customer', 'status', 'total_amount', 'issue_date', 'due_date')
    list_filter = ('status', 'issue_date')
    search_fields = ('invoice_number', 'merchant__business_name', 'customer__name')
    readonly_fields = ('id', 'subtotal', 'total_amount', 'created_at', 'updated_at')
    inlines = [InvoiceItemInline]

@admin.register(InvoiceItem)
class InvoiceItemAdmin(admin.ModelAdmin):
    list_display = ('invoice', 'name', 'quantity', 'unit_price', 'total_price')
    readonly_fields = ('id', 'total_price', 'created_at', 'updated_at')
