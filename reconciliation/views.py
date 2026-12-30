from rest_framework import generics, permissions, status, filters
from rest_framework.response import Response
from rest_framework.views import APIView
from django.shortcuts import get_object_or_404
from .models import ReconciliationRecord, MatchType, ReconciliationAuditLog, ReconciliationStatus
from .serializers import ReconciliationRecordSerializer, ReconciliationSummarySerializer, ReconciliationAuditLogSerializer
from .services import run_reconciliation_for_merchant, get_reconciliation_summary, confirm_match, reject_match
from .tasks import run_reconciliation_task
from customers.services import get_merchant_for_user
from payments.balances import calculate_invoice_balances


class ReconciliationBalanceListMixin:
    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset()).select_related(
            'invoice', 'payment', 'payment__invoice', 'payment__refund_obligation', 'candidate_invoice'
        ).prefetch_related('invoice__transactions__refund_obligation', 'invoice__refunds')
        page = self.paginate_queryset(queryset)
        records = list(page if page is not None else queryset)
        invoices = {
            invoice.pk: invoice
            for record in records
            for invoice in (record.invoice, record.candidate_invoice, getattr(record.payment, 'invoice', None))
            if invoice is not None
        }
        context = self.get_serializer_context()
        context['invoice_balances'] = calculate_invoice_balances(invoices.values())
        serializer = self.get_serializer(records, many=True, context=context)
        if page is not None:
            return self.get_paginated_response(serializer.data)
        return Response(serializer.data)


class ReconciliationRecordListView(ReconciliationBalanceListMixin, generics.ListAPIView):
    serializer_class = ReconciliationRecordSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [filters.OrderingFilter]
    ordering_fields = ['created_at', 'confidence_score']

    def get_queryset(self):
        merchant = get_merchant_for_user(self.request.user)
        if not merchant:
            return ReconciliationRecord.objects.none()
            
        queryset = ReconciliationRecord.objects.filter(merchant=merchant)
        
        match_type = self.request.query_params.get('match_type')
        if match_type:
            queryset = queryset.filter(match_type=match_type)
            
        rec_status = self.request.query_params.get('status')
        if rec_status:
            queryset = queryset.filter(status=rec_status)
            
        candidate_invoice = self.request.query_params.get('candidate_invoice')
        if candidate_invoice:
            queryset = queryset.filter(candidate_invoice_id=candidate_invoice)
            
        return queryset

class ReconciliationRecordDetailView(generics.RetrieveAPIView):
    serializer_class = ReconciliationRecordSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_object(self):
        merchant = get_merchant_for_user(self.request.user)
        queryset = ReconciliationRecord.objects.select_related('invoice', 'payment', 'candidate_invoice')
        return get_object_or_404(queryset, pk=self.kwargs['pk'], merchant=merchant)

class RunReconciliationView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        merchant = get_merchant_for_user(request.user)
        if not merchant:
            return Response({"detail": "Merchant profile required."}, status=status.HTTP_403_FORBIDDEN)
            
        # Optional param to run synchronously for testing, otherwise use Celery
        sync_run = request.query_params.get('sync', 'false').lower() == 'true'
        
        if sync_run:
            results = run_reconciliation_for_merchant(merchant)
            return Response({
                "detail": "Reconciliation completed successfully.",
                "records_processed": len(results)
            }, status=status.HTTP_200_OK)
        else:
            task = run_reconciliation_task.delay(merchant.id)
            return Response({
                "detail": "Reconciliation task queued.",
                "task_id": task.id
            }, status=status.HTTP_202_ACCEPTED)

class ReconciliationSummaryView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        merchant = get_merchant_for_user(request.user)
        if not merchant:
            return Response({"detail": "Merchant profile required."}, status=status.HTTP_403_FORBIDDEN)
            
        summary = get_reconciliation_summary(merchant)
        serializer = ReconciliationSummarySerializer(data=summary)
        serializer.is_valid()
        return Response(serializer.validated_data)

class UnmatchedPaymentsView(ReconciliationBalanceListMixin, generics.ListAPIView):
    serializer_class = ReconciliationRecordSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        merchant = get_merchant_for_user(self.request.user)
        if not merchant:
            return ReconciliationRecord.objects.none()
        return ReconciliationRecord.objects.filter(merchant=merchant, match_type=MatchType.UNMATCHED_PAYMENT)

class UnpaidInvoicesView(ReconciliationBalanceListMixin, generics.ListAPIView):
    serializer_class = ReconciliationRecordSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        merchant = get_merchant_for_user(self.request.user)
        if not merchant:
            return ReconciliationRecord.objects.none()
        return ReconciliationRecord.objects.filter(merchant=merchant, match_type=MatchType.UNPAID_INVOICE)

class ConfirmMatchView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    
    def post(self, request, pk):
        merchant = get_merchant_for_user(request.user)
        if not merchant:
            return Response({"detail": "Merchant profile required."}, status=status.HTTP_403_FORBIDDEN)
            
        try:
            target_invoice_id = request.data.get('invoice_id')
            record = confirm_match(
                record_id=pk, 
                merchant=merchant, 
                user=request.user, 
                target_invoice_id=target_invoice_id
            )
            record.refresh_from_db()
            record = ReconciliationRecord.objects.select_related('invoice', 'payment', 'candidate_invoice').get(pk=record.pk)
            return Response(ReconciliationRecordSerializer(record).data, status=status.HTTP_200_OK)
        except ReconciliationRecord.DoesNotExist:
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)
        except ValueError as e:
            return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class RejectMatchView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    
    def post(self, request, pk):
        merchant = get_merchant_for_user(request.user)
        if not merchant:
            return Response({"detail": "Merchant profile required."}, status=status.HTTP_403_FORBIDDEN)
            
        try:
            record = reject_match(record_id=pk, merchant=merchant, user=request.user)
            record.refresh_from_db()
            record = ReconciliationRecord.objects.select_related('invoice', 'payment', 'candidate_invoice').get(pk=record.pk)
            return Response(ReconciliationRecordSerializer(record).data, status=status.HTTP_200_OK)
        except ReconciliationRecord.DoesNotExist:
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)
        except ValueError as e:
            return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class ReconciliationAuditLogListView(generics.ListAPIView):
    serializer_class = ReconciliationAuditLogSerializer
    permission_classes = [permissions.IsAuthenticated]
    
    def get_queryset(self):
        merchant = get_merchant_for_user(self.request.user)
        if not merchant:
            return ReconciliationAuditLog.objects.none()
            
        record_id = self.kwargs['pk']
        # Verify the record belongs to the merchant to ensure isolation
        record = get_object_or_404(ReconciliationRecord, pk=record_id, merchant=merchant)
        
        return ReconciliationAuditLog.objects.filter(record=record)

class ReconciliationHistoryListView(generics.ListAPIView):
    serializer_class = ReconciliationRecordSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [filters.OrderingFilter]
    ordering_fields = ['created_at', 'confidence_score', 'status']

    def get_queryset(self):
        merchant = get_merchant_for_user(self.request.user)
        if not merchant:
            return ReconciliationRecord.objects.none()
            
        queryset = ReconciliationRecord.objects.filter(
            merchant=merchant
        ).exclude(
            status=ReconciliationStatus.PENDING_REVIEW
        ).exclude(
            match_type=MatchType.UNPAID_INVOICE
        ).select_related('invoice', 'payment', 'candidate_invoice')
        
        return queryset
