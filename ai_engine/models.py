import uuid
from django.db import models
from reconciliation.models import ReconciliationRecord

class AIExplanation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    record = models.OneToOneField(
        ReconciliationRecord, 
        on_delete=models.CASCADE, 
        related_name='ai_explanation'
    )
    explanation = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    def __str__(self):
        return f"Explanation for {self.record_id}"
