from django.core.management.base import BaseCommand
from django.db import transaction
from payments.models import Refund
from reconciliation.services import append_refund_audit_log

class Command(BaseCommand):
    help = 'Backfills ReconciliationAuditLog records for existing Refund records'

    def handle(self, *args, **kwargs):
        self.stdout.write("Starting refund audit log backfill...")

        refunds = Refund.objects.all()
        count = 0
        
        with transaction.atomic():
            for refund in refunds:
                # Always ensure PENDING is in the log (even if it's currently REFUNDED)
                # because the obligation was created first.
                append_refund_audit_log(
                    merchant=refund.merchant,
                    refund=refund,
                    action='REFUND_PENDING',
                    notes=f"Refund obligation of ₹{refund.amount} pending."
                )
                
                # If the refund is already processed, add the REFUND_PROCESSED log
                if refund.status == 'REFUNDED':
                    append_refund_audit_log(
                        merchant=refund.merchant,
                        refund=refund,
                        action='REFUND_PROCESSED',
                        notes=f"Refund of ₹{refund.amount} processed via {refund.method or 'Unknown'}. Ref: {refund.reference or 'N/A'}"
                    )
                
                # If it failed, add failed
                if refund.status == 'FAILED':
                    append_refund_audit_log(
                        merchant=refund.merchant,
                        refund=refund,
                        action='REFUND_FAILED',
                        notes=f"Refund processing failed."
                    )
                    
                count += 1
                
        self.stdout.write(self.style.SUCCESS(f"Successfully backfilled audit logs for {count} refund obligations."))
