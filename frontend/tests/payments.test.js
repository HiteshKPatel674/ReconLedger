import test from 'node:test';
import assert from 'node:assert/strict';
import {
  buildPaymentQueryParams,
  buildSearchParamsFromFilters,
  countActivePaymentFilters,
  formatINR,
  normalizePaymentSummary,
  parseMoney,
  readFiltersFromSearchParams,
  splitINR,
} from '../src/utils/payments.js';

test('parseMoney handles exact decimal strings, numbers, and blanks safely', () => {
  assert.equal(parseMoney('0.00'), 0);
  assert.equal(parseMoney('1250.50'), 1250.5);
  assert.equal(parseMoney('1,23,456.78'), 123456.78);
  assert.equal(parseMoney(42), 42);
  assert.equal(parseMoney(null), 0);
  assert.equal(parseMoney('invalid'), 0);
});

test('formatINR formats decimal strings with Indian grouping', () => {
  assert.equal(formatINR('125000.50'), '₹1,25,000.50');
  assert.equal(formatINR('0.00'), '₹0.00');
});

test('splitINR separates whole rupee amount and fractional paise cleanly', () => {
  assert.deepEqual(splitINR('375928.00'), { whole: '₹3,75,928', fraction: '.00' });
  assert.deepEqual(splitINR('1250.75'), { whole: '₹1,250', fraction: '.75' });
  assert.deepEqual(splitINR(null), { whole: '₹0', fraction: '.00' });
});

test('buildPaymentQueryParams includes only populated filters and normalizes page', () => {
  const params = buildPaymentQueryParams({
    customer: 'cust-1',
    status: 'SUCCESS',
    reconciliation_status: '',
    payment_method: 'UPI',
    start_date: '2026-12-01',
    end_date: '2026-12-29',
    search: '  UTR123  ',
    invoice: '',
    ordering: '-amount',
  }, 2);

  assert.deepEqual(params, {
    page: 2,
    customer: 'cust-1',
    status: 'SUCCESS',
    payment_method: 'UPI',
    start_date: '2026-12-01',
    end_date: '2026-12-29',
    search: 'UTR123',
    ordering: '-amount',
  });
});

test('URL search params round-trip payment filters cleanly', () => {
  const filters = {
    customer: 'c-42',
    status: 'PENDING',
    reconciliation_status: 'PENDING_REVIEW',
    payment_method: 'NEFT',
    start_date: '2026-12-01',
    end_date: '',
    search: 'TX-99',
    invoice: 'inv-7',
    ordering: '-payment_timestamp',
  };
  const sp = buildSearchParamsFromFilters(filters, 3);
  assert.equal(sp.get('page'), '3');
  assert.equal(countActivePaymentFilters(readFiltersFromSearchParams(sp)), 7);
  assert.deepEqual(readFiltersFromSearchParams(sp), filters);
});

test('normalizePaymentSummary provides safe defaults without fabricating receipts', () => {
  const empty = normalizePaymentSummary(null);
  assert.equal(empty.total_payments, 0);
  assert.equal(empty.total_received, '0.00');
  assert.equal(empty.total_applied, '0.00');
  assert.equal(empty.total_unapplied, '0.00');
  assert.equal(empty.latest_payment_at, null);
});
