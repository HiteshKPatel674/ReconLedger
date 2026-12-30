export const merchantProfileFields = [
  ['business_name', 'Business name', { required: true }],
  ['business_type', 'Business type', {}],
  ['email', 'Business email', { type: 'email' }],
  ['phone_number', 'Phone number', { type: 'tel' }],
  ['merchant_upi_id', 'Merchant UPI ID', {}],
  ['address', 'Address', { wide: true }],
  ['city', 'City', {}],
  ['state', 'State', {}],
  ['pincode', 'PIN code', {}],
  ['currency', 'Currency code', { required: true, maxLength: 10 }],
  ['timezone', 'Timezone', { required: true, maxLength: 50 }],
];

export function merchantProfileValues(data = {}) {
  return Object.fromEntries(merchantProfileFields.map(([key]) => [key, data[key] ?? '']));
}

export function merchantProfilePayload(formValues = {}) {
  return Object.fromEntries(merchantProfileFields.map(([key]) => [key, formValues[key] ?? '']));
}
