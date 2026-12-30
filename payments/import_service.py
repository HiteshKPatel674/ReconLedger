import uuid
from typing import Dict, Any, Type
from django.utils import timezone
from dateutil import parser as date_parser

from customers.models import Merchant
from .models import PaymentSource
from .adapters import BaseStatementAdapter
from .ingestion import PaymentIngestionService
import logging

logger = logging.getLogger(__name__)

class BankStatementImportService:
    @staticmethod
    def import_statement_for_job(job, adapter_class: Type[BaseStatementAdapter]):
        """
        Orchestrates the import of a bank statement file attached to a StatementImportJob.
        Uses the provided adapter to parse the file, filters for credits, 
        and safely ingests them using PaymentIngestionService.
        """
        adapter = adapter_class()
        normalized_transactions = adapter.parse(job.file_content)
        
        logger.info(f"[IMPORT SERVICE] rows parsed: {len(normalized_transactions) + len(adapter.errors)}")
        logger.info(f"[IMPORT SERVICE] normalized transactions: {len(normalized_transactions)}")
        
        job.total_rows = len(normalized_transactions) + len(adapter.errors)
        job.failed = len(adapter.errors)
        job.errors = adapter.errors.copy()
        
        for index, tx in enumerate(normalized_transactions):
            if tx.type != 'CREDIT':
                job.debits_skipped += 1
                continue
                
            job.created += 1  # We increment first, but adjust if duplicate or error
            
            # Attempt to parse date robustly
            received_at = None
            if tx.date:
                try:
                    received_at = date_parser.parse(tx.date)
                    if not received_at.tzinfo:
                        received_at = timezone.make_aware(received_at)
                except Exception:
                    pass
            
            try:
                # Ensure unique transaction_reference for idempotency tracking
                import hashlib
                if tx.reference:
                    ref_suffix = tx.reference
                else:
                    hash_str = f"{job.merchant.id}-{tx.date}-{tx.amount}-{tx.narration}".encode('utf-8')
                    ref_suffix = hashlib.md5(hash_str).hexdigest()[:12]
                    
                transaction_reference = f"IMPORT-{ref_suffix}"
                
                ingested_tx = PaymentIngestionService.ingest_transaction(
                    merchant=job.merchant,
                    amount=tx.amount,
                    currency='INR',
                    source=PaymentSource.BANK,
                    payment_method=tx.payment_method,
                    provider=job.provider,
                    provider_transaction_id=tx.reference,
                    transaction_reference=transaction_reference,
                    received_at=received_at,
                    metadata={"narration": tx.narration}
                )
                
                if not getattr(ingested_tx, '_is_new', False):
                    job.created -= 1
                    job.duplicates += 1
            except Exception as e:
                job.created -= 1
                job.failed += 1
                job.errors.append({
                    "row": None,
                    "error": str(e),
                    "reference": tx.reference
                })
                
        logger.info(f"[IMPORT SERVICE] imported: {job.created}")
        logger.info(f"[IMPORT SERVICE] skipped debits: {job.debits_skipped}")
        logger.info(f"[IMPORT SERVICE] duplicates: {job.duplicates}")
        logger.info(f"[IMPORT SERVICE] failures: {job.failed}")
        job.save()

    @staticmethod
    def import_statement(
        merchant: Merchant, 
        adapter_class: Type[BaseStatementAdapter], 
        file_content: str, 
        provider: str
    ) -> Dict[str, Any]:
        """
        Orchestrates the import of a bank statement file.
        Uses the provided adapter to parse the file, filters for credits, 
        and safely ingests them using PaymentIngestionService.
        """
        adapter = adapter_class()
        normalized_transactions = adapter.parse(file_content)
        
        logger.info(f"[IMPORT SERVICE] rows parsed: {len(normalized_transactions) + len(adapter.errors)}")
        logger.info(f"[IMPORT SERVICE] normalized transactions: {len(normalized_transactions)}")
        
        total_rows = len(normalized_transactions) + len(adapter.errors)
        credits = 0
        debits_skipped = 0
        created = 0
        duplicates = 0
        failed = len(adapter.errors)
        errors = adapter.errors.copy()
        
        for index, tx in enumerate(normalized_transactions):
            if tx.type != 'CREDIT':
                debits_skipped += 1
                continue
                
            credits += 1
            
            # Attempt to parse date robustly
            received_at = None
            if tx.date:
                try:
                    received_at = date_parser.parse(tx.date)
                    if not received_at.tzinfo:
                        received_at = timezone.make_aware(received_at)
                except Exception:
                    pass
            
            try:
                # Ensure unique transaction_reference for idempotency tracking
                import hashlib
                if tx.reference:
                    ref_suffix = tx.reference
                else:
                    hash_str = f"{merchant.id}-{tx.date}-{tx.amount}-{tx.narration}".encode('utf-8')
                    ref_suffix = hashlib.md5(hash_str).hexdigest()[:12]
                
                transaction_reference = f"IMPORT-{ref_suffix}"
                
                ingested_tx = PaymentIngestionService.ingest_transaction(
                    merchant=merchant,
                    amount=tx.amount,
                    currency='INR',
                    source=PaymentSource.BANK,
                    payment_method=tx.payment_method,
                    provider=provider,
                    provider_transaction_id=tx.reference,
                    transaction_reference=transaction_reference,
                    received_at=received_at,
                    metadata={"narration": tx.narration}
                )
                
                if getattr(ingested_tx, '_is_new', False):
                    created += 1
                else:
                    duplicates += 1
            except Exception as e:
                failed += 1
                errors.append({
                    "row": None,
                    "error": str(e),
                    "reference": tx.reference
                })
                
        logger.info(f"[IMPORT SERVICE] imported: {created}")
        logger.info(f"[IMPORT SERVICE] skipped debits: {debits_skipped}")
        logger.info(f"[IMPORT SERVICE] duplicates: {duplicates}")
        logger.info(f"[IMPORT SERVICE] failures: {failed}")

        return {
            "total_rows": total_rows,
            "credits": credits,
            "debits_skipped": debits_skipped,
            "created": created,
            "duplicates": duplicates,
            "failed": failed,
            "errors": errors
        }
