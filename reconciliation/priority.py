from datetime import date
from reconciliation.models import ReconciliationRecord, MatchType, ReconciliationStatus

def calculate_review_priority(record: ReconciliationRecord) -> str:
    """
    Deterministically calculates the review priority for a reconciliation record.
    Returns: 'HIGH', 'MEDIUM', 'LOW', or 'NONE'
    """
    # Rule 1: Not pending review
    if record.status != ReconciliationStatus.PENDING_REVIEW:
        return 'NONE'
        
    # Rule 2: POSSIBLE_MATCH
    if record.match_type == MatchType.POSSIBLE_MATCH:
        if record.confidence_score >= 90:
            return 'HIGH'
        elif record.confidence_score >= 70:
            return 'MEDIUM'
        else:
            return 'LOW'
            
    # Rule 3: UNMATCHED_PAYMENT
    if record.match_type == MatchType.UNMATCHED_PAYMENT:
        if record.received_amount >= 10000:
            return 'HIGH'
        return 'MEDIUM'
        
    # Rule 4: UNPAID_INVOICE
    if record.match_type == MatchType.UNPAID_INVOICE:
        if record.invoice and record.invoice.due_date:
            if record.invoice.due_date < date.today():
                return 'HIGH'
        return 'MEDIUM'
        
    # Rule 5: PARTIAL_MATCH / OVERPAYMENT
    if record.match_type in [MatchType.PARTIAL_MATCH, MatchType.OVERPAYMENT]:
        return 'MEDIUM'
        
    # Rule 6: Fallback
    return 'LOW'
