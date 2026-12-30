from celery import shared_task
from django.db import OperationalError
from .services import run_reconciliation_for_merchant
from customers.models import Merchant

@shared_task(
    bind=True,
    autoretry_for=(OperationalError,),
    retry_backoff=True,
    retry_jitter=True,
    max_retries=3,
    acks_late=True,
    reject_on_worker_lost=True,
)
def run_reconciliation_task(self, merchant_id):
    try:
        merchant = Merchant.objects.get(id=merchant_id)
        # The service runs synchronously here and performs all atomic updates safely
        run_reconciliation_for_merchant(merchant)
        return f"Successfully ran reconciliation for merchant {merchant_id}"
    except Merchant.DoesNotExist:
        return f"Merchant {merchant_id} not found"
