from rest_framework import generics, permissions, status, filters
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.parsers import MultiPartParser, FormParser
from django.shortcuts import get_object_or_404
from django.conf import settings
from datetime import date
from decimal import Decimal
from django.db import IntegrityError, transaction
from django.db.models import Q, Count, Sum, Max, Case, When, Value, DecimalField, F
from django.db.models.functions import Coalesce
from rest_framework.exceptions import NotFound, ValidationError
from invoices.models import Invoice
from .models import PaymentRequest, PaymentTransaction, StatementImportJob, Refund
from .serializers import (
    PaymentRequestSerializer, CreatePaymentRequestSerializer, 
    PaymentTransactionSerializer, MockSimulateSuccessSerializer,
    DevelopmentPaymentSimulateSerializer, StatementImportJobSerializer,
    RefundSerializer, RefundDetailSerializer, InvoiceCollectionSerializer,
)
from .adapters import HDFCStatementAdapter, SBIStatementAdapter, GenericStatementAdapter
from .import_service import BankStatementImportService
from .tasks import process_statement_import_job
import logging

logger = logging.getLogger(__name__)
from .services import (
    create_payment_request, cancel_payment_request, generate_payment_request_qr_base64, 
    generate_payment_request_qr_uri, MockPaymentProvider, process_refund_in_dev,
    collect_invoice_payment
)
from .ingestion import PaymentIngestionService
from .models import PaymentSource, PaymentRequestStatus, PaymentTransactionStatus
from common.services import FinancialAuditService
from django.utils import timezone
import uuid
from customers.services import get_merchant_for_user
from reconciliation.services import run_reconciliation_for_merchant

class PaymentRequestListCreateView(generics.ListAPIView):
    serializer_class = PaymentRequestSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [filters.OrderingFilter]
    ordering_fields = ['created_at']

    def get_queryset(self):
        merchant = get_merchant_for_user(self.request.user)
        if not merchant:
            return PaymentRequest.objects.none()
        return PaymentRequest.objects.filter(merchant=merchant)

    def post(self, request, *args, **kwargs):
        merchant = get_merchant_for_user(request.user)
        if not merchant:
            return Response({"detail": "Merchant profile required."}, status=status.HTTP_403_FORBIDDEN)
            
        serializer = CreatePaymentRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        try:
            pr = create_payment_request(
                merchant=merchant,
                amount=serializer.validated_data['amount'],
                customer=serializer.validated_data.get('customer'),
                invoice=serializer.validated_data.get('invoice')
            )
            return Response(PaymentRequestSerializer(pr).data, status=status.HTTP_201_CREATED)
        except ValueError as e:
            return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class PaymentRequestDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, pk):
        merchant = get_merchant_for_user(request.user)
        pr = get_object_or_404(PaymentRequest, pk=pk, merchant=merchant)
        return Response(PaymentRequestSerializer(pr).data)

class PaymentRequestCancelView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, pk):
        merchant = get_merchant_for_user(request.user)
        pr = get_object_or_404(PaymentRequest, pk=pk, merchant=merchant)
        try:
            pr = cancel_payment_request(pr)
            return Response(PaymentRequestSerializer(pr).data)
        except ValueError as e:
            return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class PaymentRequestConfirmCashView(APIView):
    """Record cash actually received by this merchant for a payment request."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, pk):
        merchant = get_merchant_for_user(request.user)
        if not merchant:
            return Response({"detail": "Merchant profile required."}, status=status.HTTP_403_FORBIDDEN)
        # The initial state check is read-only. PostgreSQL requires
        # select_for_update() to run inside atomic(), so acquire the write lock
        # only in the transaction below.
        pr = get_object_or_404(PaymentRequest, pk=pk, merchant=merchant)
        if pr.status not in (PaymentRequestStatus.CREATED, PaymentRequestStatus.ACTIVE):
            return Response({"detail": "Only an open payment request can be confirmed as cash received."}, status=status.HTTP_400_BAD_REQUEST)
        if pr.expires_at and pr.expires_at <= timezone.now():
            return Response({"detail": "This payment request has expired."}, status=status.HTTP_400_BAD_REQUEST)

        reference = f"CASH-{uuid.uuid4().hex[:12].upper()}"
        try:
            with transaction.atomic():
                pr = PaymentRequest.objects.select_for_update(of=('self',)).select_related("invoice", "customer").get(pk=pk, merchant=merchant)
                if pr.status not in (PaymentRequestStatus.CREATED, PaymentRequestStatus.ACTIVE):
                    return Response({"detail": "Only an open payment request can be confirmed as cash received."}, status=status.HTTP_400_BAD_REQUEST)
                if pr.expires_at and pr.expires_at <= timezone.now():
                    return Response({"detail": "This payment request has expired."}, status=status.HTTP_400_BAD_REQUEST)
                if pr.customer_id and pr.customer.merchant_id != merchant.pk:
                    return Response({"detail": "Payment request customer does not belong to this merchant."}, status=status.HTTP_400_BAD_REQUEST)
                if pr.invoice_id and pr.customer_id and pr.invoice.customer_id and pr.invoice.customer_id != pr.customer_id:
                    return Response({"detail": "Payment request customer does not match the linked invoice customer."}, status=status.HTTP_400_BAD_REQUEST)
                if pr.amount is None or pr.amount <= 0:
                    return Response({"detail": "Payment request amount must be greater than zero."}, status=status.HTTP_400_BAD_REQUEST)
                payment = PaymentIngestionService.ingest_transaction(
                    merchant=merchant,
                    amount=pr.amount,
                    currency=pr.currency,
                    source=PaymentSource.CASH,
                    payment_method="CASH",
                    provider="manual_cash",
                    provider_transaction_id=reference,
                    transaction_reference=reference,
                    received_at=timezone.now(),
                    target_invoice=pr.invoice,
                    metadata={
                        "payment_request_id": str(pr.pk),
                        "confirmation_method": "merchant_cash_confirmation",
                        "confirmed_by_user_id": str(request.user.pk),
                    },
                )
                if pr.customer_id and not payment.customer_id:
                    payment.customer = pr.customer
                    payment.save(update_fields=["customer", "updated_at"])
                pr.status = PaymentRequestStatus.COMPLETED
                pr.save(update_fields=["status", "updated_at"])
                FinancialAuditService.record(
                    event_type="CASH_PAYMENT_CONFIRMED",
                    entity_type="PAYMENT",
                    entity_id=payment.pk,
                    merchant=merchant,
                    actor=request.user,
                    metadata={"payment_request_id": str(pr.pk), "amount": str(pr.amount), "reference": reference},
                )
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception:
            logger.exception("Cash confirmation failed for payment request %s", pk)
            return Response({"detail": "Could not record the cash payment. No payment was confirmed; check server logs."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        reconciliation_warning = None
        try:
            run_reconciliation_for_merchant(merchant)
        except Exception:
            logger.exception("Cash payment %s was recorded, but reconciliation failed", payment.pk)
            reconciliation_warning = "Cash was recorded, but invoice matching needs a manual reconciliation run."
        response_data = PaymentTransactionSerializer(payment).data
        if reconciliation_warning:
            response_data["reconciliation_warning"] = reconciliation_warning
        return Response(response_data, status=status.HTTP_201_CREATED)


class InvoiceCollectionView(APIView):
    """Record a payment the merchant has already received against one invoice."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, pk):
        merchant = get_merchant_for_user(request.user)
        if not merchant:
            return Response({"detail": "Merchant profile required."}, status=status.HTTP_403_FORBIDDEN)
        invoice = get_object_or_404(Invoice, pk=pk, merchant=merchant)
        serializer = InvoiceCollectionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            payment = collect_invoice_payment(
                merchant=merchant, invoice=invoice,
                amount=serializer.validated_data['amount'],
                payment_method=serializer.validated_data['payment_method'],
                idempotency_key=serializer.validated_data['idempotency_key'],
                actor=request.user,
            )
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(PaymentTransactionSerializer(payment).data, status=status.HTTP_201_CREATED)

class PaymentRequestQRView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, pk):
        merchant = get_merchant_for_user(request.user)
        pr = get_object_or_404(PaymentRequest, pk=pk, merchant=merchant)
        try:
            uri = generate_payment_request_qr_uri(pr)
            base64_img = generate_payment_request_qr_base64(pr)
            return Response({
                "uri": uri,
                "qr_image_base64": base64_img
            })
        except ValueError as e:
            return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class MockSimulateSuccessView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, pk):
        merchant = get_merchant_for_user(request.user)
        pr = get_object_or_404(PaymentRequest, pk=pk, merchant=merchant)
        
        serializer = MockSimulateSuccessSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        try:
            tx = MockPaymentProvider.simulate_success(
                payment_request=pr,
                provider_transaction_id=serializer.validated_data['provider_transaction_id'],
                utr=serializer.validated_data['utr']
            )
            return Response(PaymentTransactionSerializer(tx).data, status=status.HTTP_200_OK)
        except ValueError as e:
            return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)

_CAPTURED_PAYMENT_STATUSES = (
    PaymentTransactionStatus.SUCCESS,
    PaymentTransactionStatus.REFUNDED,
)
_VALID_RECONCILIATION_FILTERS = {
    'AUTO_MATCHED', 'CONFIRMED', 'PENDING_REVIEW', 'REJECTED', 'UNMATCHED', 'NOT_PROCESSED',
}


def _parse_uuid_param(raw_value, field_name):
    try:
        return uuid.UUID(str(raw_value).strip())
    except (ValueError, TypeError, AttributeError):
        raise ValidationError({field_name: f"Invalid {field_name} identifier."})


def _parse_date_param(raw_value, field_name):
    try:
        return date.fromisoformat(str(raw_value).strip())
    except (ValueError, TypeError, AttributeError):
        raise ValidationError({field_name: f"Invalid {field_name}. Expected YYYY-MM-DD."})


def _filter_payment_transactions(merchant, query_params):
    queryset = PaymentTransaction.objects.filter(merchant=merchant).select_related(
        'customer',
        'invoice',
        'invoice__customer',
        'invoice__reconciliation_record',
        'reconciliation_record',
        'reconciliation_record__candidate_invoice',
        'reconciliation_record__candidate_invoice__customer',
    )

    status_param = (query_params.get('status') or '').strip().upper()
    if status_param:
        valid_statuses = set(PaymentTransactionStatus.values)
        if status_param not in valid_statuses:
            raise ValidationError({'status': f"Unsupported payment status '{status_param}'."})
        queryset = queryset.filter(status=status_param)

    customer_id = (query_params.get('customer') or '').strip()
    if customer_id:
        customer_uuid = _parse_uuid_param(customer_id, 'customer')
        # Match authoritative customer ownership (invoice customer when linked,
        # else payment customer), strictly scoped to this merchant.
        queryset = queryset.filter(
            Q(invoice__merchant=merchant, invoice__customer_id=customer_uuid)
            | Q(invoice__isnull=True, customer_id=customer_uuid)
        )

    invoice_id = (query_params.get('invoice') or '').strip()
    if invoice_id:
        invoice_uuid = _parse_uuid_param(invoice_id, 'invoice')
        queryset = queryset.filter(invoice_id=invoice_uuid, invoice__merchant=merchant)

    reconciliation_param = (query_params.get('reconciliation_status') or '').strip().upper()
    if reconciliation_param:
        if reconciliation_param not in _VALID_RECONCILIATION_FILTERS:
            raise ValidationError({
                'reconciliation_status': f"Unsupported reconciliation status '{reconciliation_param}'."
            })
        if reconciliation_param == 'NOT_PROCESSED':
            queryset = queryset.filter(
                reconciliation_record__isnull=True,
            ).filter(
                Q(invoice__isnull=True) | Q(invoice__reconciliation_record__isnull=True)
            )
        else:
            queryset = queryset.filter(
                Q(reconciliation_record__status=reconciliation_param)
                | (
                    Q(reconciliation_record__isnull=True)
                    & Q(invoice__reconciliation_record__status=reconciliation_param)
                )
            )

    payment_method = (query_params.get('payment_method') or '').strip()
    if payment_method:
        queryset = queryset.filter(payment_method__iexact=payment_method)

    start_date_raw = (query_params.get('start_date') or '').strip()
    end_date_raw = (query_params.get('end_date') or '').strip()
    if start_date_raw or end_date_raw:
        queryset = queryset.annotate(effective_timestamp=Coalesce('payment_timestamp', 'created_at'))
        start_dt = _parse_date_param(start_date_raw, 'start_date') if start_date_raw else None
        end_dt = _parse_date_param(end_date_raw, 'end_date') if end_date_raw else None
        if start_dt and end_dt and start_dt > end_dt:
            raise ValidationError({'date_range': 'start_date cannot be after end_date.'})
        if start_dt:
            queryset = queryset.filter(effective_timestamp__date__gte=start_dt)
        if end_dt:
            queryset = queryset.filter(effective_timestamp__date__lte=end_dt)

    search = (query_params.get('search') or '').strip()
    if search:
        queryset = queryset.filter(
            Q(transaction_reference__icontains=search)
            | Q(provider_transaction_id__icontains=search)
            | Q(utr__icontains=search)
            | Q(invoice__invoice_number__icontains=search)
        )

    return queryset


def _compute_payment_summary(queryset):
    zero = Decimal('0.00')
    total_payments = 0
    successful_payments = 0
    refunded_payments = 0
    pending_payments = 0
    failed_payments = 0
    total_received = zero
    total_applied = zero
    total_unapplied = zero
    latest_payment_at = None

    rows = queryset.order_by().values_list(
        'status', 'amount', 'applied_amount', 'invoice_id', 'payment_timestamp', 'created_at'
    )
    for tx_status, amount, applied_amount, invoice_id, payment_ts, created_at in rows:
        total_payments += 1
        tx_amount = amount or zero
        tx_applied = applied_amount or zero

        if tx_status == PaymentTransactionStatus.SUCCESS:
            successful_payments += 1
        elif tx_status == PaymentTransactionStatus.REFUNDED:
            refunded_payments += 1
        elif tx_status == PaymentTransactionStatus.PENDING:
            pending_payments += 1
        elif tx_status == PaymentTransactionStatus.FAILED:
            failed_payments += 1

        if tx_status in _CAPTURED_PAYMENT_STATUSES:
            total_received += tx_amount
            if invoice_id is not None:
                bounded_applied = min(tx_amount, max(zero, tx_applied))
                total_applied += bounded_applied
                total_unapplied += max(zero, tx_amount - bounded_applied)
            else:
                total_unapplied += tx_amount
            eff_ts = payment_ts or created_at
            if eff_ts and (latest_payment_at is None or eff_ts > latest_payment_at):
                latest_payment_at = eff_ts

    return {
        'total_payments': total_payments,
        'successful_payments': successful_payments,
        'refunded_payments': refunded_payments,
        'pending_payments': pending_payments,
        'failed_payments': failed_payments,
        'total_received': f"{total_received:.2f}",
        'total_applied': f"{total_applied:.2f}",
        'total_unapplied': f"{total_unapplied:.2f}",
        'latest_payment_at': latest_payment_at.isoformat() if latest_payment_at else None,
    }


class PaymentTransactionListView(generics.ListAPIView):
    serializer_class = PaymentTransactionSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [filters.OrderingFilter]
    ordering_fields = ['payment_timestamp', 'created_at', 'amount']

    def get_queryset(self):
        merchant = get_merchant_for_user(self.request.user)
        if not merchant:
            return PaymentTransaction.objects.none()
        return _filter_payment_transactions(merchant, self.request.query_params)

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        summary = _compute_payment_summary(queryset)
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            response = self.get_paginated_response(serializer.data)
            response.data['summary'] = summary
            return response
        serializer = self.get_serializer(queryset, many=True)
        return Response({'results': serializer.data, 'count': len(serializer.data), 'summary': summary})


class PaymentTransactionSummaryView(APIView):
    """Canonical server-side summary matching the exact Payments list filters."""
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        merchant = get_merchant_for_user(request.user)
        if not merchant:
            return Response({"detail": "Merchant profile required."}, status=status.HTTP_403_FORBIDDEN)
        queryset = _filter_payment_transactions(merchant, request.query_params)
        return Response(_compute_payment_summary(queryset))

class PaymentTransactionDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, pk):
        merchant = get_merchant_for_user(request.user)
        tx = get_object_or_404(
            PaymentTransaction.objects.select_related(
                'customer',
                'invoice',
                'invoice__customer',
                'invoice__reconciliation_record',
                'reconciliation_record',
                'reconciliation_record__candidate_invoice',
                'reconciliation_record__candidate_invoice__customer',
            ),
            pk=pk,
            merchant=merchant,
        )
        return Response(PaymentTransactionSerializer(tx).data)

class DevelopmentPaymentSimulateView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, *args, **kwargs):
        if not settings.DEBUG:
            raise NotFound(detail="Not found.")

        merchant = get_merchant_for_user(request.user)
        if not merchant:
            return Response({"detail": "Merchant profile required."}, status=status.HTTP_403_FORBIDDEN)
            
        serializer = DevelopmentPaymentSimulateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        invoice = serializer.validated_data.get('invoice')
        if invoice and invoice.merchant != merchant:
            return Response({"detail": "Invoice does not belong to this merchant."}, status=status.HTTP_403_FORBIDDEN)
            
        tx_ref = serializer.validated_data['transaction_reference']
        try:
            with transaction.atomic():
                if PaymentTransaction.objects.filter(transaction_reference=tx_ref).exists():
                    return Response({"detail": "A transaction with this reference already exists."}, status=status.HTTP_400_BAD_REQUEST)
                
                from .ingestion import PaymentIngestionService
                tx = PaymentIngestionService.ingest_transaction(
                    merchant=merchant,
                    amount=serializer.validated_data['amount'],
                    currency='INR',
                    source=serializer.validated_data.get('source', 'PAYMENT_GATEWAY'),
                    payment_method=serializer.validated_data.get('payment_method', 'UPI'),
                    provider=serializer.validated_data.get('provider', 'internal_simulator'),
                    provider_transaction_id=tx_ref,
                    transaction_reference=tx_ref,
                    received_at=serializer.validated_data.get('payment_timestamp'),
                    target_invoice=invoice,
                    status=serializer.validated_data['status']
                )
                
                if tx.status == 'SUCCESS':
                    run_reconciliation_for_merchant(merchant)
                    
                tx.refresh_from_db()
                return Response(PaymentTransactionSerializer(tx).data, status=status.HTTP_201_CREATED)
        except IntegrityError:
            return Response({"detail": "A transaction with this reference already exists."}, status=status.HTTP_400_BAD_REQUEST)
        except ValueError as e:
            return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class BankStatementImportView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request, *args, **kwargs):
        merchant = get_merchant_for_user(request.user)
        if not merchant:
            return Response({"detail": "Merchant profile required."}, status=status.HTTP_403_FORBIDDEN)

        file_obj = request.FILES.get('file')
        if not file_obj:
            return Response({"detail": "No file uploaded."}, status=status.HTTP_400_BAD_REQUEST)

        if file_obj.size > 5 * 1024 * 1024:
            return Response({"detail": "File too large. Max 5MB allowed."}, status=status.HTTP_400_BAD_REQUEST)
            
        is_xlsx = file_obj.name.lower().endswith('.xlsx')
        if not file_obj.name.lower().endswith('.csv') and not is_xlsx:
             return Response({"detail": "Only CSV and XLSX files are allowed."}, status=status.HTTP_400_BAD_REQUEST)

        provider = request.data.get('provider')
        if not provider:
            return Response({"detail": "Provider is required."}, status=status.HTTP_400_BAD_REQUEST)

        ADAPTER_MAP = {
            'HDFC': HDFCStatementAdapter,
            'SBI': SBIStatementAdapter,
            'GENERIC': GenericStatementAdapter,
            'Generic CSV': GenericStatementAdapter,
        }

        adapter_class = ADAPTER_MAP.get(provider.upper() if provider.upper() in ADAPTER_MAP else provider)
        if not adapter_class:
            return Response({"detail": f"Unsupported provider: {provider}"}, status=status.HTTP_400_BAD_REQUEST)

        try:
            if is_xlsx:
                import pandas as pd
                df = pd.read_excel(file_obj)
                file_content = df.to_csv(index=False)
            else:
                file_content = file_obj.read().decode('utf-8')
                
            if not file_content.strip():
                 return Response({"detail": "The uploaded file is empty."}, status=status.HTTP_400_BAD_REQUEST)
                 
            job = StatementImportJob.objects.create(
                merchant=merchant,
                provider=provider,
                filename=file_obj.name,
                file_content=file_content,
                status='PENDING'
            )
            
            process_statement_import_job.delay(job.id)
            
            return Response({"job_id": str(job.id), "status": "PENDING"}, status=status.HTTP_202_ACCEPTED)
        except UnicodeDecodeError:
             return Response({"detail": "Invalid file encoding. Must be UTF-8."}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"detail": f"Error parsing statement: {str(e)}"}, status=status.HTTP_400_BAD_REQUEST)

class BankStatementImportJobDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, pk):
        merchant = get_merchant_for_user(request.user)
        job = get_object_or_404(StatementImportJob, pk=pk, merchant=merchant)
        return Response(StatementImportJobSerializer(job).data)

class RefundListView(generics.ListAPIView):
    serializer_class = RefundSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [filters.OrderingFilter]
    ordering_fields = ['created_at']

    def get_queryset(self):
        merchant = get_merchant_for_user(self.request.user)
        if not merchant:
            return Refund.objects.none()
            
        queryset = Refund.objects.filter(merchant=merchant)
        
        status_param = self.request.query_params.get('status')
        if status_param:
            queryset = queryset.filter(status=status_param)
            
        return queryset

class RefundDetailView(generics.RetrieveAPIView):
    serializer_class = RefundDetailSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_object(self):
        merchant = get_merchant_for_user(self.request.user)
        return get_object_or_404(
            Refund.objects.select_related('customer', 'invoice', 'original_payment'),
            pk=self.kwargs['pk'],
            merchant=merchant,
        )

class RefundProcessView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, pk):
        if not settings.DEBUG:
            raise NotFound(detail="Not found.")
            
        merchant = get_merchant_for_user(request.user)
        method = request.data.get('method', 'BANK_TRANSFER')
        reference = request.data.get('reference', f"REF-{pk}")
        
        try:
            refund = process_refund_in_dev(
                refund_id=pk, 
                merchant=merchant, 
                method=method, 
                reference=reference
            )
            return Response(RefundSerializer(refund).data, status=status.HTTP_200_OK)
        except ValueError as e:
            return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)

