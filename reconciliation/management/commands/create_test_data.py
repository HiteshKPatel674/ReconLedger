from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from django.utils import timezone
from decimal import Decimal
from customers.models import Merchant, Customer
from invoices.models import Invoice, InvoiceItem
from payments.models import PaymentTransaction, PaymentTransactionStatus
from reconciliation.services import run_reconciliation_for_merchant
from reconciliation.models import ReconciliationRecord, MatchType

class Command(BaseCommand):
    help = 'Creates test data for Payment Flow verification'

    def handle(self, *args, **options):
        User = get_user_model()
        user = User.objects.filter(email='test@gmail.com').first()
        if not user:
            user = User.objects.create_superuser(email='test@gmail.com', password='password123')
            self.stdout.write(self.style.SUCCESS('Created superuser test@gmail.com'))
            
        merchant, _ = Merchant.objects.get_or_create(owner=user, defaults={'business_name': 'Test Store'})
        customer, _ = Customer.objects.get_or_create(merchant=merchant, name='Rahul', defaults={'phone_number': '9876543210'})
        
        invoice, created = Invoice.objects.get_or_create(
            merchant=merchant, 
            invoice_number='INV-001',
            defaults={
                'customer': customer,
                'issue_date': timezone.now().date(),
                'due_date': timezone.now().date(),
            }
        )
        
        if created:
            InvoiceItem.objects.create(
                invoice=invoice,
                name='biscuit',
                quantity=5,
                unit_price=Decimal('50.00')
            )
            invoice.refresh_from_db()
            invoice.save()
            self.stdout.write(self.style.SUCCESS(f'Created invoice {invoice.invoice_number}'))

        pt, pt_created = PaymentTransaction.objects.update_or_create(
            transaction_reference='TXN-TEST-250',
            merchant=merchant,
            defaults={
                'amount': Decimal('250.00'),
                'customer': customer,
                'status': PaymentTransactionStatus.SUCCESS,
                'payment_timestamp': timezone.now(),
            }
        )
        if pt_created:
            self.stdout.write(self.style.SUCCESS(f'Created payment {pt.transaction_reference}'))

        self.stdout.write(f"Merchant: {merchant.business_name}")
        self.stdout.write(f"Customer: {customer.name}")
        self.stdout.write(f"Invoice: {invoice.invoice_number}, Total Amount: {invoice.total_amount}")
        self.stdout.write(f"Payment: {pt.transaction_reference}, Amount: {pt.amount}")

        self.stdout.write("Running Reconciliation...")
        run_reconciliation_for_merchant(merchant)
        
        rec = ReconciliationRecord.objects.filter(invoice=invoice).first()
        if rec:
            self.stdout.write(self.style.SUCCESS(f"Reconciliation Result for {invoice.invoice_number}: {rec.match_type} (Score: {rec.confidence_score})"))
            
        pt_rec = ReconciliationRecord.objects.filter(payment=pt).first()
        if pt_rec:
            self.stdout.write(self.style.SUCCESS(f"Reconciliation Result for {pt.transaction_reference}: {pt_rec.match_type} (Status: {pt_rec.status}, Candidate: {pt_rec.candidate_invoice})"))
