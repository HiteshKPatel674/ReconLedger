import logging
from celery import shared_task
from django.db import OperationalError, transaction
from django.utils import timezone
from payments.models import StatementImportJob, StatementImportJobStatus
from payments.import_service import BankStatementImportService
from reconciliation.services import run_reconciliation_for_merchant
from payments.adapters import HDFCStatementAdapter, SBIStatementAdapter, GenericStatementAdapter

logger = logging.getLogger(__name__)

ADAPTER_MAP = {
    'HDFC': HDFCStatementAdapter,
    'SBI': SBIStatementAdapter,
    'GENERIC': GenericStatementAdapter,
    'Generic CSV': GenericStatementAdapter,
}

@shared_task(
    bind=True,
    autoretry_for=(OperationalError,),
    retry_backoff=True,
    retry_jitter=True,
    max_retries=3,
    acks_late=True,
    reject_on_worker_lost=True,
)
def process_statement_import_job(self, job_id):
    try:
        with transaction.atomic():
            job = StatementImportJob.objects.select_for_update().get(id=job_id)
            if job.status in (
                StatementImportJobStatus.COMPLETED,
                StatementImportJobStatus.PARTIAL_FAILURE,
                StatementImportJobStatus.FAILED,
            ):
                logger.info("Statement import job already terminal: job_id=%s", job_id)
                return job.status

            logger.info("Starting statement import job: job_id=%s", job_id)
            job.status = StatementImportJobStatus.PROCESSING
            job.save(update_fields=['status', 'updated_at'])

            adapter_class = ADAPTER_MAP.get(
                job.provider.upper() if job.provider.upper() in ADAPTER_MAP else job.provider
            )
            if not adapter_class:
                raise ValueError(f"Unsupported provider: {job.provider}")

            BankStatementImportService.import_statement_for_job(job, adapter_class)
            if job.created > 0:
                run_reconciliation_for_merchant(job.merchant)

            if job.failed == 0 and len(job.errors) == 0:
                job.status = StatementImportJobStatus.COMPLETED
            elif job.created > 0 or job.duplicates > 0 or job.debits_skipped > 0:
                job.status = StatementImportJobStatus.PARTIAL_FAILURE
            else:
                job.status = StatementImportJobStatus.FAILED
            job.save(update_fields=[
                'status', 'total_rows', 'created', 'debits_skipped', 'duplicates',
                'failed', 'errors', 'updated_at',
            ])
            return job.status
    except StatementImportJob.DoesNotExist:
        logger.warning("Statement import job not found: job_id=%s", job_id)
        return None
    except OperationalError:
        # Let Celery retry after the transaction has rolled back. Payment
        # ingestion is idempotent, and the job state rolls back with its rows.
        raise
    except Exception as e:
        logger.exception("Statement import job failed: job_id=%s", job_id)
        with transaction.atomic():
            failed_job = StatementImportJob.objects.select_for_update().filter(id=job_id).first()
            if failed_job is None:
                return None
            if failed_job.status in (
                StatementImportJobStatus.COMPLETED,
                StatementImportJobStatus.PARTIAL_FAILURE,
                StatementImportJobStatus.FAILED,
            ):
                return failed_job.status
            failed_job.status = StatementImportJobStatus.FAILED
            failed_job.errors = [{"row": None, "error": str(e)[:500], "reference": None}]
            failed_job.updated_at = timezone.now()
            failed_job.save(update_fields=['status', 'errors', 'updated_at'])
        return StatementImportJobStatus.FAILED
