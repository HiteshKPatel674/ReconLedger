# Phase 6: Handwritten Bill Ingestion & AI Extraction

## Objective
Introduce a handwritten-bill ingestion pipeline that processes images of bills, uses an AI extractor (mocked for now) to extract data, performs deterministic financial validation, and creates invoices.

## Architecture
- Created a new, isolated `bills` Django app.
- Implemented `HandwrittenBill` model with image validation (format, size limit, integrity).
- Extraction architecture built using an abstract `BaseBillExtractor` with a concrete `MockBillExtractor` allowing for easy swapping to a real AI model (like Gemini Vision) in the future.
- Deterministic Validation service checks the extracted math, ensuring AI output is not blindly trusted.
- Invoice Creation service transitions a VALIDATED bill into an authoritative `Invoice` using existing calculation logic.

## Files Created
- `bills/models.py`: Defines the `HandwrittenBill` model.
- `bills/validators.py`: Contains image validations (format, 10MB size limit, Pillow integrity).
- `bills/services/extraction.py`: Contains `BaseBillExtractor` and `MockBillExtractor`.
- `bills/services/validation.py`: Contains `validate_extracted_data()`.
- `bills/services/invoice_creation.py`: Contains `create_invoice_from_bill()`.
- `bills/serializers.py` & `bills/views.py`: API definitions.
- `bills/urls.py` & `bills/admin.py`: Routing and Django Admin configurations.
- `bills/tests.py`: Comprehensive test suite.

## Database Schema (HandwrittenBill)
- `id` (UUID)
- `merchant` (FK to Merchant)
- `customer` (nullable FK to Customer)
- `image` (ImageField)
- `status` (Choices: UPLOADED, PROCESSING, EXTRACTED, VALIDATED, FAILED, REVIEW_REQUIRED, INVOICE_CREATED)
- `extracted_data` (JSONField)
- `error_info` (TextField)
- `invoice` (nullable FK to Invoice)
- `confidence_score` (IntegerField)
- `created_at`, `updated_at`

## API Endpoints
All endpoints are scoped strictly to the authenticated Merchant.
- `GET /api/v1/bills/`: List bills
- `POST /api/v1/bills/`: Upload a new bill image
- `GET /api/v1/bills/<uuid>/`: Retrieve a bill
- `POST /api/v1/bills/<uuid>/extract/`: Trigger extraction
- `POST /api/v1/bills/<uuid>/validate/`: Validate extracted data
- `POST /api/v1/bills/<uuid>/create_invoice/`: Create an invoice from a validated bill

## Security & Data Isolation
- Strict merchant isolation using `self.request.user.merchant` in ViewSets.
- Customer resolution matches only within the current merchant context.
- Duplicate invoice creation is protected by explicit checks and atomic transactions.

## Testing & Verification
- Unit tests written covering:
  - Valid and invalid image processing
  - Successful extraction and math validation
  - Validation math error triggering REVIEW_REQUIRED
  - Invoice creation success
  - Protection against duplicate invoices
- **Test Results**: All 84 tests in the regression suite passed successfully.

## Future Real-AI Integration Strategy
- Create `GeminiVisionBillExtractor` implementing `BaseBillExtractor`.
- Modify `extract_bill_data` to construct the prompt and call the real AI API.
- The rest of the pipeline (validation, invoice creation) remains completely unchanged.
