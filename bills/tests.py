import io
from decimal import Decimal
from django.test import TestCase
from django.urls import reverse
from django.core.files.uploadedfile import SimpleUploadedFile
from django.contrib.auth import get_user_model
from PIL import Image
from unittest.mock import patch

from customers.models import Merchant
from invoices.models import Invoice, InvoiceItem
from bills.models import HandwrittenBill, BillStatus
from bills.validators import validate_image_format, validate_image_size, validate_image_integrity
from django.core.exceptions import ValidationError
from rest_framework.test import APIClient

from bills.services.local_extraction import LocalBillExtractor
from bills.services.validation import validate_extracted_data
from bills.services.invoice_creation import create_invoice_from_bill

User = get_user_model()

class BillTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email='test@example.com', password='password123')
        self.merchant = Merchant.objects.create(owner=self.user, business_name='Test Merchant')
        from customers.models import Customer
        self.customer = Customer.objects.create(merchant=self.merchant, name='Rahul', phone_number='9876543210')
        self.client = APIClient()
        self.client.force_authenticate(self.user)
        
    def _create_test_image(self):
        file_obj = io.BytesIO()
        image = Image.new("RGB", size=(100, 100), color=(255, 0, 0))
        image.save(file_obj, 'JPEG')
        file_obj.seek(0)
        return SimpleUploadedFile("test_bill.jpg", file_obj.read(), content_type="image/jpeg")
        
    def test_bill_creation(self):
        bill = HandwrittenBill.objects.create(
            merchant=self.merchant,
            image=self._create_test_image()
        )
        self.assertEqual(bill.status, BillStatus.UPLOADED)
        self.assertEqual(bill.merchant, self.merchant)

    def test_authenticated_merchant_can_upload_bill_through_api(self):
        response = self.client.post(reverse('bill-list'), {
            'image': self._create_test_image(),
            'customer': str(self.customer.pk),
        }, format='multipart')
        self.assertEqual(response.status_code, 201, response.data)
        bill = HandwrittenBill.objects.get(pk=response.data['id'])
        self.assertEqual(bill.merchant, self.merchant)
        self.assertEqual(bill.customer, self.customer)

    def test_manual_bill_corrections_are_saved_validated_and_used_for_invoice(self):
        original = {
            'raw_text': 'Invoice No: 12345\\nItem A\\n100.00',
            'invoice_number': {'value': '12345', 'confidence': 48},
            'total_amount': {'value': '100.00', 'confidence': 50},
        }
        bill = HandwrittenBill.objects.create(
            merchant=self.merchant,
            customer=self.customer,
            image=self._create_test_image(),
            status=BillStatus.EXTRACTED,
            extracted_data=original,
        )
        response = self.client.patch(reverse('bill-review', kwargs={'pk': bill.pk}), {
            'invoice_number': 'INV-CORRECTED',
            'items': [{'name': 'Handwritten item', 'quantity': '2', 'unit_price': '50'}],
            'tax_amount': '0', 'discount_amount': '0', 'total_amount': '100',
            'currency': 'INR', 'customer': str(self.customer.pk),
        }, format='json')
        self.assertEqual(response.status_code, 200, response.data)
        bill.refresh_from_db()
        self.assertEqual(bill.status, BillStatus.REVIEW_REQUIRED)
        self.assertEqual(bill.extracted_data['invoice_number']['value'], 'INV-CORRECTED')
        self.assertEqual(bill.extracted_data['items'][0]['total_price'], '100.00')
        self.assertEqual(bill.extracted_data['source_extracted_data']['raw_text'], original['raw_text'])

        validation_response = self.client.post(reverse('bill-validate', kwargs={'pk': bill.pk}))
        self.assertEqual(validation_response.status_code, 200, validation_response.data)
        bill.refresh_from_db()
        self.assertEqual(bill.status, BillStatus.VALIDATED)
        invoice_response = self.client.post(reverse('bill-create-invoice', kwargs={'pk': bill.pk}))
        self.assertEqual(invoice_response.status_code, 200, invoice_response.data)
        self.assertEqual(invoice_response.data['invoice_number'], 'INV-CORRECTED')

    def test_manual_bill_correction_rejects_inconsistent_invoice_total(self):
        bill = HandwrittenBill.objects.create(
            merchant=self.merchant,
            customer=self.customer,
            image=self._create_test_image(),
            status=BillStatus.EXTRACTED,
            extracted_data={'raw_text': 'raw OCR'},
        )
        response = self.client.patch(reverse('bill-review', kwargs={'pk': bill.pk}), {
            'invoice_number': 'INV-BAD',
            'items': [{'name': 'Item', 'quantity': '1', 'unit_price': '100'}],
            'tax_amount': '0', 'discount_amount': '0', 'total_amount': '90',
            'currency': 'INR', 'customer': str(self.customer.pk),
        }, format='json')
        self.assertEqual(response.status_code, 400)
        bill.refresh_from_db()
        self.assertEqual(bill.extracted_data['raw_text'], 'raw OCR')
        self.assertEqual(bill.status, BillStatus.EXTRACTED)

    def test_low_confidence_ocr_requires_manual_review_before_validation(self):
        bill = HandwrittenBill.objects.create(
            merchant=self.merchant,
            customer=self.customer,
            image=self._create_test_image(),
            status=BillStatus.EXTRACTED,
            confidence_score=8,
            extracted_data={
                'invoice_number': {'value': 'I8'},
                'items': [{'name': 'Unclear', 'quantity': '1', 'unit_price': '100', 'total_price': '100'}],
                'subtotal': {'value': '100'}, 'tax_amount': {'value': '0'},
                'discount_amount': {'value': '0'}, 'total_amount': {'value': '100'},
            },
        )
        response = self.client.post(reverse('bill-validate', kwargs={'pk': bill.pk}))
        self.assertEqual(response.status_code, 400)
        self.assertIn('Correct the extracted fields', response.data['errors'][0])

    @patch('bills.views.LocalBillExtractor.extract_bill_data', side_effect=RuntimeError('Sensitive debug exception detail'))
    def test_bill_extraction_failure_returns_safe_message(self, _mock_extract):
        bill = HandwrittenBill.objects.create(
            merchant=self.merchant,
            customer=self.customer,
            image=self._create_test_image(),
            status=BillStatus.UPLOADED,
        )
        response = self.client.post(reverse('bill-extract', kwargs={'pk': bill.pk}))
        self.assertEqual(response.status_code, 500)
        self.assertNotIn('Sensitive debug exception detail', str(response.data))
        self.assertIn('Bill extraction failed', response.data['error'])
        bill.refresh_from_db()
        self.assertNotIn('Sensitive debug exception detail', bill.error_info)

    def test_invalid_image_format(self):
        file = SimpleUploadedFile("test.txt", b"not an image", content_type="text/plain")
        with self.assertRaises(ValidationError):
            validate_image_format(file)

    @patch('bills.services.local_extraction.get_easyocr_reader')
    def test_mock_extraction(self, mock_get_reader):
        mock_reader = mock_get_reader.return_value
        mock_reader.readtext.return_value = [
            ([[0, 0], [1, 0], [1, 1], [0, 1]], "Phone: 9876543210", 0.9),
            ([[0, 0], [1, 0], [1, 1], [0, 1]], "Invoice No: 12345", 0.9),
            ([[0, 0], [1, 0], [1, 1], [0, 1]], "Item A", 0.9),
            ([[0, 0], [1, 0], [1, 1], [0, 1]], "100.00", 0.9),
            ([[0, 0], [1, 0], [1, 1], [0, 1]], "Total Amount: 100.00", 0.9),
        ]
        bill = HandwrittenBill.objects.create(merchant=self.merchant, image=self._create_test_image())
        extractor = LocalBillExtractor()
        data = extractor.extract_bill_data(bill)
        
        self.assertEqual(bill.status, BillStatus.EXTRACTED)
        self.assertIn("invoice_number", data)
        self.assertEqual(bill.extracted_data['subtotal']['value'], "100.00")

    @patch('bills.services.local_extraction.get_easyocr_reader')
    def test_successful_validation(self, mock_get_reader):
        mock_reader = mock_get_reader.return_value
        mock_reader.readtext.return_value = [
            ([[0, 0], [1, 0], [1, 1], [0, 1]], "Phone: 9876543210", 0.9),
            ([[0, 0], [1, 0], [1, 1], [0, 1]], "Invoice No: 12345", 0.9),
            ([[0, 0], [1, 0], [1, 1], [0, 1]], "Item A", 0.9),
            ([[0, 0], [1, 0], [1, 1], [0, 1]], "100.00", 0.9),
            ([[0, 0], [1, 0], [1, 1], [0, 1]], "Total Amount: 100.00", 0.9),
        ]
        bill = HandwrittenBill.objects.create(merchant=self.merchant, image=self._create_test_image())
        extractor = LocalBillExtractor()
        extractor.extract_bill_data(bill)
        
        errors = validate_extracted_data(bill)
        self.assertEqual(len(errors), 0)
        self.assertEqual(bill.status, BillStatus.VALIDATED)

    @patch('bills.services.local_extraction.get_easyocr_reader')
    def test_validation_failure_math_error(self, mock_get_reader):
        mock_reader = mock_get_reader.return_value
        mock_reader.readtext.return_value = [
            ([[0, 0], [1, 0], [1, 1], [0, 1]], "Phone: 9876543210", 0.9),
            ([[0, 0], [1, 0], [1, 1], [0, 1]], "Invoice No: 12345", 0.9),
            ([[0, 0], [1, 0], [1, 1], [0, 1]], "Item A", 0.9),
            ([[0, 0], [1, 0], [1, 1], [0, 1]], "100.00", 0.9),
            ([[0, 0], [1, 0], [1, 1], [0, 1]], "Total Amount: 100.00", 0.9),
        ]
        bill = HandwrittenBill.objects.create(merchant=self.merchant, image=self._create_test_image())
        extractor = LocalBillExtractor()
        data = extractor.extract_bill_data(bill)
        
        # Corrupt the math
        data['items'][0]['total_price'] = "999.00"
        bill.extracted_data = data
        bill.save()
        
        errors = validate_extracted_data(bill)
        self.assertGreater(len(errors), 0)
        self.assertEqual(bill.status, BillStatus.REVIEW_REQUIRED)

    @patch('bills.services.local_extraction.get_easyocr_reader')
    def test_invoice_creation(self, mock_get_reader):
        mock_reader = mock_get_reader.return_value
        mock_reader.readtext.return_value = [
            ([[0, 0], [1, 0], [1, 1], [0, 1]], "Phone: 9876543210", 0.9),
            ([[0, 0], [1, 0], [1, 1], [0, 1]], "Invoice No: 12345", 0.9),
            ([[0, 0], [1, 0], [1, 1], [0, 1]], "Item A", 0.9),
            ([[0, 0], [1, 0], [1, 1], [0, 1]], "100.00", 0.9),
            ([[0, 0], [1, 0], [1, 1], [0, 1]], "Total Amount: 100.00", 0.9),
        ]
        bill = HandwrittenBill.objects.create(merchant=self.merchant, image=self._create_test_image())
        extractor = LocalBillExtractor()
        extractor.extract_bill_data(bill)
        validate_extracted_data(bill)
        
        invoice = create_invoice_from_bill(bill)
        self.assertEqual(bill.status, BillStatus.INVOICE_CREATED)
        self.assertEqual(invoice.merchant, self.merchant)
        self.assertEqual(invoice.total_amount, Decimal("100.00"))
        
    @patch('bills.services.local_extraction.get_easyocr_reader')
    def test_duplicate_invoice_protection(self, mock_get_reader):
        mock_reader = mock_get_reader.return_value
        mock_reader.readtext.return_value = [
            ([[0, 0], [1, 0], [1, 1], [0, 1]], "Phone: 9876543210", 0.9),
            ([[0, 0], [1, 0], [1, 1], [0, 1]], "Invoice No: 12345", 0.9),
            ([[0, 0], [1, 0], [1, 1], [0, 1]], "Item A", 0.9),
            ([[0, 0], [1, 0], [1, 1], [0, 1]], "100.00", 0.9),
            ([[0, 0], [1, 0], [1, 1], [0, 1]], "Total Amount: 100.00", 0.9),
        ]
        bill = HandwrittenBill.objects.create(merchant=self.merchant, image=self._create_test_image())
        extractor = LocalBillExtractor()
        extractor.extract_bill_data(bill)
        validate_extracted_data(bill)
        
        create_invoice_from_bill(bill)
        
        # Second attempt should fail
        with self.assertRaises(ValueError):
            create_invoice_from_bill(bill)

    @patch('bills.services.local_extraction.get_easyocr_reader')
    def test_parser_extracts_vendor_date_tax_discount_and_inline_items(self, mock_get_reader):
        mock_reader = mock_get_reader.return_value
        mock_reader.readtext.return_value = [
            ([[0, 0], [1, 0], [1, 1], [0, 1]], "Bharat Traders", 0.92),
            ([[0, 0], [1, 0], [1, 1], [0, 1]], "Invoice No: INV-778", 0.91),
            ([[0, 0], [1, 0], [1, 1], [0, 1]], "Date: 29/12/2026", 0.90),
            ([[0, 0], [1, 0], [1, 1], [0, 1]], "Sugar Pack 100.00", 0.88),
            ([[0, 0], [1, 0], [1, 1], [0, 1]], "Subtotal: 100.00", 0.90),
            ([[0, 0], [1, 0], [1, 1], [0, 1]], "GST: 18.00", 0.87),
            ([[0, 0], [1, 0], [1, 1], [0, 1]], "Discount: 8.00", 0.86),
            ([[0, 0], [1, 0], [1, 1], [0, 1]], "Grand Total: 110.00", 0.94),
        ]
        bill = HandwrittenBill.objects.create(merchant=self.merchant, image=self._create_test_image())
        extractor = LocalBillExtractor()
        data = extractor.extract_bill_data(bill)
        self.assertEqual(data['vendor']['value'], 'Bharat Traders')
        self.assertEqual(data['bill_date']['value'], '29/12/2026')
        self.assertEqual(data['invoice_number']['value'], 'INV-778')
        self.assertEqual(data['items'][0]['name'], 'Sugar Pack')
        self.assertEqual(data['items'][0]['unit_price'], '100.00')
        self.assertEqual(data['subtotal']['value'], '100.00')
        self.assertEqual(data['tax_amount']['value'], '18.00')
        self.assertEqual(data['discount_amount']['value'], '8.00')
        self.assertEqual(data['total_amount']['value'], '110.00')
        validate_extracted_data(bill)
        bill.refresh_from_db()
        self.assertEqual(bill.status, BillStatus.VALIDATED)

    def test_extract_failure_message_clarifies_easyocr_does_not_require_ollama(self):
        bill = HandwrittenBill.objects.create(merchant=self.merchant, image=self._create_test_image())
        with patch('bills.views.LocalBillExtractor.extract_bill_data', side_effect=RuntimeError('boom')):
            res = self.client.post(reverse('bill-extract', kwargs={'pk': bill.pk}))
        self.assertEqual(res.status_code, 500)
        self.assertIn('EasyOCR', res.data['error'])
        self.assertIn('does not use Ollama', res.data['error'])
