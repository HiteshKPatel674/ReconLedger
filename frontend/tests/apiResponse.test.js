import test from 'node:test';
import assert from 'node:assert/strict';
import { canCancelInvoice, canEditInvoice, canIssueInvoice, canMarkNotificationRead, canRecordDevelopmentPayment, canSimulateRefund, normalizeListResponse, normalizePageResponse } from '../src/utils/apiResponse.js';

test('normalizes a paginated DRF response without losing navigation metadata', () => {
  const response = { count: 41, next: '?page=2', previous: null, results: [{ id: 'a' }] };
  assert.deepEqual(normalizePageResponse(response), { results: [{ id: 'a' }], count: 41, next: '?page=2', previous: null });
});

test('normalizes unpaginated arrays and safely handles missing results', () => {
  assert.deepEqual(normalizeListResponse([{ id: 1 }]), [{ id: 1 }]);
  assert.deepEqual(normalizeListResponse({ results: [{ id: 2 }] }), [{ id: 2 }]);
  assert.deepEqual(normalizeListResponse({}), []);
});

test('exposes only invoice transitions supported by backend service rules', () => {
  assert.equal(canEditInvoice('DRAFT'), true);
  assert.equal(canIssueInvoice('DRAFT'), true);
  assert.equal(canCancelInvoice('DRAFT'), true);
  assert.equal(canCancelInvoice('ISSUED'), true);
  assert.equal(canCancelInvoice('OVERDUE'), true);
  assert.equal(canEditInvoice('ISSUED'), false);
  assert.equal(canIssueInvoice('PAID'), false);
  assert.equal(canCancelInvoice('PAID'), false);
  assert.equal(canRecordDevelopmentPayment('ISSUED'), true);
  assert.equal(canRecordDevelopmentPayment('DRAFT'), false);
});

test('prevents refund simulation outside pending state or while another action is busy', () => {
  assert.equal(canSimulateRefund('REFUND_PENDING', false), true);
  assert.equal(canSimulateRefund('REFUND_PENDING', true), false);
  assert.equal(canSimulateRefund('REFUNDED', false), false);
});

test('notification read action only applies to unread items while idle', () => {
  assert.equal(canMarkNotificationRead({ is_read: false }, false), true);
  assert.equal(canMarkNotificationRead({ is_read: true }, false), false);
  assert.equal(canMarkNotificationRead({ is_read: false }, true), false);
});
