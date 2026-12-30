import datetime
from decimal import Decimal
from django.test import TestCase

from customers.models import Merchant, Customer
from invoices.models import Invoice
from payments.models import PaymentTransaction
from .models import ReconciliationRecord, MatchType, ReconciliationStatus
from .priority import calculate_review_priority

from django.contrib.auth import get_user_model

User = get_user_model()

class PriorityTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email='merchA@test.com', password='foo')
        self.merchant = Merchant.objects.create(owner=self.user, business_name='Biz A')
        self.customer = Customer.objects.create(merchant=self.merchant, name='Cust A')
        
    def test_not_pending_review(self):
        record = ReconciliationRecord(status=ReconciliationStatus.AUTO_MATCHED)
        self.assertEqual(calculate_review_priority(record), 'NONE')

    def test_possible_match_high(self):
        record = ReconciliationRecord(
            status=ReconciliationStatus.PENDING_REVIEW,
            match_type=MatchType.POSSIBLE_MATCH,
            confidence_score=95
        )
        self.assertEqual(calculate_review_priority(record), 'HIGH')

    def test_possible_match_medium(self):
        record = ReconciliationRecord(
            status=ReconciliationStatus.PENDING_REVIEW,
            match_type=MatchType.POSSIBLE_MATCH,
            confidence_score=75
        )
        self.assertEqual(calculate_review_priority(record), 'MEDIUM')

    def test_possible_match_low(self):
        record = ReconciliationRecord(
            status=ReconciliationStatus.PENDING_REVIEW,
            match_type=MatchType.POSSIBLE_MATCH,
            confidence_score=60
        )
        self.assertEqual(calculate_review_priority(record), 'LOW')

    def test_unmatched_payment_high(self):
        record = ReconciliationRecord(
            status=ReconciliationStatus.PENDING_REVIEW,
            match_type=MatchType.UNMATCHED_PAYMENT,
            received_amount=Decimal('15000.00')
        )
        self.assertEqual(calculate_review_priority(record), 'HIGH')

    def test_unmatched_payment_medium(self):
        record = ReconciliationRecord(
            status=ReconciliationStatus.PENDING_REVIEW,
            match_type=MatchType.UNMATCHED_PAYMENT,
            received_amount=Decimal('5000.00')
        )
        self.assertEqual(calculate_review_priority(record), 'MEDIUM')

    def test_unpaid_invoice_high(self):
        invoice = Invoice(due_date=datetime.date.today() - datetime.timedelta(days=5))
        record = ReconciliationRecord(
            status=ReconciliationStatus.PENDING_REVIEW,
            match_type=MatchType.UNPAID_INVOICE,
            invoice=invoice
        )
        self.assertEqual(calculate_review_priority(record), 'HIGH')

    def test_unpaid_invoice_medium(self):
        invoice = Invoice(due_date=datetime.date.today() + datetime.timedelta(days=5))
        record = ReconciliationRecord(
            status=ReconciliationStatus.PENDING_REVIEW,
            match_type=MatchType.UNPAID_INVOICE,
            invoice=invoice
        )
        self.assertEqual(calculate_review_priority(record), 'MEDIUM')

    def test_partial_match_medium(self):
        record = ReconciliationRecord(
            status=ReconciliationStatus.PENDING_REVIEW,
            match_type=MatchType.PARTIAL_MATCH
        )
        self.assertEqual(calculate_review_priority(record), 'MEDIUM')
