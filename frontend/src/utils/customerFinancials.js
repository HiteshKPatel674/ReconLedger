const NON_COLLECTIBLE_STATUSES = new Set(['DRAFT', 'CANCELLED']);

export function collectibleInvoices(invoices = []) {
  return invoices.filter((invoice) => !NON_COLLECTIBLE_STATUSES.has(invoice.status) && Number(invoice.outstanding ?? invoice.outstanding_amount ?? 0) > 0);
}

export function invoiceCollectionSummary(invoice) {
  const outstanding = Number(invoice?.outstanding ?? invoice?.outstanding_amount ?? 0);
  return {
    originalAmount: Number(invoice?.total_amount || 0),
    receivedAmount: Number(invoice?.net_applied ?? invoice?.applied_amount ?? 0),
    outstandingAmount: outstanding,
    defaultAmount: outstanding > 0 ? outstanding.toFixed(2) : '',
  };
}

export function toMinorUnits(value) {
  const normalized = String(value ?? '').trim();
  if (!/^-?\d+(\.\d{1,2})?$/.test(normalized)) return null;
  const negative = normalized.startsWith('-');
  const unsigned = negative ? normalized.slice(1) : normalized;
  const [whole, frac = ''] = unsigned.split('.');
  const units = Number(whole) * 100 + Number(frac.padEnd(2, '0'));
  if (!Number.isSafeInteger(units)) return null;
  return negative ? -units : units;
}

export function validateCollectionAmount(amount, outstanding) {
  const amountUnits = toMinorUnits(amount);
  if (amountUnits === null) {
    return 'Enter a valid amount with up to two decimal places.';
  }
  if (amountUnits <= 0) {
    return 'Collection amount must be greater than zero.';
  }
  const outstandingUnits = toMinorUnits(outstanding);
  if (outstandingUnits === null || outstandingUnits <= 0) {
    return 'This invoice has no outstanding balance to collect.';
  }
  if (amountUnits > outstandingUnits) {
    return 'Collection amount cannot exceed the current outstanding balance.';
  }
  return '';
}

export function customerStatusLabel(financialStatus) {
  const labels = {
    PAID: 'Paid',
    PARTIALLY_PAID: 'Partially Paid',
    UNPAID: 'Unpaid',
    NO_INVOICES: 'No invoices',
  };
  return labels[financialStatus] || 'Unpaid';
}

export function buildInvoicePayload(customerId, form, items) {
  const { status, due_date, invoice_number, notes, ...invoiceFields } = form;
  return {
    ...invoiceFields,
    customer: customerId || form.customer,
    invoice_number: (invoice_number || '').trim(),
    due_date: due_date ? due_date : null,
    notes: (notes || '').trim(),
    save_as_draft: status === 'DRAFT',
    tax_amount: form.tax_amount || '0.00',
    discount_amount: form.discount_amount || '0.00',
    items: items.map((item) => ({
      ...item,
      name: (item.name || '').trim(),
      description: (item.description || '').trim(),
      quantity: Number(item.quantity),
      unit_price: Number(item.unit_price),
    })),
  };
}
