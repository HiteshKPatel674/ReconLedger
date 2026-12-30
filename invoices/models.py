import uuid
from decimal import Decimal

from django.db import models
from django.core.validators import MinValueValidator
from django.db.models import Sum

from customers.models import Merchant, Customer


class InvoiceStatus(models.TextChoices):
    DRAFT = 'DRAFT', 'Draft'
    ISSUED = 'ISSUED', 'Issued'
    PAID = 'PAID', 'Paid'
    CANCELLED = 'CANCELLED', 'Cancelled'
    OVERDUE = 'OVERDUE', 'Overdue'


class Invoice(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    merchant = models.ForeignKey(
        Merchant,
        on_delete=models.CASCADE,
        related_name='invoices'
    )

    customer = models.ForeignKey(
        Customer,
        on_delete=models.CASCADE,
        related_name='invoices'
    )

    invoice_number = models.CharField(max_length=50)

    subtotal = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0.00'))]
    )

    tax_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0.00'))]
    )

    discount_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0.00'))]
    )

    total_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0.00'))]
    )

    currency = models.CharField(max_length=10, default='INR')

    status = models.CharField(
        max_length=20,
        choices=InvoiceStatus.choices,
        default=InvoiceStatus.DRAFT
    )

    issue_date = models.DateField(null=True, blank=True)
    due_date = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        unique_together = ('merchant', 'invoice_number')
        constraints = [
            models.CheckConstraint(check=models.Q(subtotal__gte=Decimal('0.00')), name='invoices_invoice_subtotal_positive'),
            models.CheckConstraint(check=models.Q(tax_amount__gte=Decimal('0.00')), name='invoices_invoice_tax_positive'),
            models.CheckConstraint(check=models.Q(discount_amount__gte=Decimal('0.00')), name='invoices_invoice_discount_positive'),
            models.CheckConstraint(check=models.Q(total_amount__gte=Decimal('0.00')), name='invoices_invoice_total_positive'),
        ]
        indexes = [
            models.Index(fields=['merchant', 'status']),
            models.Index(fields=['merchant', 'invoice_number']),
            models.Index(fields=['customer', 'status']),
        ]

    def recalculate_totals(self):
        subtotal = self.items.aggregate(
            total=Sum('total_price')
        )['total'] or Decimal('0.00')

        self.subtotal = subtotal

        self.total_amount = (
            self.subtotal
            + self.tax_amount
            - self.discount_amount
        )

        self.save(
            update_fields=[
                'subtotal',
                'total_amount',
                'updated_at'
            ]
        )

    def __str__(self):
        return f"{self.invoice_number} - {self.customer.name}"


class InvoiceItem(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    invoice = models.ForeignKey(
        Invoice,
        on_delete=models.CASCADE,
        related_name='items'
    )

    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)

    quantity = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))]
    )

    unit_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.00'))]
    )

    total_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        editable=False
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['created_at']
        constraints = [
            models.CheckConstraint(check=models.Q(quantity__gt=Decimal('0.00')), name='invoices_invoiceitem_quantity_positive'),
            models.CheckConstraint(check=models.Q(unit_price__gte=Decimal('0.00')), name='invoices_invoiceitem_unit_price_positive'),
        ]

    def save(self, *args, **kwargs):
        self.total_price = self.quantity * self.unit_price

        super().save(*args, **kwargs)

        self.invoice.recalculate_totals()

        if self.invoice.total_amount < Decimal('0.00'):
            raise ValueError("Total amount cannot be negative")