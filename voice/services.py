import os
import time
import logging
import traceback
from django.conf import settings
from decimal import Decimal
from customers.models import Customer
from invoices.models import Invoice

logger = logging.getLogger(__name__)

class VoiceTranscriptionService:
    _model = None

    @classmethod
    def get_model(cls):
        if cls._model is None:
            from faster_whisper import WhisperModel
            model_size = os.environ.get('WHISPER_MODEL', 'small')
            # Using CPU by default as requested unless configured
            cls._model = WhisperModel(model_size, device="cpu", compute_type="int8")
        return cls._model

    @classmethod
    def transcribe(cls, audio_file_path: str) -> tuple:
        start_time = time.time()
        try:
            model = cls.get_model()
            initial_prompt = "Merchant voice assistant commands. Common terms: Rahul, invoice, payment, pending, received, rupees, dashboard, reports, INV-."
            segments, info = model.transcribe(audio_file_path, beam_size=5, initial_prompt=initial_prompt, vad_filter=True)
            transcript = " ".join([segment.text for segment in segments])
            result_transcript = transcript.strip()
            latency = time.time() - start_time
            
            model_size = os.environ.get('WHISPER_MODEL', 'small')
            logger.info(f"[VOICE] Audio duration: {info.duration:.1f}s")
            logger.info(f"[VOICE] Whisper model: {model_size}")
            logger.info(f"[VOICE] Detected language: {info.language}")
            logger.info(f"[VOICE] Transcript: \"{result_transcript}\"")
            logger.info(f"[VOICE] Whisper latency: {latency:.3f}s")
            
            return result_transcript, info.language
        except Exception as e:
            latency = time.time() - start_time
            logger.error(f"[VOICE] Whisper failed after {latency:.3f}s: {e}")
            traceback.print_exc()
            raise RuntimeError(f"Transcription failed: {str(e)}")

class IntentExtractionService:
    @classmethod
    def extract_intent(cls, transcript: str, model_override=None):
        start_time = time.time()
        try:
            import ollama
            from .schemas import VoiceIntentExtraction
            
            model_name = model_override or os.environ.get('VOICE_INTENT_MODEL', 'qwen2.5:1.5b')
            # Fallback to qwen if explicitly not set
            
            prompt = f"""
            You are a highly accurate financial intent extraction engine.
            Analyze the following transcript from a merchant and extract their intents into a structured format.
            Supported intents: CREATE_INVOICE, RECORD_PAYMENT, SHOW_CUSTOMER, SHOW_PENDING_PAYMENTS, SHOW_INVOICE, SHOW_REVIEW_QUEUE, DASHBOARD_SUMMARY, REPORT_SUMMARY, UNSUPPORTED_INTENT.
            
            Rules:
            - "banao", "create", "generate", "raise" in an invoice context mean CREATE_INVOICE.
            - Never convert CREATE_INVOICE into SHOW_INVOICE.
            - A transcript may contain multiple actions.
            - Never discard a second action.
            - Preserve separate amounts.
            - Never invent an invoice number.
            - Return JSON only.
            
            Examples:
            "Rahul ke liye 700 ka invoice banao" -> {{"actions": [{{"intent": "CREATE_INVOICE", "customer_name": "Rahul", "amount": 700.0}}]}}
            "Create a 500 rupees invoice for Rahul" -> {{"actions": [{{"intent": "CREATE_INVOICE", "customer_name": "Rahul", "amount": 500.0}}]}}
            "Rahul ke invoice mein 300 rupaye payment record karo" -> {{"actions": [{{"intent": "RECORD_PAYMENT", "customer_name": "Rahul", "amount": 300.0}}]}}
            "Rahul ke liye 700 ka invoice banao aur 300 rupaye payment record karo" -> {{"actions": [{{"intent": "CREATE_INVOICE", "customer_name": "Rahul", "amount": 700.0}}, {{"intent": "RECORD_PAYMENT", "customer_name": "Rahul", "amount": 300.0}}]}}
            "Rahul ke kitne paise pending hain?" -> {{"actions": [{{"intent": "SHOW_PENDING_PAYMENTS"}}]}}
            "INV-009 ka status batao" -> {{"actions": [{{"intent": "SHOW_INVOICE", "invoice_number": "INV-009"}}]}}
            
            Transcript: "{transcript}"
            """
            
            qwen_start = time.time()
            response = ollama.chat(
                model=model_name,
                messages=[
                    {'role': 'system', 'content': 'You extract structured JSON matching the provided schema. Do not output any reasoning or conversational text.'},
                    {'role': 'user', 'content': prompt}
                ],
                format=VoiceIntentExtraction.model_json_schema(),
                options={
                    'temperature': 0.0
                }
            )
            qwen_end = time.time()
            
            content = response['message']['content']
            parsed = VoiceIntentExtraction.model_validate_json(content)
            
            total_latency = time.time() - start_time
            qwen_latency = qwen_end - qwen_start
            
            logger.info(f"[VOICE] Qwen model: {model_name}")
            logger.info(f"[VOICE] Intent latency: {total_latency:.3f}s")
            logger.info(f"[VOICE] Actions: {parsed.model_dump_json()}")
            
            return parsed
        except Exception as e:
            latency = time.time() - start_time
            logger.error(f"[VOICE] Qwen failed after {latency:.3f}s: {e}")
            traceback.print_exc()
            error_str = str(e)
            if "Failed to connect to Ollama" in error_str or "ConnectionError" in error_str or "Connection refused" in error_str:
                raise RuntimeError("Ollama is not running. Please start Ollama and try again.")
            raise RuntimeError("Failed to extract intent from transcript.")

class ValidationService:
    @classmethod
    def validate_actions(cls, extraction, merchant):
        from invoices.models import InvoiceStatus
        from decimal import Decimal
        
        result = {
            "requires_clarification": False,
            "message": "",
            "actions": []
        }
        
        virtual_invoices = set()
        
        for data in extraction.actions:
            action_result = data.model_dump()
            
            if data.intent in ["CREATE_INVOICE", "RECORD_PAYMENT"] and data.confidence < 0.85:
                result["requires_clarification"] = True
                result["message"] = f"I'm not completely sure about the details for this action ({data.intent}). Could you please confirm or rephrase?"
                return result
            
            if data.intent == "CREATE_INVOICE":
                if data.amount is None or data.amount <= 0:
                    result["requires_clarification"] = True
                    result["message"] = "Please specify a valid invoice amount."
                    return result
                
                if not data.customer_name:
                    result["requires_clarification"] = True
                    result["message"] = "Please specify the customer name for the invoice."
                    return result
                    
                customer_matches = Customer.objects.filter(merchant=merchant, name__icontains=data.customer_name)
                if customer_matches.count() > 1:
                    result["requires_clarification"] = True
                    result["message"] = f"Multiple customers match '{data.customer_name}'. Please be more specific."
                    return result
                elif customer_matches.count() == 0:
                    result["requires_clarification"] = True
                    result["message"] = f"No customer found matching '{data.customer_name}'."
                    return result
                else:
                    cust = customer_matches.first()
                    action_result["customer_id"] = str(cust.id)
                    action_result["customer_name"] = cust.name
                    virtual_invoices.add(str(cust.id))
                    
            elif data.intent == "RECORD_PAYMENT":
                if data.amount is None or data.amount <= 0:
                    result["requires_clarification"] = True
                    result["message"] = "Please specify a valid payment amount."
                    return result
                    
                if not data.customer_name and not data.invoice_number:
                    result["requires_clarification"] = True
                    result["message"] = "No customer found matching ''."
                    return result
                    
                customer_matches = Customer.objects.filter(merchant=merchant)
                if data.customer_name:
                    customer_matches = customer_matches.filter(name__icontains=data.customer_name)
                
                invoice_matches = Invoice.objects.filter(merchant=merchant)
                if data.invoice_number:
                    invoice_matches = invoice_matches.filter(invoice_number__icontains=data.invoice_number)
                    
                if data.invoice_number:
                    if invoice_matches.count() > 1:
                        result["requires_clarification"] = True
                        result["message"] = f"Multiple invoices match '{data.invoice_number}'. Please specify which one."
                        return result
                    elif invoice_matches.count() == 0:
                        result["requires_clarification"] = True
                        result["message"] = f"No invoice found matching '{data.invoice_number}'."
                        return result
                    else:
                        inv = invoice_matches.first()
                        action_result["invoice_id"] = str(inv.id)
                        action_result["invoice_number"] = inv.invoice_number
                        if not data.customer_name:
                            action_result["customer_name"] = inv.customer.name
                            action_result["customer_id"] = str(inv.customer.id)
                
                if data.customer_name:
                    if customer_matches.count() > 1:
                        result["requires_clarification"] = True
                        result["message"] = f"Multiple customers match '{data.customer_name}'. Please specify which one."
                        return result
                    elif customer_matches.count() == 0:
                        result["requires_clarification"] = True
                        result["message"] = f"No customer found matching '{data.customer_name}'."
                        return result
                    else:
                        cust = customer_matches.first()
                        action_result["customer_id"] = str(cust.id)
                        action_result["customer_name"] = cust.name
                        
                        if not data.invoice_number and str(cust.id) not in virtual_invoices:
                            from payments.balances import calculate_invoice_balances

                            eligible_invoices = list(
                                Invoice.objects.filter(merchant=merchant, customer=cust)
                                .exclude(status__in=[InvoiceStatus.DRAFT, InvoiceStatus.CANCELLED])
                            )
                            balances = calculate_invoice_balances(eligible_invoices)
                            eligible = [
                                inv for inv in eligible_invoices
                                if balances[inv.pk]['outstanding'] > Decimal('0.00')
                            ]
                            
                            if len(eligible) == 1:
                                inv = eligible[0]
                                action_result["invoice_id"] = str(inv.id)
                                action_result["invoice_number"] = inv.invoice_number
                            elif len(eligible) > 1:
                                result["requires_clarification"] = True
                                result["message"] = f"Multiple outstanding invoices exist for '{cust.name}'. Please specify the invoice number."
                                return result
                            else:
                                result["requires_clarification"] = True
                                result["message"] = f"No outstanding invoices found for '{cust.name}'."
                                return result
                    
                if "invoice_id" in action_result and "customer_id" in action_result:
                    inv = Invoice.objects.get(id=action_result["invoice_id"])
                    if str(inv.customer.id) != action_result["customer_id"]:
                        result["requires_clarification"] = True
                        result["message"] = f"Invoice {inv.invoice_number} does not belong to the selected customer."
                        return result
                        
            elif data.intent == "SHOW_CUSTOMER":
                if not data.customer_name:
                    result["requires_clarification"] = True
                    result["message"] = "Please specify the customer name."
                    return result
                    
                customer_matches = Customer.objects.filter(merchant=merchant, name__icontains=data.customer_name)
                if customer_matches.count() > 1:
                    result["requires_clarification"] = True
                    result["message"] = f"Multiple customers match '{data.customer_name}'. Please be more specific."
                    return result
                elif customer_matches.count() == 0:
                    result["requires_clarification"] = True
                    result["message"] = f"No customer found matching '{data.customer_name}'."
                    return result
                else:
                    cust = customer_matches.first()
                    action_result["customer_id"] = str(cust.id)
                    action_result["customer_name"] = cust.name
                    
            elif data.intent == "SHOW_INVOICE":
                if not data.invoice_number:
                    result["requires_clarification"] = True
                    result["message"] = "Please specify the invoice number."
                    return result
                    
                invoice_matches = Invoice.objects.filter(merchant=merchant, invoice_number__icontains=data.invoice_number)
                if invoice_matches.count() > 1:
                    result["requires_clarification"] = True
                    result["message"] = f"Multiple invoices match '{data.invoice_number}'. Please be more specific."
                    return result
                elif invoice_matches.count() == 0:
                    result["requires_clarification"] = True
                    result["message"] = f"No invoice found matching '{data.invoice_number}'."
                    return result
                else:
                    inv = invoice_matches.first()
                    action_result["invoice_id"] = str(inv.id)
                    action_result["invoice_number"] = inv.invoice_number
            
            result["actions"].append(action_result)

        return result
