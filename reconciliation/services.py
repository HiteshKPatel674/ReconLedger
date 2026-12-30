from decimal import Decimal
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from .models import ReconciliationRecord, MatchType, ReconciliationStatus, ReconciliationAuditLog
from customers.models import Merchant
from invoices.models import Invoice, InvoiceStatus
from payments.models import PaymentTransaction, PaymentTransactionStatus, Refund, RefundStatus
from payments.balances import (
    apply_payment_to_invoice,
    calculate_invoice_balance,
    calculate_invoice_balances,
    calculate_merchant_financials,
    ensure_overpayment_refund,
)
import uuid
from notifications.services import create_notification, check_and_create_customer_pending_notification
from notifications.models import NotificationType

def append_refund_audit_log(merchant, refund, action, notes=""):
    """
    Idempotently appends an audit log to the OVERPAYMENT reconciliation record 
    associated with the given refund.
    """
    rec_record = ReconciliationRecord.objects.filter(
        merchant=merchant, 
        invoice=refund.invoice, 
        match_type=MatchType.OVERPAYMENT
    ).first()
    
    if rec_record:
        if not ReconciliationAuditLog.objects.filter(record=rec_record, action=action).exists():
            ReconciliationAuditLog.objects.create(
                record=rec_record,
                action=action,
                new_status=rec_record.status,
                notes=notes
            )

def calculate_invoice_payment_state(invoice: Invoice) -> dict:
    balance = calculate_invoice_balance(invoice)
    expected = invoice.total_amount
    difference = balance['gross_received'] - expected

    if balance['net_applied'] == Decimal('0.00'):
        match_type = MatchType.UNPAID_INVOICE
    elif balance['outstanding'] > Decimal('0.00'):
        match_type = MatchType.PARTIAL_MATCH
    elif balance['overpayment'] > Decimal('0.00'):
        match_type = MatchType.OVERPAYMENT
    else:
        match_type = MatchType.EXACT_MATCH

    return {
        'expected': expected,
        # Compatibility: `received` has historically meant allocated amount;
        # record.received_amount and total_received continue to mean gross.
        'received': balance['applied_amount'],
        'total_received': balance['gross_received'],
        'applied_amount': balance['applied_amount'],
        'unapplied_amount': balance['unapplied_amount'],
        'successful_refunds': balance['successful_refunds'],
        'refunded_from_applied': balance['refunded_from_applied'],
        'net_applied': balance['net_applied'],
        'outstanding': balance['outstanding'],
        'overpayment': balance['overpayment'],
        'pending_refund_due': balance['pending_refund_due'],
        'difference': difference,
        'match_type': match_type
    }

from .engine import ReconciliationEngine
def run_reconciliation_for_merchant(merchant: Merchant):
    """Reconcile one invoice/payment per transaction to bound lock duration."""
    results = []
    invoice_ids = Invoice.objects.filter(merchant=merchant).order_by('pk').values_list('pk', flat=True)
    for invoice_id in invoice_ids:
        record = _reconcile_invoice(merchant, invoice_id)
        if record is not None:
            results.append(record)

    payment_ids = PaymentTransaction.objects.filter(
        merchant=merchant,
        invoice__isnull=True,
        status=PaymentTransactionStatus.SUCCESS,
    ).order_by('pk').values_list('pk', flat=True)
    for payment_id in payment_ids:
        record = _reconcile_unmatched_payment(merchant, payment_id)
        if record is not None:
            results.append(record)
    return results


@transaction.atomic
def _reconcile_invoice(merchant: Merchant, invoice_id):
    invoice_record = ReconciliationRecord.objects.select_for_update().filter(
        merchant=merchant, invoice_id=invoice_id
    ).first()
    invoice = Invoice.objects.select_for_update().get(pk=invoice_id, merchant=merchant)
    # Draft and cancelled invoices are outside the receivable lifecycle. Keep
    # them out of deterministic balance projection and reconciliation updates.
    if invoice.status in (InvoiceStatus.DRAFT, InvoiceStatus.CANCELLED):
        return invoice_record
    # Normalize legacy/directly-linked successful captures that predate
    # application-on-ingestion. Existing allocations and refund obligations
    # are left intact; processing order is stable for multiple payments.
    # Lock only PaymentTransaction rows (`of=('self',)`): the reverse OneToOne
    # filter `refund_obligation__isnull=True` emits a LEFT OUTER JOIN on
    # `payments_refund`, and PostgreSQL rejects bare `FOR UPDATE` on the
    # nullable side of an outer join.
    unapplied_linked = PaymentTransaction.objects.select_for_update(of=('self',)).filter(
        invoice=invoice,
        status=PaymentTransactionStatus.SUCCESS,
        applied_amount=Decimal('0.00'),
        refund_obligation__isnull=True,
    ).order_by('payment_timestamp', 'created_at', 'pk')
    for payment in unapplied_linked:
        payment = apply_payment_to_invoice(payment, invoice)
        ensure_overpayment_refund(
            payment,
            invoice,
            'Customer overpayment (Invoice reconciliation)',
        )

    state = calculate_invoice_payment_state(invoice)

    match_type = state['match_type']

    # Determine financial state based on authoritative matching logic
    if match_type in [MatchType.EXACT_MATCH, MatchType.OVERPAYMENT]:
        if invoice.status in [InvoiceStatus.ISSUED, InvoiceStatus.OVERDUE]:
            invoice.status = InvoiceStatus.PAID
            invoice.save(update_fields=['status', 'updated_at'])
    elif match_type in [MatchType.PARTIAL_MATCH, MatchType.UNPAID_INVOICE]:
        if invoice.status == InvoiceStatus.PAID:
            invoice.status = InvoiceStatus.ISSUED
            invoice.save(update_fields=['status', 'updated_at'])

    existing = invoice_record

    # If the existing record is REJECTED and the financial state has changed (e.g. new payment),
    # we must unlink it so it remains immutable history, allowing a new evaluation to be created.
    if existing and existing.status == ReconciliationStatus.REJECTED:
        if existing.match_type != match_type or existing.received_amount != state['total_received']:
            existing.invoice = None
            if not existing.candidate_invoice:
                existing.candidate_invoice = invoice
            existing.save(update_fields=['invoice', 'candidate_invoice', 'updated_at'])
            existing = None # Clear existing so we create a new one

    if existing and existing.match_type == match_type and existing.received_amount == state['total_received'] and existing.status in [ReconciliationStatus.CONFIRMED, ReconciliationStatus.REJECTED]:
        status_val = existing.status
    elif match_type in [MatchType.PARTIAL_MATCH, MatchType.OVERPAYMENT]:
        status_val = ReconciliationStatus.PENDING_REVIEW
    else:
        status_val = ReconciliationStatus.AUTO_MATCHED

    record, created = ReconciliationRecord.objects.update_or_create(
        merchant=merchant,
        invoice=invoice,
        defaults={
            'match_type': state['match_type'],
            'status': status_val,
            'expected_amount': state['expected'],
            'received_amount': state['total_received'],
            'difference_amount': state['difference'],
            'confidence_score': 100,
            'matching_reason': 'Deterministic invoice payment sum',
            'matched_at': timezone.now() if status_val == ReconciliationStatus.AUTO_MATCHED else None,
            'candidate_invoice': invoice if state['match_type'] != MatchType.UNPAID_INVOICE else None
        }
    )
    if created or (existing and existing.status != status_val):
        ReconciliationAuditLog.objects.create(
            record=record,
            action='SYSTEM_SCANNED',
            new_status=status_val,
            notes='System generated authoritative invoice state'
        )

        # Phase 14: Emit Notifications
        if status_val == ReconciliationStatus.PENDING_REVIEW:
            create_notification(
                merchant=merchant,
                notification_type=NotificationType.RECONCILIATION_REVIEW,
                title="Reconciliation Review Required",
                message=f"{invoice.invoice_number} requires reconciliation review.",
                related_invoice=invoice,
                related_reconciliation=record,
                idempotency_key=f"REVIEW_{record.id}_{status_val}"
            )

        if invoice.status == InvoiceStatus.PAID and match_type == MatchType.EXACT_MATCH:
            create_notification(
                merchant=merchant,
                notification_type=NotificationType.INVOICE_PAID,
                title="Invoice Paid",
                message=f"{invoice.invoice_number} has been fully paid.",
                related_invoice=invoice,
                related_reconciliation=record,
                idempotency_key=f"PAID_{invoice.id}"
            )

        if match_type == MatchType.PARTIAL_MATCH:
            create_notification(
                merchant=merchant,
                notification_type=NotificationType.PARTIAL_PAYMENT,
                title="Partial Payment Received",
                message=f"₹{state['net_applied']:,.2f} applied to {invoice.invoice_number}. ₹{state['outstanding']:,.2f} remains outstanding.",
                related_invoice=invoice,
                related_reconciliation=record,
                idempotency_key=f"PARTIAL_{record.id}_{state['net_applied']}"
            )
            if invoice.customer:
                check_and_create_customer_pending_notification(invoice.customer)

    # Sync refund audit logs idempotently
    refunds = Refund.objects.filter(invoice=invoice)
    for refund in refunds:
        action = refund.status
        if action == 'REFUNDED':
            action = 'REFUND_PROCESSED'

        clean_status = refund.status.replace('REFUND_', '').lower()
        notes = f"Refund obligation of ₹{refund.amount} {clean_status}."
        append_refund_audit_log(merchant, refund, action, notes)

    return record



@transaction.atomic
def _reconcile_unmatched_payment(merchant: Merchant, payment_id):
    payment = PaymentTransaction.objects.get(pk=payment_id, merchant=merchant)
    # Get all previously rejected candidate IDs for this payment
    rejected_logs = ReconciliationAuditLog.objects.filter(
        record__payment=payment,
        action__in=['MANUAL_REJECTED', 'PRIOR_CANDIDATE_REJECTED']
    ).values_list('notes', flat=True)

    rejected_ids = set()
    for note in rejected_logs:
        if "Rejected candidate invoice " in note:
            cand_id = note.split("Rejected candidate invoice ")[-1].strip()
            rejected_ids.add(cand_id)

    candidates = ReconciliationEngine.get_candidates(merchant, payment, rejected_ids)

    scored_candidates = []
    for candidate in candidates:
        score, signals = ReconciliationEngine.score_candidate(candidate, payment)
        scored_candidates.append({
            'candidate': candidate,
            'score': score,
            'signals': signals
        })

    scored_candidates.sort(key=lambda x: x['score'], reverse=True)

    best = scored_candidates[0] if scored_candidates else None
    best_score = best['score'] if best else 0
    best_signals = best['signals'] if best else {}
    best_candidate = best['candidate'] if best else None
    rejected_history_notes = []

    # Lock needed reconciliation rows in primary-key order, then invoice, then payment.
    record_ids = set(ReconciliationRecord.objects.filter(
        merchant=merchant, payment_id=payment.pk
    ).values_list('pk', flat=True))
    if best_score >= 90 and best_candidate:
        record_ids.update(ReconciliationRecord.objects.filter(
            merchant=merchant, invoice_id=best_candidate.pk
        ).values_list('pk', flat=True))
    locked_records = list(
        ReconciliationRecord.objects.select_for_update()
        .filter(pk__in=record_ids)
        .order_by('pk')
    )
    existing_record = next(
        (item for item in locked_records if item.payment_id == payment.pk),
        None,
    )
    if existing_record and existing_record.status == ReconciliationStatus.REJECTED:
        # Retain a rejected decision unless an alternative candidate is now
        # eligible. A new record can then be created without deleting history.
        if best_score < 60 or not best_candidate:
            return existing_record
        rejected_history_notes = list(ReconciliationAuditLog.objects.filter(
            record=existing_record,
            action__in=['MANUAL_REJECTED', 'PRIOR_CANDIDATE_REJECTED'],
        ).values_list('notes', flat=True))
        existing_record.payment = None
        existing_record.save(update_fields=['payment', 'updated_at'])
        existing_record = None
    if best_score >= 90 and best_candidate:
        best_candidate = Invoice.objects.select_for_update().get(
            pk=best_candidate.pk, merchant=merchant
        )
    payment = PaymentTransaction.objects.select_for_update().get(
        pk=payment.pk, merchant=merchant
    )
    if payment.status != PaymentTransactionStatus.SUCCESS or payment.invoice_id is not None:
        return existing_record

    # Calculate score gap for explainability
    if len(scored_candidates) > 1:
        best_signals['score_gap'] = best_score - scored_candidates[1]['score']
    else:
        best_signals['score_gap'] = None

    alternatives = []
    alternative_candidates = [c['candidate'] for c in scored_candidates[1:4]]
    alternative_balances = calculate_invoice_balances(alternative_candidates)
    for c in scored_candidates[1:4]:
        inv = c['candidate']
        outst = alternative_balances[inv.pk]['outstanding']
        alternatives.append({
            'invoice_id': str(inv.id),
            'invoice_number': inv.invoice_number,
            'customer_name': inv.customer.name if inv.customer else None,
            'amount': float(inv.total_amount),
            'outstanding_amount': float(outst),
            'score': c['score'],
            'signals': c['signals']
        })

    def _flatten_signals(sigs):
        return "\n".join([f"• {v['explanation']}" for k, v in sigs.items() if isinstance(v, dict) and v.get('explanation')])

    if best_score >= 90:
        # AUTO_MATCH: use the same locked, capped application operation as
        # direct ingestion and manual confirmation.
        payment = apply_payment_to_invoice(payment, best_candidate)

        # Recalculate invoice state with this new payment included
        state = calculate_invoice_payment_state(best_candidate)
        if state['match_type'] in [MatchType.EXACT_MATCH, MatchType.OVERPAYMENT]:
            if best_candidate.status in [InvoiceStatus.ISSUED, InvoiceStatus.OVERDUE]:
                best_candidate.status = InvoiceStatus.PAID
                best_candidate.save(update_fields=['status', 'updated_at'])

        # Phase 15: Create Refund Obligation for Overpayments
        ensure_overpayment_refund(
            payment,
            best_candidate,
            'Customer overpayment (Auto-Matched)',
        )

        # Clean up any existing unmatched record for this payment before replacing it
        prior_payment_record = ReconciliationRecord.objects.filter(payment=payment).first()
        if prior_payment_record:
            # Preserve its audit-log history instead of cascading deletion.
            prior_payment_record.payment = None
            prior_payment_record.save(update_fields=['payment', 'updated_at'])

        record, created = ReconciliationRecord.objects.update_or_create(
            merchant=merchant,
            invoice=best_candidate,
            defaults={
                'match_type': state['match_type'],
                'status': ReconciliationStatus.AUTO_MATCHED,
                'payment': payment,
                'expected_amount': state['expected'],
                'received_amount': state['total_received'],
                'difference_amount': state['difference'],
                'confidence_score': best_score,
                'matching_reason': _flatten_signals(best_signals),
                'match_signals': best_signals,
                'alternative_candidates': alternatives,
                'matched_at': timezone.now(),
                'candidate_invoice': best_candidate
            }
        )

        if created:
            ReconciliationAuditLog.objects.create(
                record=record,
                action='SYSTEM_SCANNED',
                new_status=ReconciliationStatus.AUTO_MATCHED,
                notes='Auto-matched by Intelligent Reconciliation Engine.'
            )

            # Notifications for auto-matched items
            if best_candidate.status == InvoiceStatus.PAID and state['match_type'] == MatchType.EXACT_MATCH:
                create_notification(
                    merchant=merchant,
                    notification_type=NotificationType.INVOICE_PAID,
                    title="Invoice Paid",
                    message=f"{best_candidate.invoice_number} has been fully paid (Auto-Matched).",
                    related_invoice=best_candidate,
                    related_reconciliation=record,
                    idempotency_key=f"PAID_AUTO_{best_candidate.id}_{record.id}"
                )
            elif state['match_type'] == MatchType.PARTIAL_MATCH:
                create_notification(
                    merchant=merchant,
                    notification_type=NotificationType.PARTIAL_PAYMENT,
                    title="Partial Payment Received",
                    message=f"₹{state['net_applied']:,.2f} applied to {best_candidate.invoice_number}. ₹{state['outstanding']:,.2f} remains outstanding.",
                    related_invoice=best_candidate,
                    related_reconciliation=record,
                    idempotency_key=f"PARTIAL_AUTO_{record.id}_{state['net_applied']}"
                )

        return record

    elif best_score >= 60:
        match_type = MatchType.POSSIBLE_MATCH
        status = ReconciliationStatus.PENDING_REVIEW
        reason = _flatten_signals(best_signals)
        candidate_inv = best_candidate
    else:
        match_type = MatchType.UNMATCHED_PAYMENT
        status = ReconciliationStatus.UNMATCHED
        reason = 'No suitable invoice candidate found'
        if best_score > 0 and best_signals:
            reason += f". Best candidate scored {best_score}:\n" + _flatten_signals(best_signals)
        candidate_inv = best_candidate # Show the best candidate even if score is low so user can review it

    # Calculate expected difference if we have a candidate invoice
    if candidate_inv:
        state = calculate_invoice_payment_state(candidate_inv)
        expected_amt = state['expected']
        proj_received = state['total_received'] + payment.amount
        diff_amt = proj_received - expected_amt
    else:
        expected_amt = Decimal('0.00')
        proj_received = payment.amount
        diff_amt = payment.amount

    # For unmatched payments, we use the payment as the unique identifier
    record, created = ReconciliationRecord.objects.update_or_create(
        merchant=merchant,
        payment=payment,
        defaults={
            'match_type': match_type,
            'status': status,
            'expected_amount': expected_amt,
            'received_amount': proj_received,
            'difference_amount': diff_amt,
            'confidence_score': best_score,
            'matching_reason': reason,
            'match_signals': best_signals,
            'alternative_candidates': alternatives,
            'matched_at': timezone.now() if status == ReconciliationStatus.AUTO_MATCHED else None,
            'candidate_invoice': candidate_inv
        }
    )
    if created:
        ReconciliationAuditLog.objects.create(
            record=record,
            action='SYSTEM_SCANNED',
            new_status=status,
            notes="Scanned by Intelligent Reconciliation Engine."
        )
        for notes in rejected_history_notes:
            ReconciliationAuditLog.objects.create(
                record=record,
                action='PRIOR_CANDIDATE_REJECTED',
                old_status=ReconciliationStatus.REJECTED,
                new_status=ReconciliationStatus.REJECTED,
                notes=notes,
            )

        # Phase 14: Emit Notification for Unmatched/Pending Review
        if status in [ReconciliationStatus.PENDING_REVIEW, ReconciliationStatus.UNMATCHED]:
            create_notification(
                merchant=merchant,
                notification_type=NotificationType.RECONCILIATION_REVIEW,
                title="Reconciliation Review Required",
                message=f"Payment {payment.transaction_reference} requires review.",
                related_invoice=candidate_inv,
                related_reconciliation=record,
                idempotency_key=f"REVIEW_{record.id}_{status}"
            )
    return record


@transaction.atomic
def _confirm_match_transaction(record_id: uuid.UUID, merchant: Merchant, user, target_invoice_id: str = None) -> ReconciliationRecord:
    # Lock the reconciliation record
    record = ReconciliationRecord.objects.select_for_update().get(id=record_id, merchant=merchant)
    
    if record.match_type not in [MatchType.POSSIBLE_MATCH, MatchType.PARTIAL_MATCH, MatchType.OVERPAYMENT, MatchType.UNMATCHED_PAYMENT]:
        raise ValueError("Only POSSIBLE_MATCH, PARTIAL_MATCH, OVERPAYMENT, or UNMATCHED_PAYMENT records can be confirmed.")
        
    if record.status not in [ReconciliationStatus.PENDING_REVIEW, ReconciliationStatus.UNMATCHED]:
        raise ValueError("Record must be pending review or unmatched.")
        
    if target_invoice_id:
        try:
            target_invoice = Invoice.objects.select_for_update().get(id=target_invoice_id, merchant=merchant)
        except Invoice.DoesNotExist:
            raise ValueError("Target invoice not found or doesn't belong to this merchant.")
            
            
        # Swap candidates in alternative_candidates JSON
        if record.candidate_invoice_id and record.candidate_invoice_id != target_invoice.id:
            alts = record.alternative_candidates or []
            # Find the target invoice in the alternatives
            target_alt = next((a for a in alts if a.get('invoice_id') == str(target_invoice.id)), None)
            
            # Remove target invoice from alternatives
            alts = [a for a in alts if a.get('invoice_id') != str(target_invoice.id)]
            
            # Create a mock alternative representation for the old primary candidate
            # We preserve its old score from the engine.
            from reconciliation.engine import ReconciliationEngine
            old_score, old_signals = ReconciliationEngine.score_candidate(record.candidate_invoice, record.payment)
            alts.insert(0, {
                'invoice_id': str(record.candidate_invoice.id),
                'invoice_number': record.candidate_invoice.invoice_number,
                'customer_name': record.candidate_invoice.customer.name if record.candidate_invoice.customer else None,
                'amount': float(record.candidate_invoice.total_amount),
                'outstanding_amount': float(record.expected_amount),
                'score': old_score,
                'signals': old_signals
            })
            record.alternative_candidates = alts
            
            # Update best_signals score_gap if we can
            if target_alt:
                new_signals = target_alt.get('signals', {})
                new_signals['score_gap'] = target_alt.get('score', 0) - old_score
                record.match_signals = new_signals
                record.confidence_score = target_alt.get('score', 0)
                
        record.candidate_invoice = target_invoice
        record.save(update_fields=['candidate_invoice', 'alternative_candidates', 'match_signals', 'confidence_score'])
        
    if record.match_type in [MatchType.POSSIBLE_MATCH, MatchType.UNMATCHED_PAYMENT]:
        if not record.candidate_invoice_id:
            raise ValueError("No candidate invoice available to confirm.")
            
        # Keep the financial lock order consistent with ingestion and
        # reconciliation: invoice first, then payment.
        invoice = Invoice.objects.select_for_update().get(id=record.candidate_invoice_id, merchant=merchant)
        payment = PaymentTransaction.objects.select_for_update().get(id=record.payment_id, merchant=merchant)
        
        if payment.invoice is not None:
            raise ValueError("Payment is already matched to an invoice.")
            
        payment = apply_payment_to_invoice(payment, invoice)
        invoice_id = invoice.id
        
        ensure_overpayment_refund(
            payment,
            invoice,
            'Customer overpayment (Manual Confirmation)',
        )

    else:
        invoice_id = record.invoice_id or record.candidate_invoice_id
    
    # Update the record itself to act as a historical log
    old_status = record.status
    record.status = ReconciliationStatus.CONFIRMED
    record.save(update_fields=['status', 'updated_at'])
    
    # Create audit log
    ReconciliationAuditLog.objects.create(
        record=record,
        action='MANUAL_CONFIRMED',
        old_status=old_status,
        new_status=ReconciliationStatus.CONFIRMED,
        created_by=user,
        notes=f"Confirmed match with Invoice {invoice_id}"
    )
    
    # Phase 14: Emit Notification
    create_notification(
        merchant=merchant,
        notification_type=NotificationType.RECONCILIATION_CONFIRMED,
        title="Reconciliation Confirmed",
        message=f"Reconciliation confirmed for {record.candidate_invoice.invoice_number if record.candidate_invoice else 'an invoice'}.",
        related_invoice=record.candidate_invoice,
        related_reconciliation=record,
        idempotency_key=f"CONFIRM_{record.id}_{timezone.now().timestamp()}"
    )
    
    return record


def confirm_match(record_id: uuid.UUID, merchant: Merchant, user, target_invoice_id: str = None) -> ReconciliationRecord:
    """Confirm atomically, then refresh authoritative invoice reconciliation."""
    record = _confirm_match_transaction(record_id, merchant, user, target_invoice_id)
    # The inner atomic block has released its row locks before the merchant scan
    # obtains reconciliation/invoice/payment locks of its own.
    run_reconciliation_for_merchant(merchant)
    return record

@transaction.atomic
def reject_match(record_id: uuid.UUID, merchant: Merchant, user) -> ReconciliationRecord:
    record = ReconciliationRecord.objects.select_for_update().get(id=record_id, merchant=merchant)
    
    if record.match_type not in [MatchType.POSSIBLE_MATCH, MatchType.PARTIAL_MATCH, MatchType.OVERPAYMENT, MatchType.UNMATCHED_PAYMENT]:
        raise ValueError("Only POSSIBLE_MATCH, PARTIAL_MATCH, OVERPAYMENT, or UNMATCHED_PAYMENT records can be rejected.")
        
    if record.status not in [ReconciliationStatus.PENDING_REVIEW, ReconciliationStatus.UNMATCHED]:
        raise ValueError("Record is not pending review or unmatched.")
        
    old_status = record.status
    record.status = ReconciliationStatus.REJECTED
    record.save(update_fields=['status', 'updated_at'])
    
    if record.match_type in [MatchType.PARTIAL_MATCH, MatchType.OVERPAYMENT] and record.payment_id:
        invoice = Invoice.objects.select_for_update().get(id=record.invoice_id, merchant=merchant)
        payment = PaymentTransaction.objects.select_for_update().get(id=record.payment_id)
        if payment.invoice_id == invoice.id:
            payment.invoice = None
            payment.applied_amount = Decimal('0.00')
            payment.save(update_fields=['invoice', 'applied_amount', 'updated_at'])
            
            # Recalculate invoice status
            state = calculate_invoice_payment_state(invoice)
            if invoice.status not in (InvoiceStatus.DRAFT, InvoiceStatus.CANCELLED):
                if state['match_type'] in [MatchType.EXACT_MATCH, MatchType.OVERPAYMENT]:
                    invoice.status = InvoiceStatus.PAID
                else:
                    invoice.status = InvoiceStatus.ISSUED
                invoice.save(update_fields=['status', 'updated_at'])
    
    invoice_id = record.candidate_invoice_id or record.invoice_id
    
    ReconciliationAuditLog.objects.create(
        record=record,
        action='MANUAL_REJECTED',
        old_status=old_status,
        new_status=ReconciliationStatus.REJECTED,
        created_by=user,
        notes=f"Rejected candidate invoice {invoice_id if invoice_id else 'Unknown'}"
    )
    
    # Phase 14: Emit Notification
    inv_number = record.candidate_invoice.invoice_number if record.candidate_invoice else 'an invoice'
    create_notification(
        merchant=merchant,
        notification_type=NotificationType.RECONCILIATION_REJECTED,
        title="Reconciliation Rejected",
        message=f"Reconciliation for {inv_number} was rejected.",
        related_invoice=record.candidate_invoice,
        related_reconciliation=record,
        idempotency_key=f"REJECT_{record.id}_{timezone.now().timestamp()}"
    )
    
    # The payment remains unmatched. 
    # Because its status is now REJECTED, run_reconciliation_for_merchant will skip this candidate in the future.
    return record

def get_reconciliation_summary(merchant: Merchant) -> dict:
    invoices = list(Invoice.objects.filter(merchant=merchant))

    total_invoices = len(invoices)
    billable_invoices = [
        invoice for invoice in invoices
        if invoice.status not in (InvoiceStatus.DRAFT, InvoiceStatus.CANCELLED)
    ]
    expected_sum = sum((invoice.total_amount for invoice in billable_invoices), Decimal('0.00'))
    balances = calculate_invoice_balances(invoices)
    
    merchant_balance = calculate_merchant_financials(merchant, invoices)
    
    records = ReconciliationRecord.objects.filter(merchant=merchant)
    
    unpaid = records.filter(match_type=MatchType.UNPAID_INVOICE).count()
    partial = records.filter(match_type=MatchType.PARTIAL_MATCH).count()
    matched = records.filter(match_type=MatchType.EXACT_MATCH).count()
    overpaid = records.filter(match_type=MatchType.OVERPAYMENT).count()
    unmatched_payments = records.filter(match_type__in=[MatchType.UNMATCHED_PAYMENT, MatchType.POSSIBLE_MATCH]).count()
    
    return {
        'total_invoices': total_invoices,
        'unpaid_invoices': unpaid,
        'partially_paid_invoices': partial,
        'matched_invoices': matched,
        'overpaid_invoices': overpaid,
        'unmatched_payments': unmatched_payments,
        'total_expected': str(expected_sum),
        'total_received': str(merchant_balance['gross_received']),
        'total_applied': str(merchant_balance['applied_amount']),
        'total_net_applied': str(merchant_balance['net_applied']),
        'total_unapplied': str(merchant_balance['unapplied_amount']),
        'total_refunded': str(merchant_balance['successful_refunds']),
        'pending_refund_due': str(merchant_balance['pending_refund_due']),
        'total_outstanding': str(merchant_balance['outstanding']),
        'total_overpaid': str(merchant_balance['overpayment'])
    }
