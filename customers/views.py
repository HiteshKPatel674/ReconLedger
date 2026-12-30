from rest_framework import generics, permissions, status, filters
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from .models import Merchant, Customer
from .serializers import MerchantSerializer, CustomerSerializer, CustomerDetailSerializer
from .services import get_merchant_for_user

class MerchantProfileView(generics.RetrieveUpdateAPIView):
    serializer_class = MerchantSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_object(self):
        merchant = get_merchant_for_user(self.request.user, auto_create=False)
        if not merchant:
            # For phase 2, if they don't have a merchant profile, let's create a 404
            # They could also theoretically POST here to create one, but let's stick to simple
            raise permissions.exceptions.NotFound("Merchant profile not found")
        return merchant

class CustomerListCreateView(generics.ListCreateAPIView):
    serializer_class = CustomerSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['name', 'email', 'phone_number']
    ordering_fields = ['name', 'created_at']

    def get_queryset(self):
        merchant = get_merchant_for_user(self.request.user)
        if not merchant:
            return Customer.objects.none()
        
        qs = Customer.objects.filter(merchant=merchant)
        payment_status = self.request.query_params.get('payment_status')

        if payment_status == 'pending':
            from payments.balances import calculate_customer_financials_bulk

            customers = list(qs)
            financials = calculate_customer_financials_bulk(customers)
            return [
                customer for customer in customers
                if financials[customer.pk]['outstanding_amount'] > 0
            ]

        return qs

    def perform_create(self, serializer):
        merchant = get_merchant_for_user(self.request.user)
        if not merchant:
            raise permissions.exceptions.PermissionDenied("You must have a merchant profile to create customers.")
        serializer.save(merchant=merchant)

    def get_serializer_context(self):
        context = super().get_serializer_context()
        if self.request.user.is_authenticated:
            context['merchant'] = get_merchant_for_user(self.request.user)
        return context

class CustomerDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = CustomerDetailSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        merchant = get_merchant_for_user(self.request.user)
        if not merchant:
            return Customer.objects.none()
        return Customer.objects.filter(merchant=merchant).prefetch_related(
            'invoices',
            'invoices__reconciliation_record'
        )


class CustomerFinancialsView(generics.GenericAPIView):
    """Merchant-scoped customer portfolio summaries backed by canonical balances."""
    permission_classes = [permissions.IsAuthenticated]
    pagination_class = PageNumberPagination

    def get(self, request):
        from django.db.models import Q, Max
        from invoices.models import Invoice, InvoiceStatus
        from payments.models import PaymentTransaction, PaymentTransactionStatus
        from payments.balances import calculate_customer_financials_bulk, calculate_invoice_balances

        merchant = get_merchant_for_user(request.user)
        if not merchant:
            return Response({"detail": "Merchant profile required."}, status=status.HTTP_403_FORBIDDEN)
        customers = list(Customer.objects.filter(merchant=merchant, is_active=True))
        financials = calculate_customer_financials_bulk(customers)
        invoice_rows = list(Invoice.objects.filter(merchant=merchant, customer__in=customers).select_related('customer'))
        invoice_balances = calculate_invoice_balances(invoice_rows)
        grouped = {customer.pk: [] for customer in customers}
        for invoice in invoice_rows:
            if invoice.customer_id in grouped:
                grouped[invoice.customer_id].append((invoice, invoice_balances[invoice.pk]))
        from decimal import Decimal
        from django.db.models.functions import Coalesce
        latest = dict(PaymentTransaction.objects.filter(
            merchant=merchant, status__in=(PaymentTransactionStatus.SUCCESS, PaymentTransactionStatus.REFUNDED),
        ).filter(Q(customer__isnull=False) | Q(invoice__customer__isnull=False)).annotate(
            financial_customer_id=Coalesce('invoice__customer_id', 'customer_id')
        ).values('financial_customer_id').annotate(
            last_payment=Max('payment_timestamp')
        ).values_list('financial_customer_id', 'last_payment'))
        all_rows = []
        for customer in customers:
            summary = financials[customer.pk]
            customer_invoices = grouped[customer.pk]
            eligible = [(invoice, balance) for invoice, balance in customer_invoices if invoice.status not in (InvoiceStatus.DRAFT, InvoiceStatus.CANCELLED)]
            unpaid_count = sum(1 for _, balance in eligible if balance['outstanding'] > 0 and balance['net_applied'] == 0)
            partial_count = sum(1 for _, balance in eligible if balance['net_applied'] > 0 and balance['outstanding'] > 0)
            paid_count = sum(1 for _, balance in eligible if balance['outstanding'] == 0)
            if not eligible:
                customer_fin_status = 'NO_INVOICES'
            elif summary['outstanding_amount'] == 0:
                customer_fin_status = 'PAID'
            elif summary['net_applied'] > 0:
                customer_fin_status = 'PARTIALLY_PAID'
            else:
                customer_fin_status = 'UNPAID'
            all_rows.append({
                'id': str(customer.pk),
                'name': customer.name,
                'email': customer.email,
                'phone_number': customer.phone_number,
                'total_invoiced': summary['total_invoiced'],
                'total_received': summary['total_received'],
                'net_applied': summary['net_applied'],
                'unapplied_amount': summary['unapplied_amount'],
                'outstanding_amount': summary['outstanding_amount'],
                'invoice_count': len(eligible),
                'total_invoice_count': len(customer_invoices),
                'unpaid_invoice_count': unpaid_count,
                'partially_paid_invoice_count': partial_count,
                'paid_invoice_count': paid_count,
                'last_payment_at': latest.get(customer.pk),
                'financial_status': customer_fin_status,
                'payment_status': summary['payment_status'],
            })

        zero = Decimal('0.00')
        overview = {
            'total_invoiced': sum((row['total_invoiced'] for row in all_rows), zero),
            'total_received': sum((row['total_received'] for row in all_rows), zero),
            'total_net_applied': sum((row['net_applied'] for row in all_rows), zero),
            'total_outstanding': sum((row['outstanding_amount'] for row in all_rows), zero),
            'customers_with_outstanding': sum(1 for row in all_rows if row['outstanding_amount'] > 0),
            'unpaid_invoices': sum(row['unpaid_invoice_count'] for row in all_rows),
            'partially_paid_invoices': sum(row['partially_paid_invoice_count'] for row in all_rows),
            'fully_paid_invoices': sum(row['paid_invoice_count'] for row in all_rows),
        }

        rows = list(all_rows)
        status_filter = request.query_params.get('status')
        if status_filter == 'outstanding':
            rows = [row for row in rows if row['outstanding_amount'] > 0]
        elif status_filter == 'paid':
            rows = [row for row in rows if row['financial_status'] == 'PAID']
        elif status_filter == 'partially_paid':
            rows = [row for row in rows if row['financial_status'] == 'PARTIALLY_PAID']
        elif status_filter == 'unpaid':
            rows = [row for row in rows if row['financial_status'] == 'UNPAID']
        search = request.query_params.get('search', '').strip().casefold()
        if search:
            rows = [row for row in rows if search in row['name'].casefold() or search in row['email'].casefold() or search in row['phone_number'].casefold()]
        raw_ordering = request.query_params.get('ordering', 'name')
        reverse = raw_ordering.startswith('-')
        ordering = raw_ordering.lstrip('-')
        allowed_ordering = {'name', 'total_invoiced', 'total_received', 'net_applied', 'outstanding_amount', 'invoice_count', 'last_payment_at'}
        if ordering not in allowed_ordering:
            ordering = 'name'
            reverse = False
        present_rows = [row for row in rows if row[ordering] is not None]
        missing_rows = [row for row in rows if row[ordering] is None]
        if ordering == 'name':
            present_rows.sort(key=lambda row: row['name'].casefold(), reverse=reverse)
        else:
            present_rows.sort(key=lambda row: row[ordering], reverse=reverse)
        rows = present_rows + missing_rows

        paginator = self.pagination_class()
        page = paginator.paginate_queryset(rows, request, view=self)
        response = paginator.get_paginated_response(page)
        response.data['overview'] = overview
        return response
