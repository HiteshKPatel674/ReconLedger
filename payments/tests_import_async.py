from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient
from rest_framework import status
from django.contrib.auth import get_user_model
from customers.models import Customer, Merchant
from invoices.models import Invoice
from payments.models import PaymentTransaction, StatementImportJob, StatementImportJobStatus
from payments.tasks import process_statement_import_job
from django.core.files.uploadedfile import SimpleUploadedFile
import uuid

User = get_user_model()

class AsyncImportTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email='testmerchant@example.com',
            password='testpassword123',
            first_name='Test',
            last_name='Merchant'
        )
        self.merchant = Merchant.objects.create(
            owner=self.user,
            business_name='Test Business',
            business_type='INDIVIDUAL'
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        
        self.other_user = User.objects.create_user(
            email='other@example.com',
            password='testpassword123'
        )
        self.other_merchant = Merchant.objects.create(
            owner=self.other_user,
            business_name='Other Business'
        )
        self.other_client = APIClient()
        self.other_client.force_authenticate(user=self.other_user)

    def test_job_creation_and_status(self):
        csv_content = 'Date,Narration,Withdrawal Amt,Deposit Amt,Closing Balance,Reference\n27-08-2026,UPI/RAHUL,,5000.00,5000.00,UTR-001'
        file = SimpleUploadedFile('test.csv', csv_content.encode('utf-8'))
        
        from unittest.mock import patch
        
        with patch('payments.views.process_statement_import_job.delay') as mock_delay:
            response = self.client.post(
                reverse('payment_statement_import'),
                {'provider': 'HDFC', 'file': file},
                format='multipart'
            )
            self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED)
            self.assertIn('job_id', response.data)
            mock_delay.assert_called_once()
        
        job_id = response.data['job_id']
        job = StatementImportJob.objects.get(id=job_id)
        self.assertEqual(job.status, StatementImportJobStatus.PENDING)
        
        # Test status endpoint
        status_response = self.client.get(reverse('import-job-detail', kwargs={'pk': job_id}))
        self.assertEqual(status_response.status_code, status.HTTP_200_OK)
        self.assertEqual(status_response.data['status'], 'PENDING')

    def test_successful_async_processing(self):
        csv_content = 'Date,Narration,Withdrawal Amt,Deposit Amt,Closing Balance,Reference\n27-08-2026,UPI/RAHUL,,5000.00,5000.00,UTR-001'
        job = StatementImportJob.objects.create(
            merchant=self.merchant,
            provider='HDFC',
            filename='test.csv',
            file_content=csv_content,
            status=StatementImportJobStatus.PENDING
        )
        
        process_statement_import_job(job.id)
        
        job.refresh_from_db()
        self.assertEqual(job.status, StatementImportJobStatus.COMPLETED)
        self.assertEqual(job.created, 1)
        self.assertEqual(job.failed, 0)
        self.assertEqual(PaymentTransaction.objects.count(), 1)

    def test_duplicate_statement_retry(self):
        csv_content = 'Date,Narration,Withdrawal Amt,Deposit Amt,Closing Balance,Reference\n27-08-2026,UPI/RAHUL,,5000.00,5000.00,UTR-002'
        job1 = StatementImportJob.objects.create(merchant=self.merchant, provider='HDFC', filename='t.csv', file_content=csv_content)
        process_statement_import_job(job1.id)
        
        # Process exact same file again
        job2 = StatementImportJob.objects.create(merchant=self.merchant, provider='HDFC', filename='t2.csv', file_content=csv_content)
        process_statement_import_job(job2.id)
        
        job2.refresh_from_db()
        self.assertEqual(job2.status, StatementImportJobStatus.COMPLETED)
        self.assertEqual(job2.created, 0)
        self.assertEqual(job2.duplicates, 1)
        self.assertEqual(PaymentTransaction.objects.count(), 1)

    def test_partial_row_failures(self):
        # 1 valid, 1 invalid amount format
        csv_content = 'Date,Narration,Withdrawal Amt,Deposit Amt,Closing Balance,Reference\n27-08-2026,UPI/RAHUL,,5000.00,5000.00,UTR-003\n27-08-2026,UPI/INVALID,,INVALID,100,UTR-004'
        job = StatementImportJob.objects.create(merchant=self.merchant, provider='HDFC', filename='test.csv', file_content=csv_content)
        process_statement_import_job(job.id)
        
        job.refresh_from_db()
        self.assertEqual(job.status, StatementImportJobStatus.PARTIAL_FAILURE)
        self.assertEqual(job.created, 1)
        self.assertEqual(job.failed, 1)
        
    def test_worker_retry_after_failure(self):
        # Simulate worker processing a non-existent job
        # Since it just returns and logs, it shouldn't raise exception
        process_statement_import_job(uuid.uuid4())

    def test_merchant_isolation_unauthorized_access(self):
        job = StatementImportJob.objects.create(
            merchant=self.merchant,
            provider='HDFC',
            filename='test.csv',
            file_content='data'
        )
        
        # Other merchant tries to access status
        response = self.other_client.get(reverse('import-job-detail', kwargs={'pk': job.id}))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_large_statement_behavior(self):
        # Creating a large CSV
        rows = ['Date,Narration,Withdrawal Amt,Deposit Amt,Closing Balance,Reference']
        for i in range(100):
            rows.append(f'27-08-2026,UPI/TXN,,5000.00,5000.00,UTR-LARGE-{i}')
        
        csv_content = '\n'.join(rows)
        job = StatementImportJob.objects.create(merchant=self.merchant, provider='HDFC', filename='large.csv', file_content=csv_content)
        process_statement_import_job(job.id)
        
        job.refresh_from_db()
        self.assertEqual(job.status, StatementImportJobStatus.COMPLETED)
        self.assertEqual(job.created, 100)
