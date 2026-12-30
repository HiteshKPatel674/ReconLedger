from django.test import TestCase
from django.contrib.auth import get_user_model
from django.urls import reverse
# pyrefly: ignore [missing-import]
from rest_framework.test import APIClient
# pyrefly: ignore [missing-import]
from rest_framework import status
from .models import Merchant, Customer
import uuid

User = get_user_model()

class MerchantCustomerTests(TestCase):
    def setUp(self):
        self.user1 = User.objects.create_user(email='merchantA@example.com', password='foo')
        self.user2 = User.objects.create_user(email='merchantB@example.com', password='foo')
        self.no_merchant_user = User.objects.create_user(email='nomerchant@example.com', password='foo')
        
        self.client1 = APIClient()
        self.client1.force_authenticate(user=self.user1)
        
        self.client2 = APIClient()
        self.client2.force_authenticate(user=self.user2)

        self.unauth_client = APIClient()

        # URLs
        self.merchant_url = reverse('merchant_profile')
        self.customers_url = reverse('customer_list_create')

    def test_merchant_creation_and_one_per_user(self):
        merchant = Merchant.objects.create(owner=self.user1, business_name='Biz A', phone_number='1234')
        self.assertEqual(merchant.owner, self.user1)
        self.assertEqual(merchant.business_name, 'Biz A')
        self.assertIsInstance(merchant.id, uuid.UUID)

        from django.db import IntegrityError
        with self.assertRaises(IntegrityError):
            Merchant.objects.create(owner=self.user1, business_name='Biz A Copy', phone_number='1234')

    def test_merchant_profile_retrieval_and_update(self):
        merchant = Merchant.objects.create(owner=self.user1, business_name='Biz A', phone_number='123')
        
        # Retrieval
        response = self.client1.get(self.merchant_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['business_name'], 'Biz A')

        # Update
        response = self.client1.patch(self.merchant_url, {'business_name': 'New Biz A'})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        merchant.refresh_from_db()
        self.assertEqual(merchant.business_name, 'New Biz A')

        # User cannot modify owner
        response = self.client1.patch(self.merchant_url, {'owner': self.user2.id})
        self.assertEqual(response.status_code, status.HTTP_200_OK) # Ignored
        merchant.refresh_from_db()
        self.assertEqual(merchant.owner, self.user1)

    def test_merchant_not_found(self):
        self.client_no_merchant = APIClient()
        self.client_no_merchant.force_authenticate(user=self.no_merchant_user)
        response = self.client_no_merchant.get(self.merchant_url)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_customer_creation_listing_retrieval_update_deletion(self):
        merchant = Merchant.objects.create(owner=self.user1, business_name='Biz A', phone_number='123')
        
        # Creation
        res = self.client1.post(self.customers_url, {'name': 'John Doe', 'phone_number': '5551234'})
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertIsInstance(uuid.UUID(res.data['id']), uuid.UUID)
        customer_id = res.data['id']

        # Listing
        res = self.client1.get(self.customers_url)
        self.assertEqual(len(res.data['results']), 1)

        # Retrieval
        detail_url = reverse('customer_detail', kwargs={'pk': customer_id})
        res = self.client1.get(detail_url)
        self.assertEqual(res.data['name'], 'John Doe')

        # Update
        res = self.client1.patch(detail_url, {'name': 'Jane Doe'})
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['name'], 'Jane Doe')

        # Deletion
        res = self.client1.delete(detail_url)
        self.assertEqual(res.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(Customer.objects.count(), 0)

    def test_search_by_name_and_phone(self):
        merchant = Merchant.objects.create(owner=self.user1, business_name='Biz A', phone_number='123')
        Customer.objects.create(merchant=merchant, name='Alice Smith', phone_number='111222')
        Customer.objects.create(merchant=merchant, name='Bob Jones', phone_number='333444')

        # Search by name
        res = self.client1.get(self.customers_url + '?search=Alice')
        self.assertEqual(len(res.data['results']), 1)
        self.assertEqual(res.data['results'][0]['name'], 'Alice Smith')

        # Search by phone
        res = self.client1.get(self.customers_url + '?search=333')
        self.assertEqual(len(res.data['results']), 1)
        self.assertEqual(res.data['results'][0]['name'], 'Bob Jones')

    def test_unauthenticated_access_rejected(self):
        res = self.unauth_client.get(self.merchant_url)
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)
        res = self.unauth_client.get(self.customers_url)
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_data_isolation(self):
        merchantA = Merchant.objects.create(owner=self.user1, business_name='Biz A', phone_number='123')
        merchantB = Merchant.objects.create(owner=self.user2, business_name='Biz B', phone_number='456')
        
        custA = Customer.objects.create(merchant=merchantA, name='Cust A')
        custB = Customer.objects.create(merchant=merchantB, name='Cust B')

        # Merchant A can access Merchant A customers
        resA = self.client1.get(self.customers_url)
        self.assertEqual(len(resA.data['results']), 1)
        self.assertEqual(resA.data['results'][0]['id'], str(custA.id))

        # Merchant A cannot access Merchant B customers
        detail_B_url = reverse('customer_detail', kwargs={'pk': custB.id})
        res_get_B = self.client1.get(detail_B_url)
        self.assertEqual(res_get_B.status_code, status.HTTP_404_NOT_FOUND)

        # Merchant A cannot modify Merchant B customer
        res_patch_B = self.client1.patch(detail_B_url, {'name': 'Hacked'})
        self.assertEqual(res_patch_B.status_code, status.HTTP_404_NOT_FOUND)

        # Merchant A cannot delete Merchant B customer
        res_del_B = self.client1.delete(detail_B_url)
        self.assertEqual(res_del_B.status_code, status.HTTP_404_NOT_FOUND)

    def test_validation(self):
        merchant = Merchant.objects.create(owner=self.user1, business_name='Biz A', phone_number='123')

        # Invalid email
        res = self.client1.post(self.customers_url, {'name': 'John', 'email': 'not-an-email'})
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('email', res.data)

    def test_patch_own_customer_succeeds(self):
        merchant = Merchant.objects.create(owner=self.user1, business_name='Biz A', phone_number='123')
        customer = Customer.objects.create(merchant=merchant, name='John Doe', email='old@test.com', phone_number='111', notes='old notes')
        
        detail_url = reverse('customer_detail', kwargs={'pk': customer.id})
        
        # PATCH update
        res = self.client1.patch(detail_url, {
            'name': 'John Smith',
            'email': 'new@test.com',
            'phone_number': '222',
            'notes': 'new notes'
        })
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['name'], 'John Smith')
        self.assertEqual(res.data['email'], 'new@test.com')
        self.assertEqual(res.data['phone_number'], '222')
        self.assertEqual(res.data['notes'], 'new notes')

    def test_patch_persists(self):
        merchant = Merchant.objects.create(owner=self.user1, business_name='Biz A', phone_number='123')
        customer = Customer.objects.create(merchant=merchant, name='John Doe')
        
        detail_url = reverse('customer_detail', kwargs={'pk': customer.id})
        self.client1.patch(detail_url, {'name': 'John Smith', 'notes': 'saved notes'})
        
        # Fresh GET matches updated data
        get_res = self.client1.get(detail_url)
        self.assertEqual(get_res.status_code, status.HTTP_200_OK)
        self.assertEqual(get_res.data['name'], 'John Smith')
        self.assertEqual(get_res.data['notes'], 'saved notes')

    def test_invalid_name_rejected(self):
        merchant = Merchant.objects.create(owner=self.user1, business_name='Biz A', phone_number='123')
        customer = Customer.objects.create(merchant=merchant, name='John Doe')
        
        detail_url = reverse('customer_detail', kwargs={'pk': customer.id})
        
        # Try empty name
        res = self.client1.patch(detail_url, {'name': '  '})
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('name', res.data)
        
        # Verify persistence (original value remains)
        customer.refresh_from_db()
        self.assertEqual(customer.name, 'John Doe')

    def test_financial_fields_cannot_be_modified(self):
        merchant = Merchant.objects.create(owner=self.user1, business_name='Biz A', phone_number='123')
        customer = Customer.objects.create(merchant=merchant, name='John Doe')
        
        detail_url = reverse('customer_detail', kwargs={'pk': customer.id})
        
        # Try to modify read-only financial fields via PATCH
        res = self.client1.patch(detail_url, {
            'name': 'John Smith',
            'total_invoiced': '999999.00',
            'total_received': '999999.00',
            'outstanding_amount': '-999999.00',
            'payment_status': 'NO PENDING'
        })
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['name'], 'John Smith') # Name should update successfully
        
        # Verify financial fields were ignored
        # By default Customer with no invoices has 0 for these fields
        self.assertEqual(res.data['total_invoiced'], 0)
        self.assertEqual(res.data['total_received'], 0)
        self.assertEqual(res.data['outstanding_amount'], 0)

        # Empty customer name
        res = self.client1.post(self.customers_url, {'name': '   '})
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('name', res.data)

        # Invalid request data
        res = self.client1.patch(self.merchant_url, {'merchant_upi_id': 'invalid'})
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('merchant_upi_id', res.data)

    def test_payment_status_pending_filter(self):
        merchant = Merchant.objects.create(owner=self.user1, business_name='Biz A', phone_number='123')
        
        # Cust1: No invoices
        Customer.objects.create(merchant=merchant, name='Cust1')
        
        # Cust2: Has pending payment (Invoiced 100, Received 0)
        cust2 = Customer.objects.create(merchant=merchant, name='Cust2')
        from invoices.models import Invoice, InvoiceStatus
        Invoice.objects.create(merchant=merchant, customer=cust2, invoice_number='INV1', total_amount='100.00', status=InvoiceStatus.ISSUED)
        
        # Cust3: Fully paid (Invoiced 100, Received 100)
        cust3 = Customer.objects.create(merchant=merchant, name='Cust3')
        inv = Invoice.objects.create(merchant=merchant, customer=cust3, invoice_number='INV2', total_amount='100.00', status=InvoiceStatus.PAID)
        from payments.models import PaymentTransaction, PaymentTransactionStatus
        PaymentTransaction.objects.create(merchant=merchant, customer=cust3, invoice=inv, amount='100.00', applied_amount='100.00', transaction_reference='TXN1', status=PaymentTransactionStatus.SUCCESS)

        # Normal list should return 3
        res_all = self.client1.get(self.customers_url)
        self.assertEqual(len(res_all.data['results']), 3)

        # Filter by pending should return 1 (Cust2)
        res_pending = self.client1.get(self.customers_url + '?payment_status=pending')
        self.assertEqual(len(res_pending.data['results']), 1)
        self.assertEqual(res_pending.data['results'][0]['name'], 'Cust2')

        # Cust4: Partially paid (Invoiced 100, Received 60)
        cust4 = Customer.objects.create(merchant=merchant, name='Cust4')
        inv4 = Invoice.objects.create(merchant=merchant, customer=cust4, invoice_number='INV4', total_amount='100.00', status=InvoiceStatus.ISSUED)
        PaymentTransaction.objects.create(merchant=merchant, customer=cust4, invoice=inv4, amount='60.00', applied_amount='60.00', transaction_reference='TXN4', status=PaymentTransactionStatus.SUCCESS)

        # Filter by pending should now return 2 (Cust2, Cust4)
        res_pending2 = self.client1.get(self.customers_url + '?payment_status=pending')
        self.assertEqual(len(res_pending2.data['results']), 2)
        names = [c['name'] for c in res_pending2.data['results']]
        self.assertIn('Cust2', names)
        self.assertIn('Cust4', names)

from invoices.models import Invoice, InvoiceStatus
from payments.models import PaymentTransaction, PaymentTransactionStatus
from decimal import Decimal


class CustomerFinancialSummaryTests(TestCase):
    def setUp(self):
        self.userA = User.objects.create_user(email='merchA@test.com', password='foo')
        self.merchantA = Merchant.objects.create(owner=self.userA, business_name='Biz A')
        self.customerA = Customer.objects.create(merchant=self.merchantA, name='Cust A')
        
        self.userB = User.objects.create_user(email='merchB@test.com', password='foo')
        self.merchantB = Merchant.objects.create(owner=self.userB, business_name='Biz B')
        self.customerB = Customer.objects.create(merchant=self.merchantB, name='Cust B')
        
        self.clientA = APIClient()
        self.clientA.force_authenticate(user=self.userA)

        self.detail_url = reverse('customer_detail', kwargs={'pk': self.customerA.id})

    def create_invoice(self, amount, status=InvoiceStatus.ISSUED, customer=None):
        customer = customer or self.customerA
        return Invoice.objects.create(
            merchant=customer.merchant,
            customer=customer,
            invoice_number=uuid.uuid4().hex[:10],
            total_amount=Decimal(str(amount)),
            status=status
        )

    def create_payment(self, amount, invoice=None, customer=None, status=PaymentTransactionStatus.SUCCESS):
        customer = customer or (invoice.customer if invoice else self.customerA)
        return PaymentTransaction.objects.create(
            merchant=customer.merchant,
            customer=customer,
            invoice=invoice,
            amount=Decimal(str(amount)),
            applied_amount=Decimal(str(amount)) if invoice else Decimal('0.00'),
            transaction_reference=uuid.uuid4().hex[:10],
            status=status
        )

    def test_partial_payment(self):
        # Invoice 100, Payment 60 -> Outstanding 40, PAYMENT PENDING
        inv = self.create_invoice(100.00)
        self.create_payment(60.00, invoice=inv)
        
        res = self.clientA.get(self.detail_url)
        self.assertEqual(Decimal(str(res.data['total_invoiced'])), Decimal('100.00'))
        self.assertEqual(Decimal(str(res.data['total_received'])), Decimal('60.00'))
        self.assertEqual(Decimal(str(res.data['outstanding_amount'])), Decimal('40.00'))
        self.assertEqual(res.data['payment_status'], 'PAYMENT PENDING')

    def test_fully_paid_customer(self):
        # Invoice 100, Payment 100 -> Outstanding 0, NO PENDING
        inv = self.create_invoice(100.00, status=InvoiceStatus.PAID)
        self.create_payment(100.00, invoice=inv)
        
        res = self.clientA.get(self.detail_url)
        self.assertEqual(Decimal(str(res.data['total_invoiced'])), Decimal('100.00'))
        self.assertEqual(Decimal(str(res.data['total_received'])), Decimal('100.00'))
        self.assertEqual(Decimal(str(res.data['outstanding_amount'])), Decimal('0.00'))
        self.assertEqual(res.data['payment_status'], 'NO PENDING')

    def test_multiple_invoices(self):
        # Invoice #1 = 100 PAID
        # Invoice #2 = 200 ISSUED
        inv1 = self.create_invoice(100.00, status=InvoiceStatus.PAID)
        self.create_payment(100.00, invoice=inv1)
        
        inv2 = self.create_invoice(200.00)
        
        res = self.clientA.get(self.detail_url)
        self.assertEqual(Decimal(str(res.data['total_invoiced'])), Decimal('300.00'))
        self.assertEqual(Decimal(str(res.data['total_received'])), Decimal('100.00'))
        self.assertEqual(Decimal(str(res.data['outstanding_amount'])), Decimal('200.00'))
        self.assertEqual(res.data['payment_status'], 'PAYMENT PENDING')
        self.assertEqual(len(res.data['invoices']), 2)

    def test_multiple_payments(self):
        # Invoice 100
        # Payment #1 = 60
        # Payment #2 = 40
        inv = self.create_invoice(100.00)
        self.create_payment(60.00, invoice=inv)
        self.create_payment(40.00, invoice=inv)
        
        res = self.clientA.get(self.detail_url)
        self.assertEqual(Decimal(str(res.data['total_received'])), Decimal('100.00'))
        self.assertEqual(Decimal(str(res.data['outstanding_amount'])), Decimal('0.00'))
        self.assertEqual(res.data['payment_status'], 'NO PENDING')

    def test_merchant_isolation(self):
        # Create data for merchant B
        invB = self.create_invoice(500.00, customer=self.customerB)
        self.create_payment(500.00, invoice=invB, customer=self.customerB)
        
        # Verify Merchant A cannot see Merchant B customer
        detail_url_b = reverse('customer_detail', kwargs={'pk': self.customerB.id})
        res = self.clientA.get(detail_url_b)
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)
        
        # Verify Merchant A's summary is completely unaffected
        res_a = self.clientA.get(self.detail_url)
        self.assertEqual(Decimal(str(res_a.data['total_invoiced'])), Decimal('0.00'))
        self.assertEqual(Decimal(str(res_a.data['total_received'])), Decimal('0.00'))

    def test_exclude_draft_cancelled(self):
        # Ensure Draft and Cancelled invoices don't count towards total_invoiced
        self.create_invoice(100.00, status=InvoiceStatus.DRAFT)
        self.create_invoice(200.00, status=InvoiceStatus.CANCELLED)
        
        res = self.clientA.get(self.detail_url)
        self.assertEqual(Decimal(str(res.data['total_invoiced'])), Decimal('0.00'))
        self.assertEqual(Decimal(str(res.data['outstanding_amount'])), Decimal('0.00'))
        self.assertEqual(res.data['payment_status'], 'NO PENDING')
