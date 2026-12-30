import test from 'node:test';
import assert from 'node:assert/strict';
import { merchantProfilePayload, merchantProfileValues } from '../src/utils/merchantProfile.js';

test('merchant profile values include only editable API fields and normalize missing values', () => {
  const values = merchantProfileValues({ id: 'private-id', is_active: false, business_name: 'Northwind', address: null });
  assert.equal(values.business_name, 'Northwind');
  assert.equal(values.address, '');
  assert.equal(Object.hasOwn(values, 'id'), false);
  assert.equal(Object.hasOwn(values, 'is_active'), false);
});

test('merchant profile update payload excludes read-only and unrelated properties', () => {
  const payload = merchantProfilePayload({ business_name: 'Northwind', is_active: false, id: 'private-id', arbitrary: 'ignored' });
  assert.equal(payload.business_name, 'Northwind');
  assert.equal(Object.hasOwn(payload, 'is_active'), false);
  assert.equal(Object.hasOwn(payload, 'id'), false);
  assert.equal(Object.hasOwn(payload, 'arbitrary'), false);
});
