import uuid
from django.db import models
from django.core.validators import MinValueValidator
from decimal import Decimal
from customers.models import Merchant, Customer
from invoices.models import Invoice

class PaymentRequestStatus(models.TextChoices):
    CREATED = 'CREATED', 'Created'
    ACTIVE = 'ACTIVE', 'Active'
    EXPIRED = 'EXPIRED', 'Expired'
    COMPLETED = 'COMPLETED', 'Completed'
    CANCELLED = 'CANCELLED', 'Cancelled'

class PaymentTransactionStatus(models.TextChoices):
    CREATED = 'CREATED', 'Created'
    PENDING = 'PENDING', 'Pending'
    SUCCESS = 'SUCCESS', 'Success'
    FAILED = 'FAILED', 'Failed'
    CANCELLED = 'CANCELLED', 'Cancelled'
    REFUNDED = 'REFUNDED', 'Refunded'

class PaymentSource(models.TextChoices):
    UPI = 'UPI', 'UPI'
    BANK = 'BANK', 'Bank'
    PAYMENT_GATEWAY = 'PAYMENT_GATEWAY', 'Payment Gateway'
    CASH = 'CASH', 'Cash'
    CARD = 'CARD', 'Card'
    OTHER = 'OTHER', 'Other'

class RefundStatus(models.TextChoices):
    PENDING = 'REFUND_PENDING', 'Refund Pending'
    PROCESSING = 'REFUND_PROCESSING', 'Refund Processing'
    REFUNDED = 'REFUNDED', 'Refunded'
    FAILED = 'REFUND_FAILED', 'Refund Failed'
    CANCELLED = 'CANCELLED', 'Cancelled'

class RefundMethod(models.TextChoices):
    ORIGINAL_UPI = 'ORIGINAL_UPI', 'Original UPI'
    BANK_TRANSFER = 'BANK_TRANSFER', 'Bank Transfer'
    CASH = 'CASH', 'Cash'
    OTHER = 'OTHER', 'Other'

class PaymentRequest(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    merchant = models.ForeignKey(Merchant, on_delete=models.CASCADE, related_name='payment_requests')
    customer = models.ForeignKey(Customer, on_delete=models.SET_NULL, null=True, blank=True, related_name='payment_requests')
    invoice = models.ForeignKey(Invoice, on_delete=models.SET_NULL, null=True, blank=True, related_name='payment_requests')
    
    amount = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal('0.01'))])
    currency = models.CharField(max_length=10, default='INR')
    
    reference = models.CharField(max_length=100, unique=True)
    status = models.CharField(max_length=20, choices=PaymentRequestStatus.choices, default=PaymentRequestStatus.CREATED)
    
    expires_at = models.DateTimeField(null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['merchant', 'status']),
            models.Index(fields=['reference']),
        ]

    def __str__(self):
        return f"{self.reference} - {self.amount} {self.currency}"

class PaymentTransaction(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    merchant = models.ForeignKey(Merchant, on_delete=models.CASCADE, related_name='transactions')
    customer = models.ForeignKey(Customer, on_delete=models.SET_NULL, null=True, blank=True, related_name='transactions')
    invoice = models.ForeignKey(Invoice, on_delete=models.SET_NULL, null=True, blank=True, related_name='transactions')
    
    amount = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal('0.01'))])
    applied_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'), validators=[MinValueValidator(Decimal('0.00'))])
    currency = models.CharField(max_length=10, default='INR')
    
    @property
    def unapplied_amount(self):
        return max(Decimal('0.00'), self.amount - self.applied_amount)
    
    transaction_reference = models.CharField(max_length=100, unique=True)
    provider_transaction_id = models.CharField(max_length=255, blank=True)
    utr = models.CharField(max_length=100, blank=True)
    provider = models.CharField(max_length=50, default='MOCK_PROVIDER')
    source = models.CharField(max_length=20, choices=PaymentSource.choices, default=PaymentSource.OTHER)
    
    status = models.CharField(max_length=20, choices=PaymentTransactionStatus.choices, default=PaymentTransactionStatus.CREATED)
    payment_method = models.CharField(max_length=50, blank=True)
    
    payment_timestamp = models.DateTimeField(null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.CheckConstraint(check=models.Q(amount__gt=Decimal('0.00')), name='payments_paymenttransaction_amount_positive'),
            models.CheckConstraint(
                check=models.Q(applied_amount__gte=Decimal('0.00')) & models.Q(applied_amount__lte=models.F('amount')),
                name='payments_paymenttransaction_applied_bounds',
            ),
            models.CheckConstraint(
                check=models.Q(applied_amount=Decimal('0.00')) | models.Q(invoice__isnull=False),
                name='payments_paymenttransaction_applied_requires_invoice',
            ),
            models.CheckConstraint(
                check=models.Q(status__in=[PaymentTransactionStatus.SUCCESS, PaymentTransactionStatus.REFUNDED]) | models.Q(applied_amount=Decimal('0.00')),
                name='payments_paymenttransaction_non_success_unapplied',
            ),
            models.UniqueConstraint(
                fields=['merchant', 'provider', 'provider_transaction_id'], 
                condition=~models.Q(provider_transaction_id=''), 
                name='payments_paymenttransaction_unique_provider_tx'
            )
        ]
        indexes = [
            models.Index(fields=['merchant', 'status']),
            models.Index(fields=['provider_transaction_id']),
            models.Index(fields=['utr']),
            models.Index(fields=['transaction_reference']),
            models.Index(fields=['source']),
            models.Index(fields=['payment_method']),
            models.Index(fields=['provider']),
        ]

    def __str__(self):
        return f"{self.transaction_reference} - {self.amount} {self.currency} ({self.status})"

class StatementImportJobStatus(models.TextChoices):
    PENDING = 'PENDING', 'Pending'
    PROCESSING = 'PROCESSING', 'Processing'
    COMPLETED = 'COMPLETED', 'Completed'
    PARTIAL_FAILURE = 'PARTIAL_FAILURE', 'Partial Failure'
    FAILED = 'FAILED', 'Failed'

class StatementImportJob(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    merchant = models.ForeignKey(Merchant, on_delete=models.CASCADE, related_name='import_jobs')
    
    provider = models.CharField(max_length=50)
    filename = models.CharField(max_length=255)
    file_content = models.TextField()  # Store raw CSV here
    
    status = models.CharField(max_length=20, choices=StatementImportJobStatus.choices, default=StatementImportJobStatus.PENDING)
    
    total_rows = models.IntegerField(default=0)
    created = models.IntegerField(default=0)
    debits_skipped = models.IntegerField(default=0)
    duplicates = models.IntegerField(default=0)
    failed = models.IntegerField(default=0)
    
    errors = models.JSONField(default=list, blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['merchant', 'status']),
            models.Index(fields=['created_at']),
        ]

    def __str__(self):
        return f"{self.filename} - {self.status}"

class Refund(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    merchant = models.ForeignKey(Merchant, on_delete=models.CASCADE, related_name='refunds')
    customer = models.ForeignKey(Customer, on_delete=models.SET_NULL, null=True, blank=True, related_name='refunds')
    
    original_payment = models.OneToOneField(
        PaymentTransaction, 
        on_delete=models.PROTECT, 
        related_name='refund_obligation',
        help_text="The original payment that resulted in this overpayment refund obligation."
    )
    invoice = models.ForeignKey(Invoice, on_delete=models.SET_NULL, null=True, blank=True, related_name='refunds')
    
    amount = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal('0.01'))])
    
    status = models.CharField(max_length=30, choices=RefundStatus.choices, default=RefundStatus.PENDING)
    method = models.CharField(max_length=30, choices=RefundMethod.choices, blank=True, null=True)
    
    reference = models.CharField(max_length=100, blank=True, null=True, help_text="Reference ID from the payment provider for the executed refund")
    reason = models.TextField(blank=True, default="Customer overpayment")
    failure_reason = models.TextField(blank=True, null=True)
    
    processed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['merchant', 'status']),
            models.Index(fields=['created_at']),
        ]

    def __str__(self):
        return f"Refund {self.id} - {self.amount} ({self.status})"
