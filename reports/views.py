from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from django.db.models import Sum, Count, Q, F, FloatField, Avg, Max
from django.db.models.functions import TruncDate, ExtractDay
from django.utils import timezone
from datetime import datetime, date
from decimal import Decimal
import csv
from django.http import HttpResponse

from invoices.models import Invoice, InvoiceStatus
from payments.models import PaymentTransaction, PaymentTransactionStatus
from payments.balances import (
    CAPTURED_STATUSES,
    calculate_customer_financials_bulk,
    calculate_invoice_balances,
)
from reconciliation.models import ReconciliationRecord, ReconciliationStatus
from customers.models import Customer
from customers.services import get_merchant_for_user
from .utils import get_date_range

def filter_by_date(queryset, date_field, start_date, end_date):
    if start_date:
        queryset = queryset.filter(**{f"{date_field}__date__gte": start_date})
    if end_date:
        queryset = queryset.filter(**{f"{date_field}__date__lte": end_date})
    return queryset

class ReportSummaryView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        merchant = get_merchant_for_user(request.user)
        if not merchant:
            return Response({"detail": "Merchant profile required."}, status=403)
        start_date, end_date = get_date_range(request)

        # Invoices
        invoices = Invoice.objects.filter(merchant=merchant)
        invoices = filter_by_date(invoices, 'created_at', start_date, end_date)
        invoice_list = list(invoices)
        invoice_balances = calculate_invoice_balances(invoice_list)

        invoice_stats = invoices.aggregate(
            total_invoiced=Sum('total_amount', filter=~Q(status__in=[InvoiceStatus.DRAFT, InvoiceStatus.CANCELLED])),
            count=Count('id'),
            paid_count=Count('id', filter=Q(status=InvoiceStatus.PAID)),
            pending_count=Count('id', filter=Q(status=InvoiceStatus.ISSUED)),
            draft_count=Count('id', filter=Q(status=InvoiceStatus.DRAFT)),
            cancelled_count=Count('id', filter=Q(status=InvoiceStatus.CANCELLED)),
            # Overdue is technically an ISSUED invoice where due_date < today
            overdue_count=Count('id', filter=Q(status=InvoiceStatus.ISSUED, due_date__lt=timezone.now().date())),
        )

        # Payments
        payments = PaymentTransaction.objects.filter(merchant=merchant)
        payments = filter_by_date(payments, 'created_at', start_date, end_date)

        payment_stats = payments.aggregate(
            total_received=Sum('amount', filter=Q(status__in=CAPTURED_STATUSES)),
            count=Count('id'),
            success_count=Count('id', filter=Q(status=PaymentTransactionStatus.SUCCESS)),
            failed_count=Count('id', filter=Q(status=PaymentTransactionStatus.FAILED)),
            pending_count=Count('id', filter=Q(status=PaymentTransactionStatus.PENDING)),
            avg_payment=Avg('amount', filter=Q(status=PaymentTransactionStatus.SUCCESS)),
            max_payment=Max('amount', filter=Q(status=PaymentTransactionStatus.SUCCESS)),
        )

        total_invoiced = invoice_stats['total_invoiced'] or Decimal('0.00')
        total_received = payment_stats['total_received'] or Decimal('0.00')
        billable_invoice_ids = {
            invoice.pk for invoice in invoice_list
            if invoice.status not in [InvoiceStatus.DRAFT, InvoiceStatus.CANCELLED]
        }
        total_pending = sum(
            (invoice_balances[invoice_id]['outstanding'] for invoice_id in billable_invoice_ids),
            Decimal('0.00'),
        )
        total_applied = sum(
            (invoice_balances[invoice_id]['applied_amount'] for invoice_id in billable_invoice_ids),
            Decimal('0.00'),
        )
        total_net_applied = sum(
            (invoice_balances[invoice_id]['net_applied'] for invoice_id in billable_invoice_ids),
            Decimal('0.00'),
        )
        total_refunded = sum(
            (invoice_balances[invoice_id]['successful_refunds'] for invoice_id in billable_invoice_ids),
            Decimal('0.00'),
        )
        total_unapplied = sum(
            (invoice_balances[invoice_id]['unapplied_amount'] for invoice_id in billable_invoice_ids),
            Decimal('0.00'),
        )
        total_overpayment = sum(
            (invoice_balances[invoice_id]['overpayment'] for invoice_id in billable_invoice_ids),
            Decimal('0.00'),
        )
        pending_refund_due = sum(
            (invoice_balances[invoice_id]['pending_refund_due'] for invoice_id in billable_invoice_ids),
            Decimal('0.00'),
        )

        # Reconciliations
        reconciliations = ReconciliationRecord.objects.filter(merchant=merchant)
        
        recon_stats = reconciliations.aggregate(
            review_count=Count('id', filter=Q(status=ReconciliationStatus.PENDING_REVIEW)),
            confirmed_count=Count('id', filter=Q(status=ReconciliationStatus.CONFIRMED)),
            rejected_count=Count('id', filter=Q(status=ReconciliationStatus.REJECTED)),
            exact_match_count=Count('id', filter=Q(match_type='EXACT_MATCH')),
            partial_match_count=Count('id', filter=Q(match_type='PARTIAL_MATCH')),
            possible_match_count=Count('id', filter=Q(match_type='POSSIBLE_MATCH')),
        )

        return Response({
            'financials': {
                'total_invoiced': total_invoiced,
                'total_received': total_received,
                'total_pending': total_pending,
                'total_applied': total_applied,
                'net_applied': total_net_applied,
                'total_unapplied': total_unapplied,
                'total_refunded': total_refunded,
                'total_overpayment': total_overpayment,
                'pending_refund_due': pending_refund_due,
            },
            'financial_semantics': {
                'window_start': start_date.isoformat() if start_date else None,
                'window_end': end_date.isoformat() if end_date else None,
                'total_received': 'Gross captured transaction amounts created within the selected window; refunds are not netted from this cash-receipt metric.',
                'total_invoiced': 'Face value of non-draft, non-cancelled invoices created within the selected window.',
                'balance_fields': 'Current as-of-request balances for non-draft, non-cancelled invoices created within the selected window; payments and refunds are lifetime inputs to those balances.',
                'total_unapplied': 'Unapplied portion on non-draft, non-cancelled invoices created within the selected window; unlinked captured payments without an invoice are excluded from this invoice-scoped metric (see Dashboard summary total_unapplied for portfolio-wide unapplied funds).',
                'pending_refund_due': 'Current pending or processing refund obligations for those invoices; not a completed cash outflow.',
            },
            'invoices': invoice_stats,
            'payments': payment_stats,
            'reconciliation': recon_stats
        })

class PaymentTrendView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        merchant = get_merchant_for_user(request.user)
        if not merchant:
            return Response([])
        start_date, end_date = get_date_range(request)

        payments = PaymentTransaction.objects.filter(
            merchant=merchant, 
            status__in=CAPTURED_STATUSES
        )
        payments = filter_by_date(payments, 'created_at', start_date, end_date)

        trend = payments.annotate(
            date=TruncDate('created_at')
        ).values('date').annotate(
            amount=Sum('amount')
        ).order_by('date')

        return Response(list(trend))

class TopCustomersView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        merchant = get_merchant_for_user(request.user)
        if not merchant:
            return Response([])
        
        # We don't typically date filter customer lifetime value, but we could.
        # The prompt says "Highest received amount" by default.
        customers = list(Customer.objects.filter(merchant=merchant))
        balances = calculate_customer_financials_bulk(customers)
        customers.sort(key=lambda customer: balances[customer.pk]['total_received'], reverse=True)

        results = []
        for c in customers[:5]:
            financials = balances[c.pk]
            results.append({
                'id': c.id,
                'name': c.name,
                'total_invoiced': financials['total_invoiced'],
                'total_received': financials['total_received'],
                'pending_amount': financials['outstanding_amount'],
                'total_applied': financials['total_applied'],
                'net_applied': financials['net_applied'],
                'unapplied_amount': financials['unapplied_amount'],
                'successful_refunds': financials['successful_refunds'],
                'pending_refund_due': financials['refund_due'],
                'overpayment_amount': financials['overpayment_amount'],
            })
            
        return Response(results)

class OverdueInvoicesView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        merchant = get_merchant_for_user(request.user)
        if not merchant:
            return Response([])
        
        today = timezone.now().date()
        invoices = Invoice.objects.filter(
            merchant=merchant,
            status=InvoiceStatus.ISSUED,
            due_date__lt=today
        ).select_related('customer')
        
        # Better: Annotate received amount
        invoice_list = list(invoices.order_by('due_date'))
        balances = calculate_invoice_balances(invoice_list)

        results = []
        for inv in invoice_list:
            balance = balances[inv.pk]
            received = balance['gross_received']
            pending = balance['outstanding']
            days_overdue = (today - inv.due_date).days
            results.append({
                'id': inv.id,
                'invoice_number': inv.invoice_number,
                'customer_name': inv.customer.name,
                'total_amount': inv.total_amount,
                'received': received,
                'pending': pending,
                'applied_amount': balance['applied_amount'],
                'net_applied': balance['net_applied'],
                'unapplied_amount': balance['unapplied_amount'],
                'successful_refunds': balance['successful_refunds'],
                'pending_refund_due': balance['pending_refund_due'],
                'overpayment': balance['overpayment'],
                'due_date': inv.due_date,
                'days_overdue': days_overdue
            })
            
        return Response(results)

class ExportReportView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = 'export'

    def get(self, request):
        merchant = get_merchant_for_user(request.user)
        if not merchant:
            return Response({"detail": "Merchant profile required."}, status=403)
        start_date, end_date = get_date_range(request)

        invoices = Invoice.objects.filter(
            merchant=merchant,
        ).exclude(status__in=[InvoiceStatus.DRAFT, InvoiceStatus.CANCELLED]).select_related('customer')
        invoices = filter_by_date(invoices, 'created_at', start_date, end_date)
        
        invoice_list = list(invoices.order_by('-created_at'))
        balances = calculate_invoice_balances(invoice_list)

        response = HttpResponse(
            content_type='text/csv',
            headers={'Content-Disposition': 'attachment; filename="merchant_report.csv"'},
        )

        writer = csv.writer(response)
        writer.writerow([
            'Invoice Number', 'Customer', 'Invoice Amount', 'Amount Received',
            'Pending Amount', 'Invoice Status', 'Due Date', 'Applied Amount',
            'Net Applied', 'Unapplied Amount', 'Successful Refunds',
            'Pending Refund Due', 'Overpayment'
        ])

        def sanitize_csv_field(value):
            if isinstance(value, str) and value.startswith(('=', '+', '-', '@', '\t', '\r')):
                return f"'{value}"
            return value

        for inv in invoice_list:
            balance = balances[inv.pk]
            received = balance['gross_received']
            pending = balance['outstanding']
            writer.writerow([
                sanitize_csv_field(inv.invoice_number),
                sanitize_csv_field(inv.customer.name),
                inv.total_amount,
                received,
                pending,
                inv.status,
                inv.due_date,
                balance['applied_amount'],
                balance['net_applied'],
                balance['unapplied_amount'],
                balance['successful_refunds'],
                balance['pending_refund_due'],
                balance['overpayment'],
            ])

        return response
