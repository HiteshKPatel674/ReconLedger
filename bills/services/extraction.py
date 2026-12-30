import uuid
from abc import ABC, abstractmethod
from typing import Dict, Any
from bills.models import HandwrittenBill, BillStatus

class BaseBillExtractor(ABC):
    @abstractmethod
    def extract_bill_data(self, bill: HandwrittenBill) -> Dict[str, Any]:
        """
        Abstract method to extract structured data from a HandwrittenBill.
        Returns the structured JSON output.
        """
        pass

class MockBillExtractor(BaseBillExtractor):
    def extract_bill_data(self, bill: HandwrittenBill) -> Dict[str, Any]:
        """
        Mocks the AI extraction process by returning a hardcoded but plausible structure.
        Uses field-level confidence as requested.
        """
        # We can dynamically change the invoice number to avoid duplicate constraints when testing multiple times,
        # or just return a static one.
        structured_data = {
            "invoice_number": {
                "value": f"INV-{str(uuid.uuid4())[:8].upper()}",
                "confidence": 96
            },
            "customer": {
                "name": "Rahul",
                "phone_number": "9876543210",
                "email": None
            },
            "items": [
                {
                    "name": "Biscuits",
                    "description": "Chocolate flavor",
                    "quantity": "2.00",
                    "unit_price": "30.00",
                    "total_price": "60.00",
                    "confidence": 94
                },
                {
                    "name": "Tea",
                    "description": "",
                    "quantity": "1.00",
                    "unit_price": "40.00",
                    "total_price": "40.00",
                    "confidence": 98
                }
            ],
            "subtotal": {
                "value": "100.00",
                "confidence": 99
            },
            "tax_amount": {
                "value": "10.00",
                "confidence": 95
            },
            "discount_amount": {
                "value": "0.00",
                "confidence": 90
            },
            "total_amount": {
                "value": "110.00",
                "confidence": 99
            },
            "currency": "INR"
        }
        
        # Calculate overall confidence
        bill.confidence_score = 96
        bill.extracted_data = structured_data
        bill.status = BillStatus.EXTRACTED
        bill.save(update_fields=['extracted_data', 'confidence_score', 'status', 'updated_at'])
        
        return structured_data
