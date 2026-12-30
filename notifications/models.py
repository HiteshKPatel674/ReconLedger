import uuid
from django.db import models
from customers.models import Customer, Merchant
from invoices.models import Invoice
from reconciliation.models import ReconciliationRecord

class NotificationType(models.TextChoices):
    PAYMENT_RECEIVED = 'PAYMENT_RECEIVED', 'Payment Received'
    PARTIAL_PAYMENT = 'PARTIAL_PAYMENT', 'Partial Payment'
    RECONCILIATION_REVIEW = 'RECONCILIATION_REVIEW', 'Reconciliation Review'
    RECONCILIATION_CONFIRMED = 'RECONCILIATION_CONFIRMED', 'Reconciliation Confirmed'
    RECONCILIATION_REJECTED = 'RECONCILIATION_REJECTED', 'Reconciliation Rejected'
    INVOICE_PAID = 'INVOICE_PAID', 'Invoice Paid'
    INVOICE_OVERDUE = 'INVOICE_OVERDUE', 'Invoice Overdue'
    CUSTOMER_PAYMENT_PENDING = 'CUSTOMER_PAYMENT_PENDING', 'Customer Payment Pending'
    REFUND_PROCESSED = 'REFUND_PROCESSED', 'Refund Processed'

class Notification(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    merchant = models.ForeignKey(Merchant, on_delete=models.CASCADE, related_name='notifications')
    notification_type = models.CharField(max_length=50, choices=NotificationType.choices)
    title = models.CharField(max_length=255)
    message = models.TextField()
    
    # Optional relationships to link to relevant objects for deep-linking
    related_invoice = models.ForeignKey(Invoice, on_delete=models.SET_NULL, null=True, blank=True, related_name='notifications')
    related_customer = models.ForeignKey(Customer, on_delete=models.SET_NULL, null=True, blank=True, related_name='notifications')
    related_reconciliation = models.ForeignKey(ReconciliationRecord, on_delete=models.SET_NULL, null=True, blank=True, related_name='notifications')
    
    # Optional field for deduplication / idempotency
    idempotency_key = models.CharField(max_length=255, null=True, blank=True)
    
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['merchant', 'is_read', '-created_at']),
            models.Index(fields=['merchant', 'notification_type', 'idempotency_key']),
        ]

    def __str__(self):
        return f"{self.notification_type} - {self.merchant.business_name}"
