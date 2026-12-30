from django.test import TestCase
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient
from rest_framework import status
from decimal import Decimal
from customers.models import Merchant, Customer
from .models import Invoice, InvoiceItem, InvoiceStatus
from .services import calculate_invoice_totals, create_invoice, update_invoice, issue_invoice, cancel_invoice, delete_invoice, mark_overdue, mark_paid
from django.db import IntegrityError
from unittest.mock import patch
from payments.models import PaymentTransaction, PaymentTransactionStatus, PaymentSource
import uuid

User = get_user_model()

class InvoiceTests(TestCase):
    def setUp(self):
        self.user1 = User.objects.create_user(email='merchantA@example.com', password='foo')
        self.user2 = User.objects.create_user(email='merchantB@example.com', password='foo')
        
        self.merchantA = Merchant.objects.create(owner=self.user1, business_name='Biz A')
        self.merchantB = Merchant.objects.create(owner=self.user2, business_name='Biz B')
        
        self.customerA1 = Customer.objects.create(merchant=self.merchantA, name='Cust A1')
        self.customerB1 = Customer.objects.create(merchant=self.merchantB, name='Cust B1')

        self.clientA = APIClient()
        self.clientA.force_authenticate(user=self.user1)
        self.clientB = APIClient()
        self.clientB.force_authenticate(user=self.user2)

        self.invoices_url = reverse('invoice_list_create')

    # MODEL TESTS
    def test_invoice_creation_and_uuid_pk(self):
        invoice = Invoice.objects.create(merchant=self.merchantA, customer=self.customerA1, invoice_number='INV-1')
        self.assertIsInstance(invoice.id, uuid.UUID)

    def test_invoice_number_uniqueness_per_merchant(self):
        Invoice.objects.create(merchant=self.merchantA, customer=self.customerA1, invoice_number='INV-1')
        with self.assertRaises(IntegrityError):
            Invoice.objects.create(merchant=self.merchantA, customer=self.customerA1, invoice_number='INV-1')

    def test_different_merchants_same_invoice_number(self):
        Invoice.objects.create(merchant=self.merchantA, customer=self.customerA1, invoice_number='INV-1')
        invoiceB = Invoice.objects.create(merchant=self.merchantB, customer=self.customerB1, invoice_number='INV-1')
        self.assertEqual(invoiceB.invoice_number, 'INV-1')

    def test_invoice_item_creation_validation_and_precision(self):
        invoice = Invoice.objects.create(merchant=self.merchantA, customer=self.customerA1, invoice_number='INV-1')
        item = InvoiceItem.objects.create(invoice=invoice, name='Item 1', quantity=Decimal('2.50'), unit_price=Decimal('10.00'))
        self.assertEqual(item.total_price, Decimal('25.00'))
        
    # TOTALS TESTS
    def test_totals_calculation_and_manipulation_ignore(self):
        invoice = create_invoice(
            self.merchantA, self.customerA1, 
            {'tax_amount': '10.00', 'discount_amount': '5.00'},
            [{'name': 'A', 'quantity': 2, 'unit_price': 50}]
        )
        self.assertEqual(invoice.subtotal, Decimal('100.00'))
        self.assertEqual(invoice.total_amount, Decimal('105.00'))
        
        # Test manipulating client totals ignored/prevented by views
        res = self.clientA.post(self.invoices_url, {
            'customer': self.customerA1.id,
            'tax_amount': '10.00',
            'discount_amount': '5.00',
            'subtotal': '999.00', # malicious
            'total_amount': '999.00', # malicious
            'items': [{'name': 'A', 'quantity': '2', 'unit_price': '50'}]
        }, format='json')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data['subtotal'], '100.00')
        self.assertEqual(res.data['total_amount'], '105.00')

    def test_negative_amounts_rejected(self):
        with self.assertRaises(ValueError):
            create_invoice(self.merchantA, self.customerA1, {'tax_amount': '-10.00'}, [{'name': 'A', 'quantity': 1, 'unit_price': 10}])

        with self.assertRaises(ValueError):
            create_invoice(self.merchantA, self.customerA1, {}, [{'name': 'A', 'quantity': 1, 'unit_price': -10}])

        with self.assertRaises(ValueError):
            create_invoice(self.merchantA, self.customerA1, {}, [{'name': 'A', 'quantity': -1, 'unit_price': 10}])

        with self.assertRaises(ValueError):
            create_invoice(self.merchantA, self.customerA1, {'discount_amount': '100.00'}, [{'name': 'A', 'quantity': 1, 'unit_price': 10}]) # Total < 0
        self.assertEqual(Invoice.objects.count(), 0)
        self.assertEqual(InvoiceItem.objects.count(), 0)

    def test_zero_total_invoice_is_allowed(self):
        invoice = create_invoice(
            self.merchantA, self.customerA1, {},
            [{'name': 'Free item', 'quantity': 1, 'unit_price': 0}]
        )
        self.assertEqual(invoice.total_amount, Decimal('0.00'))

    def test_negative_total_api_returns_validation_error(self):
        response = self.clientA.post(self.invoices_url, {
            'customer': self.customerA1.id,
            'discount_amount': '100.00',
            'items': [{'name': 'A', 'quantity': '1', 'unit_price': '10.00'}],
        }, format='json')

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data, {'detail': 'Total amount cannot be negative'})
        self.assertEqual(Invoice.objects.count(), 0)
        self.assertEqual(InvoiceItem.objects.count(), 0)

    # OWNERSHIP
    def test_cross_merchant_ownership_protection(self):
        # A cannot create invoice for B customer
        with self.assertRaises(ValueError):
            create_invoice(self.merchantA, self.customerB1, {}, [{'name': 'A', 'quantity': 1, 'unit_price': 10}])
        
        # B cannot create invoice for A customer via API
        res = self.clientB.post(self.invoices_url, {
            'customer': self.customerA1.id,
            'items': [{'name': 'A', 'quantity': '1', 'unit_price': '10'}]
        }, format='json')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        
        invoiceA = create_invoice(self.merchantA, self.customerA1, {}, [{'name': 'A', 'quantity': 1, 'unit_price': 10}])
        
        # B cannot retrieve A invoice
        detail_url = reverse('invoice_detail', kwargs={'pk': invoiceA.id})
        res = self.clientB.get(detail_url)
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)
        
        # B cannot update A invoice
        res = self.clientB.patch(detail_url, {'notes': 'hacked'})
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)

        # B cannot delete A invoice
        res = self.clientB.delete(detail_url)
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)

    # LIFECYCLE
    def test_lifecycle_transitions_and_protection(self):
        invoice = create_invoice(
            self.merchantA, self.customerA1, {}, 
            [{'name': 'A', 'quantity': 1, 'unit_price': 10}],
            status=InvoiceStatus.DRAFT
        )
        
        # Draft -> Issued
        invoice = issue_invoice(invoice)
        self.assertEqual(invoice.status, InvoiceStatus.ISSUED)
        
        # Cannot delete issued
        with self.assertRaises(ValueError):
            delete_invoice(invoice)
            
        # Cannot update issued
        with self.assertRaises(ValueError):
            update_invoice(invoice, {'notes': 'new'})
            
        # Issued -> Cancelled
        invoice = cancel_invoice(invoice)
        self.assertEqual(invoice.status, InvoiceStatus.CANCELLED)

    def test_lifecycle_services_use_current_locked_invoice_state(self):
        invoice = create_invoice(
            self.merchantA, self.customerA1, {},
            [{'name': 'A', 'quantity': 1, 'unit_price': 10}],
            status=InvoiceStatus.DRAFT,
        )
        stale_invoice = Invoice.objects.get(pk=invoice.pk)
        Invoice.objects.filter(pk=invoice.pk).update(status=InvoiceStatus.ISSUED)
        with self.assertRaisesMessage(ValueError, 'Only DRAFT invoices can be issued'):
            issue_invoice(stale_invoice)
        self.assertEqual(Invoice.objects.get(pk=invoice.pk).status, InvoiceStatus.ISSUED)

        stale_invoice = Invoice.objects.get(pk=invoice.pk)
        Invoice.objects.filter(pk=invoice.pk).update(status=InvoiceStatus.PAID)
        with self.assertRaisesMessage(ValueError, 'Invoice cannot be cancelled from current status'):
            cancel_invoice(stale_invoice)
        self.assertEqual(Invoice.objects.get(pk=invoice.pk).status, InvoiceStatus.PAID)

    def test_invoice_reconciliation_is_dispatched_after_commit(self):
        with patch('invoices.services.run_reconciliation_task.delay') as delay:
            with self.captureOnCommitCallbacks(execute=True) as callbacks:
                invoice = create_invoice(
                    self.merchantA, self.customerA1, {},
                    [{'name': 'A', 'quantity': 1, 'unit_price': 10}],
                )
                delay.assert_not_called()
            self.assertEqual(len(callbacks), 1)
            delay.assert_called_once_with(self.merchantA.pk)
        self.assertTrue(Invoice.objects.filter(pk=invoice.pk).exists())

    def create_applied_payment(self, invoice):
        return PaymentTransaction.objects.create(
            merchant=self.merchantA,
            customer=self.customerA1,
            invoice=invoice,
            amount=Decimal("10.00"),
            applied_amount=Decimal("10.00"),
            currency=self.merchantA.currency,
            transaction_reference=f"TXN-{uuid.uuid4().hex}",
            provider_transaction_id=f"PROVIDER-{uuid.uuid4().hex}",
            provider="test-provider",
            source=PaymentSource.OTHER,
            status=PaymentTransactionStatus.SUCCESS,
        )

    def test_draft_invoice_with_applied_payment_cannot_be_deleted(self):
        invoice = create_invoice(
            self.merchantA, self.customerA1, {},
            [{"name": "A", "quantity": 1, "unit_price": 10}],
            status=InvoiceStatus.DRAFT,
        )
        payment = self.create_applied_payment(invoice)

        with self.assertRaisesMessage(
            ValueError, "Cannot delete an invoice with applied payment history."
        ):
            delete_invoice(invoice)

        invoice.refresh_from_db()
        payment.refresh_from_db()
        self.assertEqual(invoice.status, InvoiceStatus.DRAFT)
        self.assertEqual(payment.invoice_id, invoice.pk)
        self.assertEqual(payment.applied_amount, Decimal("10.00"))

    def test_api_rejects_deleting_draft_invoice_with_applied_payment(self):
        invoice = create_invoice(
            self.merchantA, self.customerA1, {},
            [{"name": "A", "quantity": 1, "unit_price": 10}],
            status=InvoiceStatus.DRAFT,
        )
        payment = self.create_applied_payment(invoice)
        detail_url = reverse("invoice_detail", kwargs={"pk": invoice.pk})

        response = self.clientA.delete(detail_url)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            response.data,
            {"detail": "Cannot delete an invoice with applied payment history."},
        )
        self.assertTrue(Invoice.objects.filter(pk=invoice.pk).exists())
        payment.refresh_from_db()
        self.assertEqual(payment.invoice_id, invoice.pk)

    def test_state_machine_strict_transitions(self):
        invoice = create_invoice(self.merchantA, self.customerA1, {}, [{'name': 'A', 'quantity': 1, 'unit_price': 10}], status=InvoiceStatus.DRAFT)
        
        # Draft -> Paid (should fail)
        with self.assertRaises(ValueError):
            mark_paid(invoice)
            
        # Draft -> Overdue (should fail)
        with self.assertRaises(ValueError):
            mark_overdue(invoice)
            
        invoice = issue_invoice(invoice)
        
        # Issued -> Overdue
        invoice = mark_overdue(invoice)
        self.assertEqual(invoice.status, InvoiceStatus.OVERDUE)
        
        # Overdue -> Paid
        invoice = mark_paid(invoice)
        self.assertEqual(invoice.status, InvoiceStatus.PAID)
        
        # Paid -> Cancelled (should fail)
        with self.assertRaises(ValueError):
            cancel_invoice(invoice)

    def test_audit_logs_created_on_transitions(self):
        from common.models import FinancialAuditLog
        invoice = create_invoice(self.merchantA, self.customerA1, {}, [{'name': 'A', 'quantity': 1, 'unit_price': 10}], status=InvoiceStatus.DRAFT)
        
        initial_count = FinancialAuditLog.objects.filter(entity_type='INVOICE', entity_id=invoice.id).count()
        
        invoice = issue_invoice(invoice)
        self.assertEqual(FinancialAuditLog.objects.filter(entity_type='INVOICE', entity_id=invoice.id, event_type='INVOICE_ISSUED').count(), 1)
        
        invoice = mark_overdue(invoice)
        self.assertEqual(FinancialAuditLog.objects.filter(entity_type='INVOICE', entity_id=invoice.id, event_type='INVOICE_OVERDUE').count(), 1)
        
        invoice = mark_paid(invoice)
        self.assertEqual(FinancialAuditLog.objects.filter(entity_type='INVOICE', entity_id=invoice.id, event_type='INVOICE_PAID').count(), 1)

    # API
    def test_unauthenticated_api(self):
        res = APIClient().get(self.invoices_url)
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)
        
    def test_merchant_invoice_creation_defaults_to_issued(self):
        res = self.clientA.post(self.invoices_url, {
            'customer': self.customerA1.id,
            'items': [{'name': 'A', 'quantity': '1', 'unit_price': '10'}]
        }, format='json')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data['status'], InvoiceStatus.ISSUED)
        self.assertEqual(res.data['total_amount'], '10.00')
        
    def test_merchant_cannot_manipulate_status_on_creation(self):
        # Even if passing status, it should be ignored and created as ISSUED
        res = self.clientA.post(self.invoices_url, {
            'customer': self.customerA1.id,
            'status': InvoiceStatus.PAID,
            'items': [{'name': 'A', 'quantity': '1', 'unit_price': '10'}]
        }, format='json')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data['status'], InvoiceStatus.ISSUED)
        
        # Test updating status directly fails (ignored by serializer)
        invoice_id = res.data['id']
        detail_url = reverse('invoice_detail', kwargs={'pk': invoice_id})
        res2 = self.clientA.patch(detail_url, {'status': InvoiceStatus.PAID})
        # Note: patch currently returns 400 because update_invoice fails if status != DRAFT.
        # But we just want to ensure it isn't set to PAID.
        invoice = Invoice.objects.get(id=invoice_id)
        self.assertNotEqual(invoice.status, InvoiceStatus.PAID)

    def test_api_listing_search_filter_pagination(self):
        create_invoice(
            self.merchantA, self.customerA1, {'invoice_number': 'INV-1'}, 
            [{'name': 'A', 'quantity': 1, 'unit_price': 10}],
            status=InvoiceStatus.DRAFT
        )
        create_invoice(
            self.merchantA, self.customerA1, {'invoice_number': 'INV-2'}, 
            [{'name': 'A', 'quantity': 1, 'unit_price': 10}],
            status=InvoiceStatus.DRAFT
        )
        
        res = self.clientA.get(self.invoices_url)
        self.assertEqual(len(res.data['results']), 2)
        
        # Search
        res = self.clientA.get(self.invoices_url + '?search=INV-1')
        self.assertEqual(len(res.data['results']), 1)
        
        # Filter
        res = self.clientA.get(self.invoices_url + '?status=DRAFT')
        self.assertEqual(len(res.data['results']), 2)

    def test_customer_invoice_history(self):
        create_invoice(self.merchantA, self.customerA1, {}, [{'name': 'A', 'quantity': 1, 'unit_price': 10}])
        
        url = reverse('customer_invoices', kwargs={'customer_id': self.customerA1.id})
        res = self.clientA.get(url)
        self.assertEqual(len(res.data['results']), 1)

    # ATOMICITY
    def test_atomicity_invalid_item_fails_entire_invoice(self):
        with self.assertRaises(ValueError):
            create_invoice(self.merchantA, self.customerA1, {}, [
                {'name': 'A', 'quantity': 1, 'unit_price': 10},
                {'name': 'B', 'quantity': -1, 'unit_price': 10} # Invalid
            ])
        self.assertEqual(Invoice.objects.count(), 0)
        self.assertEqual(InvoiceItem.objects.count(), 0)
