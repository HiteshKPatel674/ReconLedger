export const PAYMENT_STATUS_OPTIONS = [
  { value: '', label: 'All statuses' },
  { value: 'SUCCESS', label: 'Success' },
  { value: 'PENDING', label: 'Pending' },
  { value: 'FAILED', label: 'Failed' },
  { value: 'REFUNDED', label: 'Refunded' },
  { value: 'CREATED', label: 'Created' },
  { value: 'CANCELLED', label: 'Cancelled' },
];

export const RECONCILIATION_STATUS_OPTIONS = [
  { value: '', label: 'All reconciliation' },
  { value: 'AUTO_MATCHED', label: 'Auto matched' },
  { value: 'CONFIRMED', label: 'Confirmed' },
  { value: 'PENDING_REVIEW', label: 'Pending review' },
  { value: 'REJECTED', label: 'Rejected' },
  { value: 'UNMATCHED', label: 'Unmatched' },
  { value: 'NOT_PROCESSED', label: 'Not processed' },
];

export const PAYMENT_METHOD_OPTIONS = [
  { value: '', label: 'All methods' },
  { value: 'UPI', label: 'UPI' },
  { value: 'NEFT', label: 'NEFT' },
  { value: 'RTGS', label: 'RTGS' },
  { value: 'IMPS', label: 'IMPS' },
  { value: 'CARD', label: 'Card' },
  { value: 'CASH', label: 'Cash' },
  { value: 'NET_BANKING', label: 'Net banking' },
  { value: 'WALLET', label: 'Wallet' },
];

export const PAYMENT_SORT_OPTIONS = [
  { value: '-created_at', label: 'Newest recorded' },
  { value: 'created_at', label: 'Oldest recorded' },
  { value: '-payment_timestamp', label: 'Latest payment date' },
  { value: '-amount', label: 'Highest amount' },
  { value: 'amount', label: 'Lowest amount' },
];

export const EMPTY_PAYMENT_FILTERS = {
  customer: '',
  status: '',
  reconciliation_status: '',
  payment_method: '',
  start_date: '',
  end_date: '',
  search: '',
  invoice: '',
  ordering: '-created_at',
};

export function parseMoney(value) {
  if (value === null || value === undefined || value === '') return 0;
  if (typeof value === 'number') return Number.isFinite(value) ? value : 0;
  const cleaned = String(value).replace(/,/g, '').trim();
  const parsed = Number(cleaned);
  return Number.isFinite(parsed) ? parsed : 0;
}

export function formatINR(value, options = {}) {
  const { minimumFractionDigits = 2, maximumFractionDigits = 2 } = options;
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    minimumFractionDigits,
    maximumFractionDigits,
  }).format(parseMoney(value));
}

export function splitINR(value) {
  const formatted = formatINR(value, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const dotIdx = formatted.lastIndexOf('.');
  if (dotIdx === -1) return { whole: formatted, fraction: '' };
  return { whole: formatted.slice(0, dotIdx), fraction: formatted.slice(dotIdx) };
}

export function formatShortDate(value) {
  if (!value) return '—';
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return '—';
  return parsed.toLocaleDateString('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  });
}

export function formatDateTime(value) {
  if (!value) return '—';
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return '—';
  return parsed.toLocaleString('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function readFiltersFromSearchParams(searchParams) {
  return {
    customer: searchParams.get('customer') || '',
    status: searchParams.get('status') || '',
    reconciliation_status: searchParams.get('reconciliation_status') || '',
    payment_method: searchParams.get('payment_method') || '',
    start_date: searchParams.get('start_date') || '',
    end_date: searchParams.get('end_date') || '',
    search: searchParams.get('search') || '',
    invoice: searchParams.get('invoice') || '',
    ordering: searchParams.get('ordering') || '-created_at',
  };
}

export function buildPaymentQueryParams(filters = {}, page = 1) {
  const params = { page: Math.max(1, Number(page) || 1) };
  for (const key of [
    'customer',
    'status',
    'reconciliation_status',
    'payment_method',
    'start_date',
    'end_date',
    'search',
    'invoice',
    'ordering',
  ]) {
    const val = typeof filters[key] === 'string' ? filters[key].trim() : filters[key];
    if (val) {
      params[key] = val;
    }
  }
  return params;
}

export function buildSearchParamsFromFilters(filters = {}, page = 1) {
  const next = new URLSearchParams();
  const params = buildPaymentQueryParams(filters, page);
  for (const [key, value] of Object.entries(params)) {
    if (key === 'page' && Number(value) === 1) continue;
    if (key === 'ordering' && value === '-created_at') continue;
    next.set(key, String(value));
  }
  return next;
}

export function countActivePaymentFilters(filters = {}) {
  return [
    'customer',
    'status',
    'reconciliation_status',
    'payment_method',
    'start_date',
    'end_date',
    'search',
    'invoice',
  ].filter((key) => Boolean((filters[key] || '').trim())).length;
}

export function normalizePaymentSummary(raw) {
  if (!raw || typeof raw !== 'object') {
    return {
      total_payments: 0,
      successful_payments: 0,
      refunded_payments: 0,
      pending_payments: 0,
      failed_payments: 0,
      total_received: '0.00',
      total_applied: '0.00',
      total_unapplied: '0.00',
      latest_payment_at: null,
    };
  }
  return {
    total_payments: Number(raw.total_payments || 0),
    successful_payments: Number(raw.successful_payments || 0),
    refunded_payments: Number(raw.refunded_payments || 0),
    pending_payments: Number(raw.pending_payments || 0),
    failed_payments: Number(raw.failed_payments || 0),
    total_received: raw.total_received ?? '0.00',
    total_applied: raw.total_applied ?? '0.00',
    total_unapplied: raw.total_unapplied ?? '0.00',
    latest_payment_at: raw.latest_payment_at || null,
  };
}
