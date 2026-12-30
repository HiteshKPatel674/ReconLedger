import os
import tempfile
import time
import uuid
import logging
from django.contrib.auth import get_user_model
from django.db import transaction
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.exceptions import ValidationError
from .serializers import VoiceExecutionSerializer
from .approvals import (
    VoiceApprovalError,
    issue_voice_action_approval,
    verify_voice_action_approval,
)
from .services import VoiceTranscriptionService, IntentExtractionService, ValidationService
from common.models import FinancialAuditLog
from common.services import FinancialAuditService

logger = logging.getLogger(__name__)

class VoiceTranscribeView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = 'voice'

    def post(self, request):
        start_time = time.time()
        if 'audio' not in request.FILES:
            return Response({"error": "No audio file provided."}, status=status.HTTP_400_BAD_REQUEST)
            
        audio_file = request.FILES['audio']
        
        # Validate size (e.g. max 10MB)
        if audio_file.size > 10 * 1024 * 1024:
            return Response({"error": "Audio file too large. Maximum size is 10MB."}, status=status.HTTP_400_BAD_REQUEST)
            
        # Save to temp file
        fd, tmp_path = tempfile.mkstemp(suffix=".webm")
        try:
            with os.fdopen(fd, 'wb') as f:
                for chunk in audio_file.chunks():
                    f.write(chunk)
                    
            # 1. Transcribe
            try:
                transcript, language = VoiceTranscriptionService.transcribe(tmp_path)
            except Exception as e:
                return Response({"error": "Unable to transcribe audio."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
                
            if not transcript:
                return Response({"error": "I couldn't hear anything. Please try again."}, status=status.HTTP_400_BAD_REQUEST)
                
            latency = time.time() - start_time
            logger.info(f"[VOICE] Total Transcribe API Latency: {latency:.3f}s")
            return Response({"transcript": transcript, "language": language}, status=status.HTTP_200_OK)
            
        finally:
            # Clean up
            if os.path.exists(tmp_path):
                os.remove(tmp_path)


from customers.services import get_merchant_for_user

class VoiceInterpretView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = 'voice'

    def post(self, request):
        start_time = time.time()
        transcript = request.data.get('transcript', '').strip()
        
        if not transcript:
            return Response({"error": "No transcript provided."}, status=status.HTTP_400_BAD_REQUEST)
            
        merchant = get_merchant_for_user(request.user)
        if not merchant:
            return Response({"error": "Merchant profile required."}, status=status.HTTP_403_FORBIDDEN)
        
        # 2. Extract Intent
        try:
            extraction = IntentExtractionService.extract_intent(transcript)
        except RuntimeError as e:
            return Response({
                "error": str(e),
                "transcript": transcript
            }, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        except Exception as e:
            return Response({
                "error": "I understood the speech, but couldn't determine the requested action.",
                "transcript": transcript
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
            
        # 3. Validate Business Logic & Ambiguity
        val_start = time.time()
        validated_intent = ValidationService.validate_actions(extraction, merchant)
        val_latency = time.time() - val_start
        logger.info(f"[VOICE] Django validation logic latency: {val_latency:.3f}s")

        action_list = validated_intent.get("actions", [])
        if action_list:
            action_serializer = VoiceExecutionSerializer(data={"actions": action_list})
            if not action_serializer.is_valid():
                logger.error("[VOICE] Validated intent failed execution-payload validation")
                return Response(
                    {"error": "Unable to prepare the validated actions for confirmation."},
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                )

            financial_actions = [
                action for action in action_list
                if action.get("intent") in ("CREATE_INVOICE", "RECORD_PAYMENT")
            ]
            if financial_actions:
                approval_token = issue_voice_action_approval(
                    user=request.user,
                    merchant=merchant,
                    actions=action_serializer.validated_data["actions"],
                )
                for action in financial_actions:
                    action["approval_token"] = approval_token
        
        validated_intent["transcript"] = transcript
        
        latency = time.time() - start_time
        logger.info(f"[VOICE] Total Interpret API Latency: {latency:.3f}s")
        
        return Response(validated_intent, status=status.HTTP_200_OK)

from customers.models import Customer
from invoices.models import Invoice
from invoices.services import create_invoice
from payments.models import PaymentTransaction
from reconciliation.services import run_reconciliation_for_merchant
from django.utils import timezone

class VoiceExecuteView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = 'voice'

    def post(self, request):
        merchant = get_merchant_for_user(request.user)
        if not merchant:
            return Response({"error": "Merchant profile required."}, status=status.HTTP_403_FORBIDDEN)

        serializer = VoiceExecutionSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(
                {"error": "Invalid actions.", "details": serializer.errors},
                status=status.HTTP_400_BAD_REQUEST,
            )
        actions = serializer.validated_data['actions']

        financial_actions = [
            action for action in actions
            if action["intent"] in ("CREATE_INVOICE", "RECORD_PAYMENT")
        ]
        approval_nonce = None
        approval_digest = None
        if financial_actions:
            tokens = {action.get("approval_token") for action in financial_actions}
            if None in tokens or "" in tokens or len(tokens) != 1:
                return Response(
                    {"error": "A single valid server approval is required for all financial actions."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            try:
                approval_nonce, approval_digest = verify_voice_action_approval(
                    token=next(iter(tokens)),
                    user=request.user,
                    merchant=merchant,
                    actions=actions,
                )
            except VoiceApprovalError as exc:
                return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
            
        results = []
        last_created_invoice = None
        
        try:
            with transaction.atomic():
                actor = get_user_model().objects.select_for_update().get(pk=request.user.pk)
                if approval_nonce and FinancialAuditLog.objects.filter(
                    event_type="VOICE_ACTION_APPROVAL_CONSUMED",
                    entity_type="VOICE_APPROVAL",
                    entity_id=approval_nonce,
                ).exists():
                    return Response(
                        {"error": "This voice approval has already been used. Please interpret the request again."},
                        status=status.HTTP_409_CONFLICT,
                    )

                for action in actions:
                    intent = action['intent']
                    
                    if intent == 'CREATE_INVOICE':
                        customer_id = action['customer_id']
                        amount = action['amount']

                        try:
                            customer = Customer.objects.get(id=customer_id, merchant=merchant)
                        except Customer.DoesNotExist as exc:
                            raise ValidationError({"customer_id": "Customer not found."}) from exc
                        
                        invoice_data = {
                            'due_date': timezone.now().date(),
                            'notes': 'Created via Voice Assistant'
                        }
                        items_data = [
                            {
                                'name': 'Voice Generated Item',
                                'quantity': 1,
                                'unit_price': amount
                            }
                        ]
                        
                        invoice = create_invoice(merchant, customer, invoice_data, items_data)
                        last_created_invoice = invoice
                        
                        results.append({
                            "intent": "CREATE_INVOICE",
                            "status": "SUCCESS",
                            "invoice_id": str(invoice.id),
                            "invoice_number": invoice.invoice_number,
                            "amount": amount
                        })
                        
                    elif intent == 'RECORD_PAYMENT':
                        from decimal import Decimal
                        from payments.ingestion import PaymentIngestionService
                        from payments.models import PaymentSource

                        amount = action.get('amount')
                        customer_id = action.get('customer_id')
                        invoice_id = action.get('invoice_id')
                        
                        invoice = None
                        customer = None
                        
                        if invoice_id:
                            try:
                                invoice = Invoice.objects.get(id=invoice_id, merchant=merchant)
                            except Invoice.DoesNotExist as exc:
                                raise ValidationError({"invoice_id": "Invoice not found."}) from exc
                        elif last_created_invoice:
                            # if it matches the same customer or if there's no customer_id
                            if not customer_id or str(last_created_invoice.customer.id) == str(customer_id):
                                invoice = last_created_invoice
                                
                        if not invoice:
                            raise ValueError("Voice payment requires an explicit or automatically resolved invoice.")
                            
                        if customer_id:
                            try:
                                customer = Customer.objects.get(id=customer_id, merchant=merchant)
                            except Customer.DoesNotExist as exc:
                                raise ValidationError({"customer_id": "Customer not found."}) from exc
                            if invoice and invoice.customer_id != customer.pk:
                                raise ValidationError({
                                    "customer_id": "Customer does not own the selected invoice."
                                })
                            
                        tx_reference = f"VOICE-{uuid.uuid4().hex[:12].upper()}"
                        tx = PaymentIngestionService.ingest_transaction(
                            merchant=merchant,
                            amount=Decimal(str(amount)),
                            currency='INR',
                            source=PaymentSource.OTHER,
                            payment_method='UNKNOWN',
                            provider='VOICE_ASSISTANT',
                            provider_transaction_id=tx_reference,
                            transaction_reference=tx_reference,
                            target_invoice=invoice,
                            metadata={'recorded_via': 'voice_assistant'},
                        )
                        
                        run_reconciliation_for_merchant(merchant)
                        
                        results.append({
                            "intent": "RECORD_PAYMENT",
                            "status": "SUCCESS",
                            "transaction_id": str(tx.id),
                            "amount": amount
                        })

                if approval_nonce:
                    FinancialAuditService.record(
                        event_type="VOICE_ACTION_APPROVAL_CONSUMED",
                        entity_type="VOICE_APPROVAL",
                        entity_id=approval_nonce,
                        merchant=merchant,
                        actor=actor,
                        metadata={
                            "actions_digest": approval_digest,
                            "financial_action_count": len(financial_actions),
                        },
                    )
                        
            return Response({"results": results}, status=status.HTTP_200_OK)
        except VoiceApprovalError as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except ValidationError as e:
            return Response(
                {"error": "The requested action is no longer valid.", "details": e.detail},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except ValueError as e:
            return Response(
                {"error": str(e)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception as exc:
            # Avoid writing exception messages that may contain user input or
            # database values into application logs.
            logger.error(
                "[VOICE] Unexpected execution failure (exception type: %s)",
                type(exc).__name__,
            )
            return Response({"error": "Failed to execute actions."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
