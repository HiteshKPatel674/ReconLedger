import re
import cv2
import numpy as np
from decimal import Decimal, InvalidOperation
from typing import Dict, Any, List

from bills.models import HandwrittenBill, BillStatus
from .extraction import BaseBillExtractor

# EasyOCR is a heavy dependency. We load it lazily so it doesn't block Django startup.
_easyocr_reader = None

def get_easyocr_reader():
    global _easyocr_reader
    if _easyocr_reader is None:
        import easyocr
        # Initialize with English. For performance, run on CPU if GPU is not available.
        # This triggers a one-time download of models to ~/.EasyOCR/model if not present.
        _easyocr_reader = easyocr.Reader(['en'], gpu=False)
    return _easyocr_reader

class LocalBillExtractor(BaseBillExtractor):
    def extract_bill_data(self, bill: HandwrittenBill) -> Dict[str, Any]:
        """
        Uses EasyOCR to extract raw text, then parses it into structured JSON.
        """
        if not bill.image:
            raise ValueError("No image attached to the bill.")
            
        image_path = bill.image.path
        
        # 1. Image Preprocessing
        preprocessed_img = self._preprocess_image(image_path)
        
        # 2. Raw OCR
        reader = get_easyocr_reader()
        # Returns list of (bounding_box, text, confidence)
        ocr_results = reader.readtext(preprocessed_img)
        
        raw_text_blocks = []
        for (bbox, text, conf) in ocr_results:
            raw_text_blocks.append({
                "text": text,
                "confidence": float(conf),
                # We can store bounding boxes if needed for advanced layout analysis
                # "bbox": [[int(coord) for coord in pt] for pt in bbox]
            })
            
        full_raw_text = "\n".join([item["text"] for item in raw_text_blocks])
        
        # 3. Structured Heuristic Parsing
        structured_data = self._parse_structured_data(ocr_results)
        structured_data["raw_text"] = full_raw_text
        
        # Calculate overall confidence
        confidences = [item["confidence"] for item in raw_text_blocks]
        avg_confidence = int(sum(confidences) / len(confidences) * 100) if confidences else 0
        
        # 4. Save to bill
        bill.extracted_data = structured_data
        bill.confidence_score = avg_confidence
        bill.status = BillStatus.EXTRACTED
        bill.save(update_fields=['extracted_data', 'confidence_score', 'status', 'updated_at'])
        
        return structured_data

    def _preprocess_image(self, image_path: str) -> np.ndarray:
        """
        Preprocesses the image for better OCR results while preserving the
        original uploaded file untouched:
        - EXIF orientation correction (handles rotated mobile captures)
        - Upscale very small images so EasyOCR has readable glyph heights
        - Downscale very large images to bound CPU latency
        - Grayscale + CLAHE contrast enhancement + light denoising
        """
        img = None
        try:
            from PIL import Image, ImageOps
            with Image.open(image_path) as pil_img:
                pil_img = ImageOps.exif_transpose(pil_img)
                rgb = pil_img.convert("RGB")
                img = cv2.cvtColor(np.array(rgb), cv2.COLOR_RGB2BGR)
        except Exception:
            img = cv2.imread(image_path)

        if img is None:
            raise ValueError("Could not read the uploaded bill image. Upload a valid JPEG, PNG, or WebP file.")

        h, w = img.shape[:2]
        min_dim = 1000
        max_dim = 2000
        if max(h, w) > max_dim:
            scale = max_dim / max(h, w)
            img = cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
        elif max(h, w) < min_dim:
            scale = min(2.0, min_dim / max(1, max(h, w)))
            img = cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_CUBIC)

        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        enhanced = clahe.apply(gray)
        denoised = cv2.fastNlMeansDenoising(enhanced, None, 8, 7, 21)
        return denoised

    def _parse_structured_data(self, ocr_results: List[tuple]) -> Dict[str, Any]:
        """
        Heuristic parser mapping raw EasyOCR blocks to the bill schema.
        Does NOT fabricate missing tax/discount values or hide arithmetic
        mismatches; flags uncertain or missing fields in `warnings`.
        """
        structured: Dict[str, Any] = {
            "vendor": None,
            "invoice_number": None,
            "bill_date": None,
            "customer": {
                "name": None,
                "phone_number": None,
                "email": None,
            },
            "items": [],
            "subtotal": None,
            "tax_amount": None,
            "discount_amount": None,
            "total_amount": None,
            "currency": "INR",
            "warnings": [],
        }

        def find_amount(text: str):
            cleaned = text.replace('₹', ' ').replace('Rs.', ' ').replace('Rs', ' ').replace('INR', ' ')
            # Prefer explicit decimal amounts (e.g. 1,250.50); fall back to whole numbers >= 10
            dec_match = re.search(r'(?<!\d)(\d{1,3}(?:,\d{3})*\.\d{1,2}|\d+\.\d{1,2})(?!\d)', cleaned)
            if dec_match:
                return dec_match.group(1).replace(',', '')
            int_match = re.search(r'(?<!\d)(\d{1,3}(?:,\d{3})+|\d{2,})(?!\d)', cleaned)
            if int_match:
                val = int_match.group(1).replace(',', '')
                # Skip 4-digit years when parsing money
                if len(val) == 4 and val.startswith(('19', '20')):
                    return None
                return val
            return None

        def find_date(text: str):
            match = re.search(r'\b(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{4}[/-]\d{1,2}[/-]\d{1,2})\b', text)
            return match.group(1) if match else None

        non_item_keywords = (
            'total', 'subtotal', 'sub total', 'sub-total', 'grand total', 'net total',
            'tax', 'gst', 'cgst', 'sgst', 'igst', 'vat', 'discount', 'disc',
            'invoice', 'bill', 'receipt', 'date', 'phone', 'mob', 'tel',
            'amount', 'payable', 'balance', 'paid', 'change', 'round off', 'qty', 'price',
        )

        # First plausible text line near the top is a vendor candidate
        if ocr_results:
            top_text, top_conf = ocr_results[0][1].strip(), ocr_results[0][2]
            if len(top_text) >= 3 and not any(k in top_text.lower() for k in ('invoice', 'bill', 'tax', 'receipt', 'date')):
                structured["vendor"] = {"value": top_text, "confidence": int(top_conf * 100)}

        for i, (_, text, conf) in enumerate(ocr_results):
            stripped = text.strip()
            text_lower = stripped.lower()
            next_text = ocr_results[i + 1][1].strip() if i + 1 < len(ocr_results) else ""
            next_conf = ocr_results[i + 1][2] if i + 1 < len(ocr_results) else 0.0

            # Invoice / Bill number
            if not structured["invoice_number"] and any(k in text_lower for k in ("inv", "bill no", "invoice no", "no.")):
                match = re.search(r'[A-Z0-9-]*\d[A-Z0-9-]*', stripped, re.IGNORECASE)
                if match:
                    structured["invoice_number"] = {"value": match.group(0), "confidence": int(conf * 100)}
                elif next_text:
                    next_match = re.search(r'[A-Z0-9-]*\d[A-Z0-9-]*', next_text, re.IGNORECASE)
                    if next_match:
                        structured["invoice_number"] = {"value": next_match.group(0), "confidence": int(next_conf * 100)}

            # Date
            if not structured["bill_date"]:
                found_date = find_date(stripped)
                if found_date:
                    structured["bill_date"] = {"value": found_date, "confidence": int(conf * 100)}

            # Customer phone
            if not structured["customer"]["phone_number"] and any(k in text_lower for k in ("phone", "ph:", "mob", "tel")):
                match = re.search(r'\d{10}', stripped.replace(' ', '').replace('-', ''))
                if match:
                    structured["customer"]["phone_number"] = match.group(0)
                elif next_text:
                    next_match = re.search(r'\d{10}', next_text.replace(' ', '').replace('-', ''))
                    if next_match:
                        structured["customer"]["phone_number"] = next_match.group(0)

            # Subtotal (must be checked before generic "total")
            if not structured["subtotal"] and ("subtotal" in text_lower or "sub total" in text_lower or "sub-total" in text_lower):
                amt = find_amount(stripped)
                if amt:
                    structured["subtotal"] = {"value": amt, "confidence": int(conf * 100)}
                elif next_text:
                    amt = find_amount(next_text)
                    if amt:
                        structured["subtotal"] = {"value": amt, "confidence": int(next_conf * 100)}
                continue

            # Tax / GST
            if not structured["tax_amount"] and any(k in text_lower for k in ("gst", "cgst", "sgst", "igst", "vat", "tax")):
                amt = find_amount(stripped)
                if amt:
                    structured["tax_amount"] = {"value": amt, "confidence": int(conf * 100)}
                elif next_text:
                    amt = find_amount(next_text)
                    if amt:
                        structured["tax_amount"] = {"value": amt, "confidence": int(next_conf * 100)}
                continue

            # Discount
            if not structured["discount_amount"] and any(k in text_lower for k in ("discount", "disc")):
                amt = find_amount(stripped)
                if amt:
                    structured["discount_amount"] = {"value": amt, "confidence": int(conf * 100)}
                elif next_text:
                    amt = find_amount(next_text)
                    if amt:
                        structured["discount_amount"] = {"value": amt, "confidence": int(next_conf * 100)}
                continue

            # Grand Total / Payable / Total Amount
            if any(k in text_lower for k in ("grand total", "net total", "amount due", "total amount", "payable", "total")):
                amt = find_amount(stripped)
                if amt:
                    structured["total_amount"] = {"value": amt, "confidence": int(conf * 100)}
                elif next_text:
                    amt = find_amount(next_text)
                    if amt:
                        structured["total_amount"] = {"value": amt, "confidence": int(next_conf * 100)}
                continue

            # Inline item line: "Item Name 120.00"
            inline = re.match(r'^([A-Za-z][A-Za-z0-9\s/-]{2,})\s+(?:₹|Rs\.?\s*)?(\d{1,3}(?:,\d{3})*(?:\.\d{1,2})?)$', stripped)
            if inline and not any(k in text_lower for k in non_item_keywords):
                amt = inline.group(2).replace(',', '')
                structured["items"].append({
                    "name": inline.group(1).strip(),
                    "quantity": "1.00",
                    "unit_price": amt,
                    "total_price": amt,
                    "confidence": int(conf * 100),
                })
                continue

            # Two-block item line: description followed by a standalone numeric amount block
            if (
                not (i == 0 and structured["vendor"] and stripped == structured["vendor"]["value"])
                and re.match(r'^[A-Za-z][A-Za-z\s]{2,}$', stripped)
                and next_text
                and re.match(r'^(?:₹|Rs\.?\s*)?\d{1,3}(?:,\d{3})*(?:\.\d{1,2})?$', next_text)
                and not any(k in text_lower for k in non_item_keywords)
            ):
                pot_amt = find_amount(next_text)
                if pot_amt and not find_date(next_text):
                    structured["items"].append({
                        "name": stripped,
                        "quantity": "1.00",
                        "unit_price": pot_amt,
                        "total_price": pot_amt,
                        "confidence": int(min(conf, next_conf) * 100),
                    })

        if not structured["subtotal"] and structured["total_amount"] and not structured["tax_amount"] and not structured["discount_amount"]:
            structured["subtotal"] = structured["total_amount"]
            structured["warnings"].append("Subtotal was inferred from total because no separate subtotal/tax/discount line was detected.")

        if not structured["total_amount"]:
            structured["warnings"].append("Total amount was not detected automatically.")
        if not structured["invoice_number"]:
            structured["warnings"].append("Invoice or bill number was not detected automatically.")
        if not structured["items"]:
            structured["warnings"].append("No line items were detected automatically.")
        if not structured["bill_date"]:
            structured["warnings"].append("Bill date was not detected automatically.")

        return structured
