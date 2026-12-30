from django.core.management.base import BaseCommand
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db.models import F
from payments.models import PaymentTransaction

class Command(BaseCommand):
    help = 'Read-only preview of historical payment rows with unapplied excess; does not create refunds.'

    def handle(self, *args, **kwargs):
        self.stdout.write("Read-only historical excess scan; no refund obligations will be created.")

        # Find all payments where the amount is strictly greater than the applied amount
        # and it has been applied to an invoice.
        payments = PaymentTransaction.objects.filter(
            invoice__isnull=False,
            amount__gt=F('applied_amount')
        )
        
        rows = list(payments.select_related('invoice').values_list(
            'amount', 'applied_amount', 'currency', 'status', 'invoice__currency',
        ))
        candidate_count = 0
        candidate_amount = Decimal('0.00')
        for amount, applied, currency, status, invoice_currency in rows:
            excess = amount - applied
            if excess <= Decimal('0.00'):
                continue
            candidate_count += 1
            candidate_amount += excess
        self.stdout.write(
            f"Rows with amount above applied amount: {candidate_count}; "
            f"arithmetic excess {candidate_amount:.2f} (mixed-source triage only)."
        )
        self.stdout.write(self.style.WARNING(
            "No automatic refund is safe from arithmetic alone. Verify payment provenance and obtain an approved row-level manifest."
        ))
