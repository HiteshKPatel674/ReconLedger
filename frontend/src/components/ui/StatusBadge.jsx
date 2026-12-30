const statuses = {
  SUCCESS: ['positive', 'Success'],
  PAID: ['positive', 'Paid'],
  PARTIALLY_PAID: ['warning', 'Partially Paid'],
  UNPAID: ['negative', 'Unpaid'],
  OVERDUE: ['negative', 'Overdue'],
  NO_INVOICES: ['neutral', 'No invoices'],
  ISSUED: ['info', 'Issued'],
  CONFIRMED: ['positive', 'Confirmed'],
  AUTO_MATCHED: ['positive', 'Auto matched'],
  REFUNDED: ['info', 'Refunded'],
  PENDING: ['warning', 'Pending'],
  CREATED: ['neutral', 'Created'],
  ACTIVE: ['positive', 'Active'],
  EXPIRED: ['neutral', 'Expired'],
  COMPLETED: ['positive', 'Completed'],
  CANCELLED: ['neutral', 'Cancelled'],
  PENDING_REVIEW: ['warning', 'Review required'],
  REFUND_PENDING: ['warning', 'Refund pending'],
  REFUND_PROCESSING: ['info', 'Processing'],
  REFUND_FAILED: ['negative', 'Refund failed'],
  FAILED: ['negative', 'Failed'],
  REJECTED: ['negative', 'Rejected'],
  UNMATCHED: ['neutral', 'Unmatched'],
  DRAFT: ['neutral', 'Draft'],
  UPLOADED: ['info', 'Uploaded'],
  PROCESSING: ['info', 'Processing'],
  EXTRACTED: ['warning', 'Extracted'],
  REVIEW_REQUIRED: ['warning', 'Review required'],
  VALIDATED: ['positive', 'Validated'],
};

export default function StatusBadge({ status }) {
  const [tone, label] = statuses[status] || ['neutral', String(status || 'Unknown').replaceAll('_', ' ').toLowerCase()];
  return <span className={`status-badge status-badge-${tone}`}><span aria-hidden="true" />{label}</span>;
}
