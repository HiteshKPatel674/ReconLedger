import re
import difflib
from decimal import Decimal
from typing import Tuple, List, Set, Dict, Any
from django.db.models import Q
from invoices.models import Invoice, InvoiceStatus
from payments.models import PaymentTransaction
from customers.models import Merchant, Customer


class ReconciliationEngine:
    """
    Deterministic scoring and candidate retrieval engine for reconciliation (Phase 23).
    """

    @classmethod
    def get_candidates(cls, merchant: Merchant, payment: PaymentTransaction, rejected_ids: Set[str]) -> List[Invoice]:
        """
        Broadly retrieves candidate invoices for an unmatched payment.
        Avoids O(I) scaling by filtering intelligently via Django ORM.
        """
        base_query = Invoice.objects.filter(
            merchant=merchant,
            currency=payment.currency,
            status__in=[InvoiceStatus.ISSUED, InvoiceStatus.OVERDUE, InvoiceStatus.PAID] 
        )

        from django.db.models import Sum, F, Subquery, OuterRef, Case, When, Value, DecimalField
        from django.db.models.functions import Coalesce
        from payments.models import RefundStatus
        from payments.balances import CAPTURED_STATUSES

        candidates = set()
        
        amount = payment.amount
        min_amount = amount * Decimal('0.9')
        max_amount = amount * Decimal('1.1')
        
        # 1. Amount Proximity
        received_sq = PaymentTransaction.objects.filter(
            invoice=OuterRef('pk'),
            status__in=CAPTURED_STATUSES
        ).values('invoice').annotate(
            total=Sum('applied_amount')
        ).values('total')

        refunded_from_applied_sq = PaymentTransaction.objects.filter(
            invoice=OuterRef('pk'),
            status__in=CAPTURED_STATUSES,
            refund_obligation__status=RefundStatus.REFUNDED,
        ).values('invoice').annotate(
            total=Sum(Case(
                When(
                    refund_obligation__amount__lte=F('amount') - F('applied_amount'),
                    then=Value(Decimal('0.00')),
                ),
                When(
                    refund_obligation__amount__gte=F('amount'),
                    then=F('applied_amount'),
                ),
                default=F('refund_obligation__amount') - (F('amount') - F('applied_amount')),
                output_field=DecimalField(max_digits=12, decimal_places=2),
            ))
        ).values('total')

        bq_annotated = base_query.annotate(
            received_db=Coalesce(Subquery(received_sq), Decimal('0.00'))
        ).annotate(
            refunded_from_applied_db=Coalesce(Subquery(refunded_from_applied_sq), Decimal('0.00'))
        ).annotate(
            outstanding_db=Case(
                When(
                    total_amount__gt=F('received_db') - F('refunded_from_applied_db'),
                    then=F('total_amount') - F('received_db') + F('refunded_from_applied_db'),
                ),
                default=Value(Decimal('0.00')),
                output_field=DecimalField(max_digits=12, decimal_places=2),
            )
        )

        q_total = Q(
            total_amount__gte=min_amount, 
            total_amount__lte=max_amount
        )
        q_outstanding = Q(
            outstanding_db__gte=amount * Decimal('0.5'),
            outstanding_db__lte=amount * Decimal('10.0')
        )

        candidates.update(bq_annotated.filter(q_total | q_outstanding))
        
        # 2. Text based matches
        payment_text = f"{payment.transaction_reference} {payment.provider_transaction_id} {payment.metadata.get('narration', '')}".upper()
        tokens = re.split(r'[^A-Z0-9]', payment_text)
        tokens = [t for t in tokens if len(t) > 2]
        if tokens:
            candidates.update(base_query.filter(invoice_number__in=tokens))
            
        # 3. Customer matches
        if payment.customer:
            candidates.update(base_query.filter(customer=payment.customer))
            
        # Fuzzy check on recent invoices
        recent = base_query.order_by('-created_at')[:100]
        for inv in recent:
            if inv not in candidates:
                if inv.customer and inv.customer.name.upper() in payment_text:
                    candidates.add(inv)

        filtered_candidates = [c for c in candidates if str(c.id) not in rejected_ids]
        return filtered_candidates

    @classmethod
    def _normalize_string(cls, text: str) -> str:
        if not text:
            return ""
        return re.sub(r'[^a-z0-9]', '', str(text).lower())

    @classmethod
    def _string_similarity(cls, str1: str, str2: str) -> float:
        if not str1 or not str2:
            return 0.0
        return difflib.SequenceMatcher(None, str1, str2).ratio()

    @classmethod
    def score_candidate(cls, invoice: Invoice, payment: PaymentTransaction) -> Tuple[int, Dict[str, Any]]:
        """
        Deterministically score a candidate against a payment.
        Returns: (score [0-100], dict_of_signals)
        """
        score = 0
        signals = {
            'invoice_reference': {'score': 0, 'max_score': 40, 'matched': False, 'explanation': ""},
            'customer_similarity': {'score': 0, 'max_score': 25, 'matched': False, 'explanation': ""},
            'amount': {'score': 0, 'max_score': 20, 'matched': False, 'explanation': ""},
            'date_proximity': {'score': 0, 'max_score': 10, 'matched': False, 'explanation': ""},
            'metadata': {'score': 0, 'max_score': 5, 'matched': False, 'explanation': ""},
        }
        
        payment_ref_text = cls._normalize_string(payment.transaction_reference)
        payment_prov_text = cls._normalize_string(payment.provider_transaction_id)
        payment_narr_text = cls._normalize_string(payment.metadata.get('narration', ''))
        
        inv_num_norm = cls._normalize_string(invoice.invoice_number)
        
        # 1. Invoice Reference Match (40 pts)
        if inv_num_norm and (inv_num_norm in payment_ref_text or inv_num_norm in payment_prov_text or inv_num_norm in payment_narr_text):
            score += 40
            signals['invoice_reference']['score'] = 40
            signals['invoice_reference']['matched'] = True
            signals['invoice_reference']['explanation'] = f"Invoice reference '{invoice.invoice_number}' explicitly matched in payment metadata."
            
        # 2. Customer Similarity (25 pts)
        cust_sim = 0.0
        if invoice.customer:
            cust_norm = cls._normalize_string(invoice.customer.name)
            sim = cls._string_similarity(cust_norm, payment_narr_text)
            if invoice.customer == payment.customer:
                cust_sim = 1.0
            elif cust_norm in payment_narr_text and len(cust_norm) > 3:
                cust_sim = 0.95
            else:
                cust_sim = sim
                
        cust_score = int(cust_sim * 25)
        score += cust_score
        signals['customer_similarity']['score'] = cust_score
        if cust_sim > 0.8:
            signals['customer_similarity']['matched'] = True
            signals['customer_similarity']['explanation'] = f"Strong customer match (similarity: {cust_sim:.2f})."
        elif cust_sim > 0.5:
            signals['customer_similarity']['matched'] = True
            signals['customer_similarity']['explanation'] = f"Partial customer match (similarity: {cust_sim:.2f})."
            
        # 3. Amount Compatibility (20 pts)
        expected = invoice.total_amount
        from reconciliation.services import calculate_invoice_payment_state
        state = calculate_invoice_payment_state(invoice)
        outstanding = state['outstanding']
        
        amount = payment.amount
        if amount == expected:
            score += 20
            signals['amount']['score'] = 20
            signals['amount']['matched'] = True
            signals['amount']['explanation'] = "Exact match with invoice total amount."
        elif outstanding > 0 and amount == outstanding:
            score += 20
            signals['amount']['score'] = 20
            signals['amount']['matched'] = True
            signals['amount']['explanation'] = "Exact match with invoice outstanding balance."
        elif outstanding > 0 and amount < outstanding and amount >= (outstanding * Decimal('0.1')):
            score += 10
            signals['amount']['score'] = 10
            signals['amount']['matched'] = True
            signals['amount']['explanation'] = f"Plausible partial payment (covers {float(amount/outstanding)*100:.0f}% of outstanding)."
        elif amount > expected and amount <= (expected * Decimal('1.1')):
            score += 10
            signals['amount']['score'] = 10
            signals['amount']['matched'] = True
            signals['amount']['explanation'] = "Plausible overpayment (within 10% margin)."
            
        # 4. Date Proximity (10 pts)
        date_score = 0
        if payment.payment_timestamp and invoice.issue_date:
            days_diff = abs((payment.payment_timestamp.date() - invoice.issue_date).days)
            if days_diff <= 3:
                date_score = 10
            elif days_diff <= 7:
                date_score = 7
            elif days_diff <= 14:
                date_score = 4
                
            score += date_score
            signals['date_proximity']['score'] = date_score
            if date_score > 0:
                signals['date_proximity']['matched'] = True
                signals['date_proximity']['explanation'] = f"Payment date is within {days_diff} days of invoice issue date."
                
        # 5. Metadata / Reference Similarity (5 pts)
        meta_score = 0
        for item in invoice.items.all():
            item_norm = cls._normalize_string(item.name)
            if len(item_norm) > 4 and item_norm in payment_narr_text:
                meta_score = 5
                signals['metadata']['score'] = meta_score
                signals['metadata']['matched'] = True
                signals['metadata']['explanation'] = f"Invoice item '{item.name}' found in payment narration."
                break
                
        score += meta_score
        score = min(score, 100)
        
        signals['total_score'] = score
            
        return score, signals
