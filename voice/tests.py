from django.test import TestCase
from rest_framework.test import APIClient
from django.core.files.uploadedfile import SimpleUploadedFile
from unittest.mock import patch
from authentication.models import User
from customers.models import Customer, Merchant
from invoices.models import Invoice, InvoiceStatus
from payments.models import PaymentTransaction
from decimal import Decimal
from voice.schemas import VoiceIntentExtraction, VoiceIntentBase
from voice.approvals import issue_voice_action_approval
from voice.approvals import VoiceApprovalError, verify_voice_action_approval
from voice.serializers import VoiceExecutionSerializer
import json

class VoiceCommandTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(email='merchant@example.com', password='password123')
        self.merchant = Merchant.objects.create(owner=self.user, business_name="Test Business")
        self.client.force_authenticate(user=self.user)
        
        self.customer1 = Customer.objects.create(merchant=self.merchant, name="Rahul Sharma", email="rahul@example.com", phone_number="1234567890")
        self.customer2 = Customer.objects.create(merchant=self.merchant, name="Rahul Verma", email="rahul.v@example.com", phone_number="0987654321")
        self.customer3 = Customer.objects.create(merchant=self.merchant, name="Amit Singh", email="amit@example.com", phone_number="1112223333")
        
        self.invoice1 = Invoice.objects.create(
            merchant=self.merchant, customer=self.customer1,
            subtotal=Decimal('500.00'), total_amount=Decimal('500.00'), due_date='2024-01-01',
            invoice_number='INV-001', status=InvoiceStatus.ISSUED
        )
        self.invoice2 = Invoice.objects.create(
            merchant=self.merchant, customer=self.customer1,
            subtotal=Decimal('1000.00'), total_amount=Decimal('1000.00'), due_date='2024-01-02',
            invoice_number='INV-002', status=InvoiceStatus.ISSUED
        )
        self.invoice3 = Invoice.objects.create(
            merchant=self.merchant, customer=self.customer3,
            subtotal=Decimal('700.00'), total_amount=Decimal('700.00'), due_date='2024-01-03',
            invoice_number='INV-003', status=InvoiceStatus.ISSUED
        )

    def approved_actions(self, actions):
        serializer = VoiceExecutionSerializer(data={'actions': actions})
        self.assertTrue(serializer.is_valid(), serializer.errors)
        token = issue_voice_action_approval(
            user=self.user,
            merchant=self.merchant,
            actions=serializer.validated_data['actions'],
        )
        return [
            {**action, 'approval_token': token}
            if action.get('intent') in ('CREATE_INVOICE', 'RECORD_PAYMENT')
            else action
            for action in actions
        ]

    # 1. Voice payment automatically resolving a single outstanding invoice
    @patch('voice.services.IntentExtractionService.extract_intent')
    def test_voice_payment_auto_resolves_invoice(self, mock_extract):
        # Amit Singh has only one outstanding invoice (INV-003)
        mock_extract.return_value = VoiceIntentExtraction(actions=[
            VoiceIntentBase(intent="RECORD_PAYMENT", customer_name="Amit Singh", amount=300.0)
        ])
        res = self.client.post('/api/v1/voice/interpret/', {'transcript': 'Amit paid 300'})
        self.assertEqual(res.status_code, 200)
        self.assertFalse(res.data['requires_clarification'])
        self.assertEqual(res.data['actions'][0]['invoice_id'], str(self.invoice3.id))

    # 2. Multiple outstanding invoices requiring clarification
    @patch('voice.services.IntentExtractionService.extract_intent')
    def test_multiple_invoices_requires_clarification(self, mock_extract):
        # Rahul Sharma has two outstanding invoices
        mock_extract.return_value = VoiceIntentExtraction(actions=[
            VoiceIntentBase(intent="RECORD_PAYMENT", customer_name="Rahul Sharma", amount=300.0)
        ])
        res = self.client.post('/api/v1/voice/interpret/', {'transcript': 'Rahul Sharma paid 300'})
        self.assertTrue(res.data['requires_clarification'])
        self.assertIn("Multiple outstanding invoices exist", res.data['message'])

    # 3. Explicit invoice number resolution
    @patch('voice.services.IntentExtractionService.extract_intent')
    def test_explicit_invoice_number_resolution(self, mock_extract):
        mock_extract.return_value = VoiceIntentExtraction(actions=[
            VoiceIntentBase(intent="RECORD_PAYMENT", invoice_number="INV-001", amount=300.0)
        ])
        res = self.client.post('/api/v1/voice/interpret/', {'transcript': 'Payment for INV-001'})
        self.assertEqual(res.status_code, 200)
        self.assertFalse(res.data['requires_clarification'])
        self.assertEqual(res.data['actions'][0]['customer_id'], str(self.customer1.id))

    # 4. Cross-customer invoice rejection
    @patch('voice.services.IntentExtractionService.extract_intent')
    def test_cross_customer_invoice_rejection(self, mock_extract):
        # Trying to pay Amit's invoice but using Rahul's name
        mock_extract.return_value = VoiceIntentExtraction(actions=[
            VoiceIntentBase(intent="RECORD_PAYMENT", customer_name="Rahul Sharma", invoice_number="INV-003", amount=300.0)
        ])
        res = self.client.post('/api/v1/voice/interpret/', {'transcript': 'Rahul Sharma paid for INV-003'})
        self.assertTrue(res.data['requires_clarification'])
        self.assertIn("does not belong to the selected customer", res.data['message'])

    # 5. Cross-merchant invoice rejection
    @patch('voice.services.IntentExtractionService.extract_intent')
    def test_cross_merchant_invoice_rejection(self, mock_extract):
        other_user = User.objects.create_user(email='other@example.com', password='password123')
        other_merchant = Merchant.objects.create(owner=other_user, business_name="Other")
        other_cust = Customer.objects.create(merchant=other_merchant, name="Other Cust")
        Invoice.objects.create(merchant=other_merchant, customer=other_cust, total_amount=100, due_date="2024-01-01", invoice_number="INV-999")
        
        mock_extract.return_value = VoiceIntentExtraction(actions=[
            VoiceIntentBase(intent="RECORD_PAYMENT", invoice_number="INV-999", amount=300.0)
        ])
        res = self.client.post('/api/v1/voice/interpret/', {'transcript': 'Pay INV-999'})
        self.assertTrue(res.data['requires_clarification'])
        self.assertIn("No invoice found matching", res.data['message'])

    # 6. Payment amount exceeding invoice balance
    def test_overpayment_execution(self):
        # Record payment of 1000 against a 700 invoice
        actions = self.approved_actions([
            {"intent": "RECORD_PAYMENT", "customer_id": str(self.customer3.id), "invoice_id": str(self.invoice3.id), "amount": 1000.0}
        ])
        res = self.client.post('/api/v1/voice/execute/', {'actions': actions}, format='json')
        self.assertEqual(res.status_code, 200)
        
        tx = PaymentTransaction.objects.get(id=res.data['results'][0]['transaction_id'])
        self.assertEqual(tx.amount, Decimal('1000.00'))
        self.assertEqual(tx.invoice, self.invoice3)
        # Outstanding logic is handled by reconciliation which will create an overpayment record if applicable.

    # 7. CREATE_INVOICE + RECORD_PAYMENT atomic execution (with virtual invoice resolution)
    def test_create_and_record_payment_atomic(self):
        actions = self.approved_actions([
            {"intent": "CREATE_INVOICE", "customer_id": str(self.customer3.id), "amount": 700.0},
            {"intent": "RECORD_PAYMENT", "customer_id": str(self.customer3.id), "amount": 300.0}
        ])
        res = self.client.post('/api/v1/voice/execute/', {'actions': actions}, format='json')
        self.assertEqual(res.status_code, 200)
        
        inv_id = res.data['results'][0]['invoice_id']
        tx_id = res.data['results'][1]['transaction_id']
        
        tx = PaymentTransaction.objects.get(id=tx_id)
        self.assertEqual(str(tx.invoice.id), inv_id)

    # 8. Rollback when second action fails
    def test_rollback_on_failure(self):
        # Simulate failure by providing an invalid invoice ID
        actions = self.approved_actions([
            {"intent": "CREATE_INVOICE", "customer_id": str(self.customer3.id), "amount": 700.0},
            {"intent": "RECORD_PAYMENT", "customer_id": str(self.customer3.id), "invoice_id": "00000000-0000-0000-0000-000000000000", "amount": 300.0}
        ])
        
        initial_invoices = Invoice.objects.count()
        initial_payments = PaymentTransaction.objects.count()
        
        res = self.client.post('/api/v1/voice/execute/', {'actions': actions}, format='json')
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.data['error'], "The requested action is no longer valid.")
        
        # Verify rollback
        self.assertEqual(Invoice.objects.count(), initial_invoices)
        self.assertEqual(PaymentTransaction.objects.count(), initial_payments)

    def test_execute_rejects_malformed_action_before_writing(self):
        initial_invoices = Invoice.objects.count()
        response = self.client.post(
            '/api/v1/voice/execute/',
            {'actions': [{'intent': 'CREATE_INVOICE', 'amount': -1, 'customer_id': str(self.customer3.id)}]},
            format='json',
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Invoice.objects.count(), initial_invoices)

    def test_execution_serializer_rejects_nonfinite_confidence(self):
        serializer = VoiceExecutionSerializer(data={"actions": [{
            "intent": "CREATE_INVOICE",
            "customer_id": str(self.customer3.id),
            "amount": "100.00",
            "confidence": "NaN",
        }]})

        self.assertFalse(serializer.is_valid())
        self.assertIn("confidence", serializer.errors["actions"][0])

    def test_execute_rejects_customer_mismatch_for_invoice(self):
        response = self.client.post(
            '/api/v1/voice/execute/',
            {'actions': self.approved_actions([{
                'intent': 'RECORD_PAYMENT',
                'customer_id': str(self.customer1.id),
                'invoice_id': str(self.invoice3.id),
                'amount': '10.00',
            }])},
            format='json',
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(PaymentTransaction.objects.count(), 0)

    # 9. Verify Payment.invoice is populated
    def test_payment_invoice_populated(self):
        actions = self.approved_actions([
            {"intent": "RECORD_PAYMENT", "customer_id": str(self.customer3.id), "invoice_id": str(self.invoice3.id), "amount": 300.0}
        ])
        res = self.client.post('/api/v1/voice/execute/', {'actions': actions}, format='json')
        self.assertEqual(res.status_code, 200)
        
        tx = PaymentTransaction.objects.get(id=res.data['results'][0]['transaction_id'])
        self.assertIsNotNone(tx.invoice)
        self.assertEqual(tx.invoice.id, self.invoice3.id)

    def test_voice_interpret_approval_executes_without_frontend_contract_change(self):
        with patch('voice.services.IntentExtractionService.extract_intent') as mock_extract:
            mock_extract.return_value = VoiceIntentExtraction(actions=[
                VoiceIntentBase(intent="RECORD_PAYMENT", customer_name="Amit Singh", amount=100.0)
            ])
            interpreted = self.client.post(
                '/api/v1/voice/interpret/',
                {'transcript': 'Amit paid 100'},
                format='json',
            )

        self.assertEqual(interpreted.status_code, 200)
        actions = interpreted.data['actions']
        self.assertTrue(actions[0].get('approval_token'))

        executed = self.client.post(
            '/api/v1/voice/execute/', {'actions': actions}, format='json'
        )
        self.assertEqual(executed.status_code, 200, executed.data)
        self.assertEqual(PaymentTransaction.objects.count(), 1)

    def test_voice_approval_cannot_be_replayed(self):
        actions = self.approved_actions([{
            'intent': 'RECORD_PAYMENT',
            'customer_id': str(self.customer3.id),
            'invoice_id': str(self.invoice3.id),
            'amount': '100.00',
        }])

        first = self.client.post('/api/v1/voice/execute/', {'actions': actions}, format='json')
        second = self.client.post('/api/v1/voice/execute/', {'actions': actions}, format='json')

        self.assertEqual(first.status_code, 200, first.data)
        self.assertEqual(second.status_code, 409)
        self.assertEqual(PaymentTransaction.objects.count(), 1)

    def test_voice_approval_rejects_changed_action_payload(self):
        actions = self.approved_actions([{
            'intent': 'RECORD_PAYMENT',
            'customer_id': str(self.customer3.id),
            'invoice_id': str(self.invoice3.id),
            'amount': '100.00',
        }])
        actions[0]['amount'] = '101.00'

        response = self.client.post('/api/v1/voice/execute/', {'actions': actions}, format='json')

        self.assertEqual(response.status_code, 400)
        self.assertEqual(PaymentTransaction.objects.count(), 0)

    def test_voice_approval_expires(self):
        actions = self.approved_actions([{
            'intent': 'RECORD_PAYMENT',
            'customer_id': str(self.customer3.id),
            'invoice_id': str(self.invoice3.id),
            'amount': '100.00',
        }])
        serializer = VoiceExecutionSerializer(data={'actions': actions})
        self.assertTrue(serializer.is_valid(), serializer.errors)
        token = actions[0]['approval_token']

        with patch('django.core.signing.time.time', return_value=1_000_000):
            token = issue_voice_action_approval(
                user=self.user,
                merchant=self.merchant,
                actions=serializer.validated_data['actions'],
            )
        with patch('django.core.signing.time.time', return_value=1_000_000 + 301):
            with self.assertRaises(VoiceApprovalError):
                verify_voice_action_approval(
                    token=token,
                    user=self.user,
                    merchant=self.merchant,
                    actions=serializer.validated_data['actions'],
                )

    # 10. Auto-resolution via Interpret for CREATE + RECORD
    @patch('voice.services.IntentExtractionService.extract_intent')
    def test_interpret_virtual_invoice_matching(self, mock_extract):
        # Rahul Verma has NO invoices currently.
        # We CREATE one, and then RECORD_PAYMENT. It should not fail validation with "No outstanding invoices"
        mock_extract.return_value = VoiceIntentExtraction(actions=[
            VoiceIntentBase(intent="CREATE_INVOICE", customer_name="Rahul Verma", amount=700.0),
            VoiceIntentBase(intent="RECORD_PAYMENT", customer_name="Rahul Verma", amount=300.0)
        ])
        res = self.client.post('/api/v1/voice/interpret/', {'transcript': 'Rahul Verma 700 invoice and 300 payment'})
        self.assertEqual(res.status_code, 200)
        self.assertFalse(res.data['requires_clarification'])
        self.assertEqual(len(res.data['actions']), 2)

    # 11. Low confidence intent rejection
    @patch('voice.services.IntentExtractionService.extract_intent')
    def test_low_confidence_intent_rejection(self, mock_extract):
        mock_extract.return_value = VoiceIntentExtraction(actions=[
            VoiceIntentBase(intent="RECORD_PAYMENT", customer_name="Amit Singh", amount=300.0, confidence=0.7)
        ])
        res = self.client.post('/api/v1/voice/interpret/', {'transcript': 'maybe Amit paid something like 300'})
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.data['requires_clarification'])
        self.assertIn("not completely sure about the details", res.data['message'])
