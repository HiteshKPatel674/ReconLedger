from django.test import TestCase
from decimal import Decimal

from customers.models import Merchant, Customer
from invoices.models import Invoice
from reconciliation.models import ReconciliationRecord, MatchType, ReconciliationStatus
from .models import AIExplanation
from .services import MockReconciliationExplainer

from django.contrib.auth import get_user_model

User = get_user_model()

class AIExplainerTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email='merchA@test.com', password='foo')
        self.merchant = Merchant.objects.create(owner=self.user, business_name='Biz A')
        self.customer = Customer.objects.create(merchant=self.merchant, name='Cust A')
        self.invoice = Invoice.objects.create(
            merchant=self.merchant, customer=self.customer, 
            invoice_number='INV-AI', total_amount=Decimal('100.00')
        )
        self.record = ReconciliationRecord.objects.create(
            merchant=self.merchant,
            candidate_invoice=self.invoice,
            match_type=MatchType.POSSIBLE_MATCH,
            status=ReconciliationStatus.PENDING_REVIEW,
            received_amount=Decimal('100.00'),
            confidence_score=90
        )

    def test_mock_explainer_generates_and_saves(self):
        explainer = MockReconciliationExplainer()
        explanation_obj = explainer.process_and_save(self.record)
        
        self.assertIsInstance(explanation_obj, AIExplanation)
        self.assertIn('100.00', explanation_obj.explanation)
        self.assertIn('INV-AI', explanation_obj.explanation)
        self.assertIn('90', explanation_obj.explanation)
        
        # Verify it was saved to DB
        self.assertEqual(AIExplanation.objects.count(), 1)
        self.assertEqual(AIExplanation.objects.first().record, self.record)
