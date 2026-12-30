import uuid
from django.db import models
from decimal import Decimal
from customers.models import Merchant
from invoices.models import Invoice
from payments.models import PaymentTransaction

class MatchType(models.TextChoices):
    EXACT_MATCH = 'EXACT_MATCH', 'Exact Match'
    PARTIAL_MATCH = 'PARTIAL_MATCH', 'Partial Match'
    OVERPAYMENT = 'OVERPAYMENT', 'Overpayment'
    UNMATCHED_PAYMENT = 'UNMATCHED_PAYMENT', 'Unmatched Payment'
    UNPAID_INVOICE = 'UNPAID_INVOICE', 'Unpaid Invoice'
    POSSIBLE_MATCH = 'POSSIBLE_MATCH', 'Possible Match'

class ReconciliationStatus(models.TextChoices):
    AUTO_MATCHED = 'AUTO_MATCHED', 'Auto Matched'
    PENDING_REVIEW = 'PENDING_REVIEW', 'Pending Review'
    UNMATCHED = 'UNMATCHED', 'Unmatched'
    CONFIRMED = 'CONFIRMED', 'Confirmed'
    REJECTED = 'REJECTED', 'Rejected'

class ReconciliationRecord(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    merchant = models.ForeignKey(Merchant, on_delete=models.CASCADE, related_name='reconciliation_records')
    customer = models.ForeignKey('customers.Customer', on_delete=models.SET_NULL, null=True, blank=True, related_name='reconciliation_records')
    
    invoice = models.OneToOneField(Invoice, on_delete=models.SET_NULL, null=True, blank=True, related_name='reconciliation_record')
    payment = models.OneToOneField(PaymentTransaction, on_delete=models.SET_NULL, null=True, blank=True, related_name='reconciliation_record')
    
    candidate_invoice = models.ForeignKey(
        Invoice,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="candidate_reconciliations"
    )
    
    match_type = models.CharField(max_length=50, choices=MatchType.choices)
    status = models.CharField(max_length=50, choices=ReconciliationStatus.choices)
    
    expected_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    received_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    difference_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    
    confidence_score = models.IntegerField(default=100) # 0 to 100
    matching_reason = models.TextField(blank=True)
    match_signals = models.JSONField(default=dict, blank=True)
    alternative_candidates = models.JSONField(default=list, blank=True)
    
    matched_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['merchant', 'match_type']),
            models.Index(fields=['merchant', 'status']),
        ]

    def __str__(self):
        return f"{self.match_type} - Score: {self.confidence_score}"


class ReconciliationAuditLog(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    record = models.ForeignKey(ReconciliationRecord, on_delete=models.CASCADE, related_name='audit_logs')
    action = models.CharField(max_length=50)
    old_status = models.CharField(max_length=50, null=True, blank=True)
    new_status = models.CharField(max_length=50)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    from django.conf import settings
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    
    class Meta:
        ordering = ['-created_at']
        
    def __str__(self):
        return f"{self.action} for {self.record.id}"

