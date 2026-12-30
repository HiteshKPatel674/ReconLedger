from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from django.db.models import Sum
from django.shortcuts import get_object_or_404

from invoices.models import Invoice, InvoiceStatus
from payments.models import PaymentTransaction
from reconciliation.models import ReconciliationRecord, ReconciliationStatus
from ai_engine.services import MockReconciliationExplainer
from .serializers import ReviewQueueRecordSerializer
from reconciliation.priority import calculate_review_priority

from django.db.models.functions import TruncDate
from decimal import Decimal
import datetime


def _money(value):
    """Serialize dashboard money as exact two-decimal strings."""
    return f"{value or Decimal('0.00'):.2f}"

from customers.services import get_merchant_for_user
from payments.balances import (
    CAPTURED_STATUSES,
    calculate_customer_financials_bulk,
    calculate_invoice_balances,
    calculate_merchant_financials,
)

from django.utils import timezone

class DashboardSummaryView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        merchant = get_merchant_for_user(request.user)
        if not merchant:
            return Response({"detail": "Merchant profile required."}, status=403)
        today = timezone.localdate()

        invoices = Invoice.objects.filter(merchant=merchant)
        
        invoices_by_status = {
            'PAID': invoices.filter(status=InvoiceStatus.PAID).count(),
            'ISSUED': invoices.filter(status=InvoiceStatus.ISSUED).count(),
            'DRAFT': invoices.filter(status=InvoiceStatus.DRAFT).count(),
            'CANCELLED': invoices.filter(status=InvoiceStatus.CANCELLED).count(),
            'OVERDUE': invoices.filter(status=InvoiceStatus.ISSUED, due_date__lt=today).count(),
        }

        # Global outstanding calculations
        invoice_list = list(invoices.select_related('customer', 'reconciliation_record'))
        invoice_balances = calculate_invoice_balances(invoice_list)
        total_invoiced_agg = invoices.exclude(status__in=[InvoiceStatus.DRAFT, InvoiceStatus.CANCELLED]).aggregate(total=Sum('total_amount'))
        total_invoiced_val = total_invoiced_agg['total'] or Decimal('0.00')
        
        payments = PaymentTransaction.objects.filter(merchant=merchant)
        merchant_financials = calculate_merchant_financials(merchant, invoice_list)
        total_received_val = merchant_financials['gross_received']
        total_outstanding_val = merchant_financials['outstanding']

        records = ReconciliationRecord.objects.filter(merchant=merchant)
        pending_records = records.filter(status=ReconciliationStatus.PENDING_REVIEW)
        unmatched_payments = pending_records.filter(match_type='UNMATCHED_PAYMENT').count()
        possible_matches = pending_records.filter(match_type='POSSIBLE_MATCH').count()
        high_priority_count = sum(1 for r in pending_records if calculate_review_priority(r) == 'HIGH')

        # Customer outstanding list
        from customers.models import Customer
        customers = list(Customer.objects.filter(merchant=merchant))
        customer_financials = calculate_customer_financials_bulk(customers)

        total_outstanding_customers_count = 0
        total_outstanding_customers_amount = Decimal('0.00')

        outstanding_customers = []
        for c in customers:
            fin = customer_financials[c.pk]
            if fin['outstanding_amount'] > Decimal('0.00'):
                total_outstanding_customers_count += 1
                total_outstanding_customers_amount += fin['outstanding_amount']
                outstanding_customers.append({
                    'id': str(c.id),
                    'name': c.name,
                    'email': c.email,
                    'total_invoiced': _money(fin['total_invoiced']),
                    'total_received': _money(fin['total_received']),
                    'total_applied': _money(fin['total_applied']),
                    'net_applied': _money(fin['net_applied']),
                    'unapplied_amount': _money(fin['unapplied_amount']),
                    'successful_refunds': _money(fin['successful_refunds']),
                    'refunded_from_applied': _money(fin['refunded_from_applied']),
                    'refund_due': _money(fin['refund_due']),
                    'overpayment_amount': _money(fin['overpayment_amount']),
                    'outstanding_amount': _money(fin['outstanding_amount']),
                    'payment_status': fin['payment_status'],
                    '_sort_outstanding': fin['outstanding_amount'],
                })

        outstanding_customers.sort(key=lambda x: x['_sort_outstanding'], reverse=True)
        for item in outstanding_customers:
            item.pop('_sort_outstanding', None)
        outstanding_customers = outstanding_customers[:5]

        # Recent Payments
        recent_payments_qs = payments.select_related('invoice').order_by('-created_at')[:5]
        recent_payments = []
        for p in recent_payments_qs:
            recent_payments.append({
                'id': str(p.id),
                'transaction_reference': p.transaction_reference,
                'amount': _money(p.amount),
                'status': p.status,
                'invoice_number': p.invoice.invoice_number if p.invoice else None,
                'date': p.created_at.strftime('%d %b %Y')
            })

        # Recent Reconciliations
        recent_reconciliations_qs = records.select_related('candidate_invoice').order_by('-created_at')[:5]
        recent_reconciliations = []
        for r in recent_reconciliations_qs:
            recent_reconciliations.append({
                'id': str(r.id),
                'invoice_number': r.candidate_invoice.invoice_number if r.candidate_invoice else None,
                'match_type': r.match_type,
                'amount': _money(r.received_amount),
                'status': r.status,
                'date': r.created_at.strftime('%d %b %Y')
            })

        # Overdue Invoices
        overdue_invoices_qs = [
            inv for inv in invoice_list
            if inv.status == InvoiceStatus.ISSUED and inv.due_date and inv.due_date < today
        ]
        overdue_invoices_qs.sort(key=lambda inv: inv.due_date)
        overdue_invoices = []
        for inv in overdue_invoices_qs:
            inv_outstanding = invoice_balances[inv.pk]['outstanding']
            overdue_invoices.append({
                'id': str(inv.id),
                'invoice_number': inv.invoice_number,
                'customer_name': inv.customer.name,
                'amount': _money(inv.total_amount),
                'due_date': inv.due_date.strftime('%d %b %Y'),
                'outstanding': _money(inv_outstanding),
                'gross_received': _money(invoice_balances[inv.pk]['gross_received']),
                'applied_amount': _money(invoice_balances[inv.pk]['applied_amount']),
                'net_applied': _money(invoice_balances[inv.pk]['net_applied']),
                'unapplied_amount': _money(invoice_balances[inv.pk]['unapplied_amount']),
                'successful_refunds': _money(invoice_balances[inv.pk]['successful_refunds']),
                'refunded_from_applied': _money(invoice_balances[inv.pk]['refunded_from_applied']),
                'pending_refund_due': _money(invoice_balances[inv.pk]['pending_refund_due']),
                'overpayment': _money(invoice_balances[inv.pk]['overpayment']),
                'status': 'OVERDUE' # explicitly derived state
            })

        # 7-day Payment Trend
        seven_days_ago = today - datetime.timedelta(days=6)
        trend_data = payments.filter(status__in=CAPTURED_STATUSES).filter(
            created_at__date__gte=seven_days_ago
        ).annotate(
            date=TruncDate('created_at')
        ).values('date').annotate(
            total=Sum('amount')
        ).order_by('date')
        
        trend_dict = {item['date'].strftime('%Y-%m-%d'): _money(item['total']) for item in trend_data}
        payment_trend = []
        for i in range(7):
            d = (seven_days_ago + datetime.timedelta(days=i))
            d_str = d.strftime('%Y-%m-%d')
            payment_trend.append({
                'date': d.strftime('%d %b'),
                'received': trend_dict.get(d_str, '0.00')
            })

        # Canonical billable invoice payment-state counts (matches CustomerFinancials)
        billable_invoices = [
            inv for inv in invoice_list
            if inv.status not in (InvoiceStatus.DRAFT, InvoiceStatus.CANCELLED)
        ]
        unpaid_invoice_count = sum(
            1 for inv in billable_invoices
            if invoice_balances[inv.pk]['outstanding'] > Decimal('0.00')
            and invoice_balances[inv.pk]['net_applied'] == Decimal('0.00')
        )
        partially_paid_invoice_count = sum(
            1 for inv in billable_invoices
            if invoice_balances[inv.pk]['outstanding'] > Decimal('0.00')
            and invoice_balances[inv.pk]['net_applied'] > Decimal('0.00')
        )

        return Response({
            'total_invoiced_value': _money(total_invoiced_val),
            'total_received': _money(total_received_val),
            'total_outstanding': _money(total_outstanding_val),
            'total_applied': _money(merchant_financials['applied_amount']),
            'total_net_applied': _money(merchant_financials['net_applied']),
            'total_unapplied': _money(merchant_financials['unapplied_amount']),
            'total_refunded': _money(merchant_financials['successful_refunds']),
            'total_refund_due': _money(merchant_financials['pending_refund_due']),
            'total_overpayment': _money(merchant_financials['overpayment']),
            'review_required_count': pending_records.count(),
            'invoices_by_status': invoices_by_status,
            'outstanding_customers': outstanding_customers,
            'total_outstanding_customers_count': total_outstanding_customers_count,
            'total_outstanding_customers_amount': _money(total_outstanding_customers_amount),
            'recent_payments': recent_payments,
            'recent_reconciliations': recent_reconciliations,
            'overdue_invoices': overdue_invoices,
            'payment_trend': payment_trend,
            
            # Canonical counts
            'total_invoices': invoices.count(),
            'paid_invoices': invoices_by_status['PAID'],
            'unpaid_invoices': unpaid_invoice_count,
            'partially_paid_invoices': partially_paid_invoice_count,
            'unmatched_payments': unmatched_payments,
            'possible_matches_requiring_review': possible_matches,
            'high_priority_review_items': high_priority_count
        })

class ReviewItemsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        merchant = get_merchant_for_user(request.user)
        if not merchant:
            return Response([])
        records = ReconciliationRecord.objects.filter(
            merchant=merchant, status__in=[ReconciliationStatus.PENDING_REVIEW, ReconciliationStatus.UNMATCHED]
        ).select_related('candidate_invoice', 'payment', 'ai_explanation')
            
        match_type = request.query_params.get('match_type')
        if match_type and match_type != 'All':
            records = records.filter(match_type=match_type)
            
        payment_status = request.query_params.get('payment_status')
        if payment_status and payment_status != 'All':
            records = records.filter(payment__status=payment_status)
        
        serialized = ReviewQueueRecordSerializer(records, many=True).data
        
        priority = request.query_params.get('priority')
        if priority and priority != 'All':
            serialized = [item for item in serialized if item['review_priority'] == priority]
        
        priority_map = {'HIGH': 1, 'MEDIUM': 2, 'LOW': 3, 'NONE': 4}
        serialized.sort(key=lambda x: priority_map.get(x['review_priority'], 4))
        
        return Response(serialized)

class ExplanationView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, record_id):
        merchant = get_merchant_for_user(request.user)
        if not merchant:
            return Response({"detail": "Merchant profile required."}, status=403)
        record = get_object_or_404(ReconciliationRecord, id=record_id, merchant=merchant)
        
        explainer = MockReconciliationExplainer()
        explanation_obj = explainer.process_and_save(record)
        
        return Response({
            'explanation': explanation_obj.explanation
        })
