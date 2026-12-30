import test from 'node:test';
import assert from 'node:assert/strict';
import { buildInvoicePayload, collectibleInvoices, customerStatusLabel, invoiceCollectionSummary, validateCollectionAmount } from '../src/utils/customerFinancials.js';

test('customer invoice creation pins the selected customer and keeps multiple items and backend tax inputs', () => {
  const payload = buildInvoicePayload('customer-1', { tax_amount: '12.00', discount_amount: '2.00', status: 'DRAFT' }, [
    { name: 'Service', quantity: '2', unit_price: '50.25' },
    { name: 'Parts', quantity: '1', unit_price: '10' },
  ]);
  assert.equal(payload.customer, 'customer-1');
  assert.equal(payload.save_as_draft, true);
  assert.equal(payload.tax_amount, '12.00');
  assert.deepEqual(payload.items.map((item) => item.quantity), [2, 1]);
  assert.deepEqual(payload.items.map((item) => item.unit_price), [50.25, 10]);
});

test('collection options omit drafts, cancelled invoices and settled invoices', () => {
  const options = collectibleInvoices([
    { id: 'issued', status: 'ISSUED', outstanding: '20.00' },
    { id: 'draft', status: 'DRAFT', outstanding: '20.00' },
    { id: 'cancelled', status: 'CANCELLED', outstanding: '20.00' },
    { id: 'settled', status: 'PAID', outstanding: '0.00' },
  ]);
  assert.deepEqual(options.map((invoice) => invoice.id), ['issued']);
});

test('payment form defaults to backend outstanding and distinguishes invoiced from received', () => {
  assert.deepEqual(invoiceCollectionSummary({ total_amount: '500.00', net_applied: '125.00', outstanding: '375.00' }), {
    originalAmount: 500, receivedAmount: 125, outstandingAmount: 375, defaultAmount: '375.00',
  });
});

test('collection default stays empty when no amount remains', () => {
  assert.equal(invoiceCollectionSummary({ total_amount: '50.00', outstanding: '0.00' }).defaultAmount, '');
});

test('buildInvoicePayload converts blank due_date to null and trims text inputs', () => {
  const payload = buildInvoicePayload('customer-1', { invoice_number: ' INV-1 ', due_date: '', notes: ' note ', status: 'ISSUED' }, [
    { name: ' Item A ', description: ' desc ', quantity: '1', unit_price: '100.00' },
  ]);
  assert.equal(payload.due_date, null);
  assert.equal(payload.invoice_number, 'INV-1');
  assert.equal(payload.notes, 'note');
  assert.equal(payload.save_as_draft, false);
  assert.equal(payload.items[0].name, 'Item A');
  assert.equal(payload.items[0].description, 'desc');
});

test('validateCollectionAmount enforces minor-unit precision and outstanding bounds', () => {
  assert.equal(validateCollectionAmount('600.00', '600.00'), '');
  assert.equal(validateCollectionAmount('250.50', '600.00'), '');
  assert.equal(validateCollectionAmount('100.10', '100.10'), '');
  assert.match(validateCollectionAmount('0', '600.00'), /greater than zero/i);
  assert.match(validateCollectionAmount('-10.00', '600.00'), /greater than zero/i);
  assert.match(validateCollectionAmount('600.01', '600.00'), /exceed/i);
  assert.match(validateCollectionAmount('10.123', '600.00'), /two decimal/i);
  assert.match(validateCollectionAmount('abc', '600.00'), /valid amount/i);
  assert.match(validateCollectionAmount('10.00', '0.00'), /no outstanding/i);
});

test('customerStatusLabel maps canonical financial statuses cleanly', () => {
  assert.equal(customerStatusLabel('PAID'), 'Paid');
  assert.equal(customerStatusLabel('PARTIALLY_PAID'), 'Partially Paid');
  assert.equal(customerStatusLabel('UNPAID'), 'Unpaid');
  assert.equal(customerStatusLabel('NO_INVOICES'), 'No invoices');
});
