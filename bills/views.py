from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework.exceptions import PermissionDenied, ValidationError
from django.utils import timezone
from decimal import Decimal
import logging

from customers.services import get_merchant_for_user
from .models import HandwrittenBill, BillStatus
from .serializers import BillCorrectionSerializer, HandwrittenBillSerializer
from .services.local_extraction import LocalBillExtractor
from .services.validation import validate_extracted_data
from .services.invoice_creation import create_invoice_from_bill

logger = logging.getLogger(__name__)

class HandwrittenBillViewSet(viewsets.ModelViewSet):
    serializer_class = HandwrittenBillSerializer
    permission_classes = [IsAuthenticated]
    throttle_scope = None
    
    def get_queryset(self):
        # Strict merchant isolation
        merchant = get_merchant_for_user(self.request.user)
        if not merchant:
            return HandwrittenBill.objects.none()
        return HandwrittenBill.objects.filter(merchant=merchant)
        
    def perform_create(self, serializer):
        merchant = get_merchant_for_user(self.request.user)
        if not merchant:
            raise PermissionDenied("Merchant profile required.")
        serializer.save(merchant=merchant)
        
    @action(detail=True, methods=['post'], throttle_scope='ocr')
    def extract(self, request, pk=None):
        bill = self.get_object()
        if bill.status not in [BillStatus.UPLOADED, BillStatus.FAILED, BillStatus.PROCESSING]:
            return Response(
                {"error": "Bill is not in a valid state for extraction."}, 
                status=status.HTTP_400_BAD_REQUEST
            )
            
        bill.status = BillStatus.PROCESSING
        bill.save(update_fields=['status'])
        
        try:
            extractor = LocalBillExtractor()
            extractor.extract_bill_data(bill)
            # The extractor saves the bill as EXTRACTED
            return Response({"status": "Extraction successful", "extracted_data": bill.extracted_data})
        except Exception:
            bill.status = BillStatus.FAILED
            bill.error_info = (
                "Bill extraction failed using local OCR (EasyOCR). Check image clarity and that "
                "EasyOCR dependencies are available. Note: bill OCR does not use Ollama."
            )
            bill.save(update_fields=['status', 'error_info'])
            logger.exception("Bill extraction failed for bill %s", bill.pk)
            return Response({"error": bill.error_info}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    @action(detail=True, methods=['patch'])
    def review(self, request, pk=None):
        bill = self.get_object()
        if bill.status not in [BillStatus.EXTRACTED, BillStatus.REVIEW_REQUIRED]:
            return Response(
                {"detail": "Only extracted bills awaiting review can be corrected."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = BillCorrectionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        corrected = serializer.validated_data

        if 'customer' in corrected:
            customer_id = corrected.pop('customer')
            if customer_id is None:
                bill.customer = None
            else:
                from customers.models import Customer
                try:
                    bill.customer = Customer.objects.get(pk=customer_id, merchant=bill.merchant)
                except Customer.DoesNotExist as exc:
                    raise ValidationError({"customer": "Select a customer belonging to this merchant."}) from exc

        original = bill.extracted_data or {}
        source_snapshot = original.get('source_extracted_data')
        if source_snapshot is None:
            source_snapshot = {key: value for key, value in original.items() if key not in ('source_extracted_data', 'manual_review')}

        items = [
            {
                **item,
                'quantity': str(item['quantity']),
                'unit_price': str(item['unit_price']),
                'total_price': str((item['quantity'] * item['unit_price']).quantize(Decimal('0.01'))),
                'source': 'manual',
            }
            for item in corrected['items']
        ]
        bill.extracted_data = {
            **original,
            'source_extracted_data': source_snapshot,
            'invoice_number': {'value': corrected['invoice_number'].strip(), 'source': 'manual'},
            'items': items,
            'subtotal': {'value': str(corrected['subtotal']), 'source': 'manual'},
            'tax_amount': {'value': str(corrected['tax_amount']), 'source': 'manual'},
            'discount_amount': {'value': str(corrected['discount_amount']), 'source': 'manual'},
            'total_amount': {'value': str(corrected['total_amount']), 'source': 'manual'},
            'currency': corrected['currency'].upper(),
            'manual_review': {
                'reviewed_at': timezone.now().isoformat(),
                'reviewed_by': str(request.user.pk),
            },
        }
        bill.status = BillStatus.REVIEW_REQUIRED
        bill.error_info = ''
        bill.save(update_fields=['customer', 'extracted_data', 'status', 'error_info', 'updated_at'])
        return Response(HandwrittenBillSerializer(bill, context={'request': request}).data)

    @action(detail=True, methods=['post'])
    def validate(self, request, pk=None):
        bill = self.get_object()
        if bill.status not in [BillStatus.EXTRACTED, BillStatus.REVIEW_REQUIRED]:
            return Response(
                {"error": "Bill must be extracted before it can be validated."},
                status=status.HTTP_400_BAD_REQUEST
            )

        if bill.confidence_score is not None and bill.confidence_score < 50 and not (bill.extracted_data or {}).get('manual_review'):
            return Response({
                "status": "REVIEW_REQUIRED",
                "errors": ["OCR confidence is below 50%. Correct the extracted fields against the source image before validation."],
            }, status=status.HTTP_400_BAD_REQUEST)
            
        errors = validate_extracted_data(bill)
        
        if errors:
            return Response({
                "status": "REVIEW_REQUIRED", 
                "errors": errors
            }, status=status.HTTP_400_BAD_REQUEST)
            
        return Response({"status": "VALIDATED"})

    @action(detail=True, methods=['post'])
    def create_invoice(self, request, pk=None):
        bill = self.get_object()
        if bill.status != BillStatus.VALIDATED:
            return Response(
                {"error": "Bill must be VALIDATED before creating an invoice."},
                status=status.HTTP_400_BAD_REQUEST
            )
            
        try:
            invoice = create_invoice_from_bill(bill)
            return Response({
                "status": "INVOICE_CREATED",
                "invoice_id": invoice.id,
                "invoice_number": invoice.invoice_number
            })
        except ValueError as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
