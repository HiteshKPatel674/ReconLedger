from django.contrib import admin
from .models import HandwrittenBill, BillStatus
from .services.local_extraction import LocalBillExtractor
from .services.validation import validate_extracted_data
from .services.invoice_creation import create_invoice_from_bill
from django.contrib import messages

@admin.register(HandwrittenBill)
class HandwrittenBillAdmin(admin.ModelAdmin):
    list_display = ('id', 'merchant', 'customer', 'status', 'confidence_score', 'invoice', 'created_at')
    list_filter = ('status', 'merchant', 'created_at')
    search_fields = ('merchant__business_name', 'customer__name', 'extracted_data__icontains')
    readonly_fields = ('id', 'created_at', 'updated_at')
    actions = ['extract_bill', 'validate_bill', 'create_invoice']
    
    def extract_bill(self, request, queryset):
        extractor = LocalBillExtractor()
        for bill in queryset:
            try:
                bill.status = BillStatus.PROCESSING
                bill.save(update_fields=['status'])
                extractor.extract_bill_data(bill)
                self.message_user(request, f"Successfully extracted data for bill {bill.id}.")
            except Exception as e:
                bill.status = BillStatus.FAILED
                bill.error_info = str(e)
                bill.save(update_fields=['status', 'error_info'])
                self.message_user(request, f"Failed extraction for bill {bill.id}: {e}", level=messages.ERROR)
    extract_bill.short_description = "Run Extraction"
    
    def validate_bill(self, request, queryset):
        for bill in queryset:
            if bill.status not in [BillStatus.EXTRACTED, BillStatus.REVIEW_REQUIRED]:
                self.message_user(request, f"Bill {bill.id} is not ready for validation.", level=messages.WARNING)
                continue
                
            errors = validate_extracted_data(bill)
            if errors:
                self.message_user(request, f"Validation failed for bill {bill.id}. Review required.", level=messages.ERROR)
            else:
                self.message_user(request, f"Successfully validated bill {bill.id}.")
    validate_bill.short_description = "Validate Extraction"

    def create_invoice(self, request, queryset):
        for bill in queryset:
            if bill.status != BillStatus.VALIDATED:
                self.message_user(request, f"Bill {bill.id} is not VALIDATED. Cannot create invoice.", level=messages.WARNING)
                continue
                
            try:
                invoice = create_invoice_from_bill(bill)
                self.message_user(request, f"Successfully created Invoice {invoice.invoice_number} from bill {bill.id}.")
            except Exception as e:
                self.message_user(request, f"Failed to create invoice for bill {bill.id}: {e}", level=messages.ERROR)
    create_invoice.short_description = "Create Invoice"
