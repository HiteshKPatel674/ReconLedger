# Phase 7: AI Dashboard & Intelligence Layer

## Overview
Phase 7 introduces an AI-assisted reconciliation intelligence layer and a merchant-facing reconciliation dashboard. The primary goal is to surface actionable insights and assist merchants in resolving pending reconciliation items, while strictly preserving the deterministic engine as the sole source of financial truth.

## Architectural Boundaries Enforced
- **Strictly Read-Only AI**: The AI explainer acts strictly as an observer. It cannot alter invoices, payments, or reconciliation statuses.
- **On-Demand Generation**: AI explanations are not automatically generated. They are only created when explicitly requested via the dashboard API.
- **Dynamic Priority Calculation**: Reconciliation records are prioritized for review (HIGH, MEDIUM, LOW, NONE) dynamically. Priority is not stored in the database to prevent redundant state.

## Key Components

### 1. Priority Engine (`reconciliation/priority.py`)
Provides deterministic rules for prioritizing records pending review.
- **HIGH**: High confidence possible matches, large unmatched payments, overdue unpaid invoices.
- **MEDIUM**: Moderate confidence, normal unmatched payments, partial matches, overpayments.
- **LOW**: Low confidence possible matches.
- **NONE**: Records already auto-matched, confirmed, or rejected.

### 2. AI Abstraction Layer (`ai_engine`)
- **BaseReconciliationExplainer**: Abstract interface for explanation providers.
- **MockReconciliationExplainer**: Current local implementation simulating an AI response.
- **AIExplanation Model**: Stores the generated explanation text linked to a `ReconciliationRecord`.

### 3. Dashboard API (`dashboard`)
- **GET `/api/v1/dashboard/summary/`**: Dynamically aggregates total outstanding amounts, total received amounts, and identifies high-priority items pending review.
- **GET `/api/v1/dashboard/reconciliation/review-queue/`**: Exposes records requiring merchant attention, sorting them by the dynamically calculated review priority.
- **POST `/api/v1/dashboard/reconciliation/<uuid>/explanation/`**: Triggers the AI Explainer to generate and store a human-readable summary of the reconciliation record.

## Testing
- 13 new tests added specifically verifying priority calculations, dashboard endpoint isolation, dynamic aggregation, and AI provider failure scenarios. Total suite: 97 passing tests.
