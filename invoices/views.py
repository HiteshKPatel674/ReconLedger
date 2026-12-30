from rest_framework import generics, permissions, status, filters
from rest_framework.response import Response
from rest_framework.views import APIView
from django.shortcuts import get_object_or_404
from .models import Invoice
from .serializers import InvoiceSerializer, CreateInvoiceSerializer, UpdateInvoiceSerializer
from .services import create_invoice, update_invoice, issue_invoice, cancel_invoice, delete_invoice
from customers.services import get_merchant_for_user
from payments.balances import calculate_invoice_balances


class InvoiceBalanceListMixin:
    """Precompute balance values for a page instead of querying per invoice."""

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        invoices = list(page if page is not None else queryset)
        context = self.get_serializer_context()
        context['invoice_balances'] = calculate_invoice_balances(invoices)
        serializer = self.get_serializer(invoices, many=True, context=context)
        if page is not None:
            return self.get_paginated_response(serializer.data)
        return Response(serializer.data)


class InvoiceListCreateView(InvoiceBalanceListMixin, generics.ListAPIView):
    serializer_class = InvoiceSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['invoice_number', 'customer__name']
    ordering_fields = ['issue_date', 'created_at']

    def get_queryset(self):
        merchant = get_merchant_for_user(self.request.user)
        if not merchant:
            return Invoice.objects.none()
            
        queryset = Invoice.objects.filter(merchant=merchant).select_related('customer', 'reconciliation_record').prefetch_related('items')
        status_param = self.request.query_params.get('status')
        if status_param:
            queryset = queryset.filter(status=status_param)
            
        customer_id = self.request.query_params.get('customer')
        if customer_id:
            queryset = queryset.filter(customer_id=customer_id)
            
        return queryset

    def post(self, request, *args, **kwargs):
        merchant = get_merchant_for_user(request.user)
        if not merchant:
            return Response({"detail": "Merchant profile required."}, status=status.HTTP_403_FORBIDDEN)
            
        serializer = CreateInvoiceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        try:
            invoice = create_invoice(
                merchant=merchant,
                customer=serializer.validated_data['customer'],
                invoice_data=serializer.validated_data,
                items_data=serializer.validated_data['items'],
                status='DRAFT' if serializer.validated_data.get('save_as_draft', False) else 'ISSUED',
            )
            return Response(InvoiceSerializer(invoice).data, status=status.HTTP_201_CREATED)
        except ValueError as e:
            return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class InvoiceDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get_object(self, pk):
        merchant = get_merchant_for_user(self.request.user)
        return get_object_or_404(Invoice, pk=pk, merchant=merchant)

    def get(self, request, pk):
        invoice = self.get_object(pk)
        return Response(InvoiceSerializer(invoice).data)

    def patch(self, request, pk):
        invoice = self.get_object(pk)
        serializer = UpdateInvoiceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            invoice = update_invoice(invoice, serializer.validated_data)
            return Response(InvoiceSerializer(invoice).data)
        except ValueError as e:
            return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, pk):
        invoice = self.get_object(pk)
        try:
            delete_invoice(invoice)
            return Response(status=status.HTTP_204_NO_CONTENT)
        except ValueError as e:
            return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class InvoiceIssueView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, pk):
        merchant = get_merchant_for_user(request.user)
        invoice = get_object_or_404(Invoice, pk=pk, merchant=merchant)
        try:
            invoice = issue_invoice(invoice)
            return Response(InvoiceSerializer(invoice).data)
        except ValueError as e:
            return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class InvoiceCancelView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, pk):
        merchant = get_merchant_for_user(request.user)
        invoice = get_object_or_404(Invoice, pk=pk, merchant=merchant)
        try:
            invoice = cancel_invoice(invoice)
            return Response(InvoiceSerializer(invoice).data)
        except ValueError as e:
            return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class CustomerInvoiceListView(InvoiceBalanceListMixin, generics.ListAPIView):
    serializer_class = InvoiceSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        merchant = get_merchant_for_user(self.request.user)
        if not merchant:
            return Invoice.objects.none()
        customer_id = self.kwargs['customer_id']
        return Invoice.objects.filter(merchant=merchant, customer_id=customer_id).select_related('customer', 'reconciliation_record').prefetch_related('items')
