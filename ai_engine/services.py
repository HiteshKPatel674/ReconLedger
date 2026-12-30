from abc import ABC, abstractmethod
from reconciliation.models import ReconciliationRecord
from .models import AIExplanation

class BaseReconciliationExplainer(ABC):
    @abstractmethod
    def generate_explanation(self, record: ReconciliationRecord) -> str:
        """Strictly read-only generator of human-readable explanations."""
        pass
        
    def process_and_save(self, record: ReconciliationRecord) -> AIExplanation:
        """Generates explanation and saves it to AIExplanation model."""
        explanation_text = self.generate_explanation(record)
        explanation_obj, _ = AIExplanation.objects.update_or_create(
            record=record,
            defaults={'explanation': explanation_text}
        )
        return explanation_obj

class MockReconciliationExplainer(BaseReconciliationExplainer):
    def generate_explanation(self, record: ReconciliationRecord) -> str:
        invoice_num = record.candidate_invoice.invoice_number if record.candidate_invoice else 'None'
        return (f"Mock AI Explanation: Payment of {record.received_amount} "
                f"matches invoice {invoice_num} with deterministic score {record.confidence_score}.")
