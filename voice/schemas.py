from pydantic import BaseModel, Field
from typing import Optional

class VoiceIntentBase(BaseModel):
    intent: str = Field(description="The type of action the user wants to perform. E.g., CREATE_INVOICE, RECORD_PAYMENT, SHOW_CUSTOMER, SHOW_PENDING_PAYMENTS, SHOW_INVOICE, SHOW_REVIEW_QUEUE, DASHBOARD_SUMMARY, REPORT_SUMMARY, UNSUPPORTED_INTENT")
    customer_name: Optional[str] = Field(default=None, description="The name of the customer mentioned, if any.")
    invoice_number: Optional[str] = Field(default=None, description="The invoice number mentioned, if any.")
    amount: Optional[float] = Field(default=None, description="The numerical amount of the payment or invoice, if any.")
    confidence: float = Field(default=1.0, description="Confidence score from 0.0 to 1.0 that this intent is correct and not ambiguous. Use a low score (<0.85) if the command is confusing, ambiguous, or lacks clear financial directives.")
    payment_status: Optional[str] = Field(default=None, description="Do not use. Backend determines status.")

class VoiceIntentExtraction(BaseModel):
    actions: list[VoiceIntentBase] = Field(description="The sequential list of actions extracted from the transcript.")
