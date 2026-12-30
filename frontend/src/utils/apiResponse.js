export function normalizeListResponse(data) {
  if (Array.isArray(data)) return data;
  return Array.isArray(data?.results) ? data.results : [];
}

export function normalizePageResponse(data) {
  const results = normalizeListResponse(data);
  return {
    results,
    count: Number.isFinite(data?.count) ? data.count : results.length,
    next: data?.next || null,
    previous: data?.previous || null,
  };
}

export const canEditInvoice = (status) => status === 'DRAFT';
export const canIssueInvoice = (status) => status === 'DRAFT';
export const canCancelInvoice = (status) => ['DRAFT', 'ISSUED', 'OVERDUE'].includes(status);
export const canRecordDevelopmentPayment = (status) => ['ISSUED', 'OVERDUE'].includes(status);
export const canSimulateRefund = (status, busy) => status === 'REFUND_PENDING' && !busy;
export const canMarkNotificationRead = (notification, busy) => Boolean(notification && !notification.is_read && !busy);
