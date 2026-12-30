import uuid
from django.db import models
from customers.models import Merchant, Customer
from invoices.models import Invoice
from .validators import validate_image_format, validate_image_size, validate_image_integrity

class BillStatus(models.TextChoices):
    UPLOADED = 'UPLOADED', 'Uploaded'
    PROCESSING = 'PROCESSING', 'Processing'
    EXTRACTED = 'EXTRACTED', 'Extracted'
    VALIDATED = 'VALIDATED', 'Validated'
    FAILED = 'FAILED', 'Failed'
    REVIEW_REQUIRED = 'REVIEW_REQUIRED', 'Review Required'
    INVOICE_CREATED = 'INVOICE_CREATED', 'Invoice Created'

class HandwrittenBill(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    
    merchant = models.ForeignKey(
        Merchant, 
        on_delete=models.CASCADE, 
        related_name='bills'
    )
    
    customer = models.ForeignKey(
        Customer, 
        on_delete=models.SET_NULL, 
        null=True, 
        blank=True, 
        related_name='bills'
    )
    
    image = models.ImageField(
        upload_to='bills/%Y/%m/%d/',
        validators=[validate_image_format, validate_image_size, validate_image_integrity]
    )
    
    status = models.CharField(
        max_length=20, 
        choices=BillStatus.choices, 
        default=BillStatus.UPLOADED
    )
    
    extracted_data = models.JSONField(default=dict, blank=True)
    error_info = models.TextField(blank=True)
    
    invoice = models.ForeignKey(
        Invoice, 
        on_delete=models.SET_NULL, 
        null=True, 
        blank=True, 
        related_name='source_bills'
    )
    
    confidence_score = models.IntegerField(null=True, blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['merchant', 'status']),
        ]

    def __str__(self):
        return f"Bill {self.id} - {self.get_status_display()}"
