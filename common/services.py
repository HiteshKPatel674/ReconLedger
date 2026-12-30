from typing import Optional, Dict, Any
from django.db import transaction
from common.models import FinancialAuditLog
from customers.models import Merchant

class FinancialAuditService:
    @staticmethod
    def record(
        event_type: str,
        entity_type: str,
        entity_id: str,
        merchant: Merchant,
        actor=None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> FinancialAuditLog:
        """
        Records a financial audit event.
        Must be called within an atomic transaction alongside the state change.
        """
        metadata = metadata or {}
        
        return FinancialAuditLog.objects.create(
            event_type=event_type,
            entity_type=entity_type,
            entity_id=str(entity_id),
            merchant=merchant,
            actor=actor,
            metadata=metadata
        )
