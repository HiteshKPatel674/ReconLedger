import uuid
from decimal import Decimal
from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient
from authentication.models import User
from customers.models import Merchant, Customer
from invoices.models import Invoice, InvoiceStatus
from payments.models import PaymentTransaction, PaymentTransactionStatus
from reconciliation.models import ReconciliationRecord, ReconciliationStatus, MatchType
from reconciliation.services import run_reconciliation_for_merchant, confirm_match, reject_match
from .models import Notification, NotificationType

class NotificationLifecycleTests(TestCase):
    def setUp(self):
        self.userA = User.objects.create_user(email='merchA_notif@test.com', password='foo')
        self.merchantA = Merchant.objects.create(owner=self.userA, business_name='Biz A Notif')
        self.customerA = Customer.objects.create(merchant=self.merchantA, name='Cust A', phone_number='1234567890')
        
        self.clientA = APIClient()
        self.clientA.force_authenticate(user=self.userA)
        
        self.invoice = Invoice.objects.create(
            merchant=self.merchantA, customer=self.customerA, 
            invoice_number='INV-100', total_amount=Decimal('100.00'),
            status=InvoiceStatus.ISSUED
        )
        
        self.userB = User.objects.create_user(email='merchB_notif@test.com', password='foo')
        self.merchantB = Merchant.objects.create(owner=self.userB, business_name='Biz B Notif')
        self.clientB = APIClient()
        self.clientB.force_authenticate(user=self.userB)

    def create_tx(self, amount, merchant=None, invoice=None, customer=None, status=PaymentTransactionStatus.SUCCESS):
        return PaymentTransaction.objects.create(
            merchant=merchant or self.merchantA,
            invoice=invoice,
            customer=customer,
            amount=Decimal(str(amount)),
            status=status,
            transaction_reference=uuid.uuid4().hex[:10]
        )

    def test_notification_flow_and_isolation(self):
        # 1. SUCCESS payment creates PAYMENT_RECEIVED and PARTIAL_PAYMENT
        tx1 = self.create_tx(60.00, invoice=self.invoice)
        run_reconciliation_for_merchant(self.merchantA)
        
        # Verify Payment Received
        self.assertTrue(Notification.objects.filter(
            merchant=self.merchantA, 
            notification_type=NotificationType.PAYMENT_RECEIVED,
            related_invoice=self.invoice
        ).exists())
        
        # Verify Partial Payment
        self.assertTrue(Notification.objects.filter(
            merchant=self.merchantA, 
            notification_type=NotificationType.PARTIAL_PAYMENT,
            related_invoice=self.invoice
        ).exists())
        
        # Verify Customer Pending
        self.assertTrue(Notification.objects.filter(
            merchant=self.merchantA, 
            notification_type=NotificationType.CUSTOMER_PAYMENT_PENDING,
            related_customer=self.customerA
        ).exists())
        
        # 2. Complete payment
        tx2 = self.create_tx(40.00, invoice=self.invoice)
        run_reconciliation_for_merchant(self.merchantA)
        
        # Verify Invoice Paid
        self.assertTrue(Notification.objects.filter(
            merchant=self.merchantA, 
            notification_type=NotificationType.INVOICE_PAID,
            related_invoice=self.invoice
        ).exists())
        
        # 3. Create unmatched payment to trigger review
        tx3 = self.create_tx(100.00, customer=self.customerA)
        run_reconciliation_for_merchant(self.merchantA)
        
        rec = ReconciliationRecord.objects.get(payment=tx3)
        self.assertIn(rec.status, [ReconciliationStatus.PENDING_REVIEW, ReconciliationStatus.UNMATCHED])
        
        # Verify RECONCILIATION_REVIEW
        self.assertTrue(Notification.objects.filter(
            merchant=self.merchantA, 
            notification_type=NotificationType.RECONCILIATION_REVIEW,
            related_reconciliation=rec
        ).exists())
        
        # 4. Reject match
        reject_match(rec.id, self.merchantA, self.userA)
        
        # Verify RECONCILIATION_REJECTED
        self.assertTrue(Notification.objects.filter(
            merchant=self.merchantA, 
            notification_type=NotificationType.RECONCILIATION_REJECTED,
            related_reconciliation=rec
        ).exists())
        
        # 5. Isolation Check: Merchant B should see nothing
        res_b = self.clientB.get(reverse('notification-list'))
        self.assertEqual(len(res_b.data['results']), 0)
        
        # 6. API read state manipulation
        res_a = self.clientA.get(reverse('notification-list'))
        notifications = res_a.data['results']
        self.assertGreater(len(notifications), 0)
        
        notif_id = notifications[0]['id']
        
        # Mark as read
        patch_res = self.clientA.patch(reverse('notification-detail', kwargs={'pk': notif_id}), {'is_read': True})
        self.assertEqual(patch_res.status_code, status.HTTP_200_OK)
        self.assertTrue(patch_res.data['is_read'])
        
        # 7. Mark all as read
        self.clientA.post(reverse('notification-mark-all-read'))
        unread_res = self.clientA.get(reverse('notification-list') + "?is_read=false")
        self.assertEqual(len(unread_res.data['results']), 0)
        
        # 8. Idempotency - rerun reconciliation shouldn't duplicate notifications
        notif_count = Notification.objects.filter(merchant=self.merchantA).count()
        run_reconciliation_for_merchant(self.merchantA)
        self.assertEqual(Notification.objects.filter(merchant=self.merchantA).count(), notif_count)
