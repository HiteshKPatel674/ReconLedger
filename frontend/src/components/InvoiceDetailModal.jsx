import { useCallback, useEffect, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { AlertCircle, FileText, Loader2, Pencil, X } from 'lucide-react';
import axiosInstance, { getApiErrorMessage } from '../api/axios';
import { useToast } from '../context/ToastContext';
import { modalContentVariants, modalOverlayVariants } from '../styles/animations';
import SimulatePaymentModal from './payments/SimulatePaymentModal';
import { canCancelInvoice, canEditInvoice, canRecordDevelopmentPayment } from '../utils/apiResponse';

const formatCurrency = (amount) => new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', minimumFractionDigits: 2 }).format(Number(amount || 0));
const asList = (data) => Array.isArray(data) ? data : (data?.results || []);
const statusClass = (status) => ({ PAID: 'bg-green-100 text-green-800 border-green-200', ISSUED: 'bg-blue-100 text-blue-800 border-blue-200', OVERDUE: 'bg-red-100 text-red-800 border-red-200', DRAFT: 'bg-gray-100 text-gray-800 border-gray-200', CANCELLED: 'bg-orange-100 text-orange-800 border-orange-200' }[status] || 'bg-gray-100 text-gray-800 border-gray-200');

export default function InvoiceDetailModal({ invoiceId, onClose, onUpdated }) {
  const [invoice, setInvoice] = useState(null);
  const [payments, setPayments] = useState([]);
  const [reconciliations, setReconciliations] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [busy, setBusy] = useState(false);
  const [editing, setEditing] = useState(false);
  const [editData, setEditData] = useState(null);
  const [isSimulateModalOpen, setIsSimulateModalOpen] = useState(false);
  const { addToast } = useToast();

  const fetchData = useCallback(async () => {
    setLoading(true); setLoadError('');
    try {
      const [invRes, payRes, recRes] = await Promise.all([
        axiosInstance.get(`/invoices/${invoiceId}/`),
        axiosInstance.get('/payments/', { params: { invoice: invoiceId } }),
        axiosInstance.get('/reconciliation/', { params: { candidate_invoice: invoiceId } }),
      ]);
      setInvoice(invRes.data); setPayments(asList(payRes.data)); setReconciliations(asList(recRes.data));
      setEditData({ tax_amount: invRes.data.tax_amount ?? '0.00', discount_amount: invRes.data.discount_amount ?? '0.00', due_date: invRes.data.due_date || '', notes: invRes.data.notes || '' });
    } catch (err) { setLoadError(getApiErrorMessage(err, 'Failed to load invoice details.')); }
    finally { setLoading(false); }
  }, [invoiceId]);
  useEffect(() => { void fetchData(); }, [fetchData]);

  async function runAction(action) {
    const messages = { issue: 'Issue this draft invoice?', cancel: 'Cancel this invoice? This action changes its business status.', delete: 'Permanently delete this draft invoice?' };
    if (!window.confirm(messages[action])) return;
    setBusy(true);
    try {
      if (action === 'delete') {
        await axiosInstance.delete(`/invoices/${invoiceId}/`);
        addToast('Draft invoice deleted.', 'success'); onUpdated?.(); onClose(); return;
      }
      const { data } = await axiosInstance.post(`/invoices/${invoiceId}/${action}/`);
      setInvoice(data); addToast(action === 'issue' ? 'Invoice issued.' : 'Invoice cancelled.', 'success'); onUpdated?.(); await fetchData();
    } catch (err) { addToast(getApiErrorMessage(err, `Could not ${action} invoice.`), 'error'); }
    finally { setBusy(false); }
  }

  async function saveDraft(event) {
    event.preventDefault(); setBusy(true);
    try {
      const { data } = await axiosInstance.patch(`/invoices/${invoiceId}/`, { ...editData, due_date: editData.due_date || null });
      setInvoice(data); setEditing(false); addToast('Draft invoice updated.', 'success'); onUpdated?.(); await fetchData();
    } catch (err) { addToast(getApiErrorMessage(err, 'Could not update invoice.'), 'error'); }
    finally { setBusy(false); }
  }

  const canCancel = invoice && canCancelInvoice(invoice.status);
  const canEdit = invoice && canEditInvoice(invoice.status);
  const paymentActionsAvailable = invoice && canRecordDevelopmentPayment(invoice.status);
  const financialRows = invoice ? [
    ['Gross received', invoice.gross_received], ['Applied to this invoice', invoice.applied_amount], ['Net applied after successful refunds', invoice.net_applied], ['Unapplied funds', invoice.unapplied_amount], ['Outstanding balance', invoice.outstanding_amount], ['Successful refunds', invoice.successful_refunds],
  ] : [];

  return <AnimatePresence>
    <div className="fixed inset-0 z-[80] flex items-center justify-center p-3 sm:p-6">
      <motion.div variants={modalOverlayVariants} initial="hidden" animate="visible" exit="exit" onClick={onClose} className="absolute inset-0 bg-gray-900/50" />
      <motion.section variants={modalContentVariants} initial="hidden" animate="visible" exit="exit" role="dialog" aria-modal="true" aria-labelledby="invoice-detail-title" className="relative flex max-h-[90dvh] w-full max-w-3xl flex-col overflow-hidden rounded-2xl bg-white shadow-2xl">
        <header className="flex items-center justify-between border-b border-gray-100 bg-gray-50/70 p-4 sm:p-5"><div className="flex items-center gap-3"><div className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand-100 text-brand-600"><FileText size={19} /></div><div><h2 id="invoice-detail-title" className="font-semibold text-gray-900">Invoice details</h2><p className="text-xs text-gray-500">{invoice?.invoice_number || 'Loading invoice…'}</p></div></div><button className="icon-button" aria-label="Close invoice details" onClick={onClose}><X size={18} /></button></header>
        <div className="flex-1 overflow-y-auto p-4 sm:p-6">
          {loading ? <div className="flex h-48 items-center justify-center gap-3 text-sm text-gray-500"><Loader2 className="animate-spin" />Loading invoice details…</div> : loadError ? <div className="state-error" role="alert">{loadError}<button className="button-secondary" onClick={fetchData}>Retry</button></div> : invoice && <div className="space-y-6">
            <div className="grid gap-3 sm:grid-cols-4"><div className="surface-card p-3"><small className="text-gray-500">Status</small><div className={`mt-1 inline-block rounded-md border px-2 py-1 text-xs font-bold ${statusClass(invoice.status)}`}>{invoice.status}</div></div><div className="surface-card p-3"><small className="text-gray-500">Customer</small><div className="mt-1 text-sm font-semibold">{invoice.customer_detail?.name || '—'}</div></div><div className="surface-card p-3"><small className="text-gray-500">Issue date</small><div className="mt-1 text-sm font-semibold">{invoice.issue_date || 'Not issued'}</div></div><div className="surface-card p-3"><small className="text-gray-500">Due date</small><div className="mt-1 text-sm font-semibold">{invoice.due_date || '—'}</div></div></div>
            <section><h3 className="mb-2 text-sm font-semibold">Invoice items</h3><div className="surface-card table-scroll"><table className="data-table"><thead><tr><th>Description</th><th>Quantity</th><th>Unit price</th><th>Total</th></tr></thead><tbody>{(invoice.items || []).map((item) => <tr key={item.id}><td>{item.name}{item.description && <small className="block text-gray-500">{item.description}</small>}</td><td>{item.quantity}</td><td>{formatCurrency(item.unit_price)}</td><td>{formatCurrency(item.total_price)}</td></tr>)}</tbody><tfoot><tr><td colSpan="3" className="text-right font-medium">Subtotal</td><td>{formatCurrency(invoice.subtotal)}</td></tr><tr><td colSpan="3" className="text-right">Tax</td><td>{formatCurrency(invoice.tax_amount)}</td></tr><tr><td colSpan="3" className="text-right">Discount</td><td>−{formatCurrency(invoice.discount_amount)}</td></tr><tr><td colSpan="3" className="text-right font-bold">Invoice total</td><td className="font-bold">{formatCurrency(invoice.total_amount)}</td></tr></tfoot></table></div></section>
            <section><h3 className="mb-2 text-sm font-semibold">Payment balance</h3><div className="grid gap-2 sm:grid-cols-2">{financialRows.map(([label, value]) => <div className="flex justify-between gap-3 rounded-lg border border-gray-100 bg-gray-50 p-3 text-xs" key={label}><span className="text-gray-500">{label}</span><strong>{formatCurrency(value)}</strong></div>)}</div><p className="mt-2 text-xs text-gray-500">Invoice paid state is determined by backend financial processing. This screen does not mark invoices paid when a payment request or simulation is initiated.</p></section>
            <section><h3 className="mb-2 text-sm font-semibold">Linked payments</h3>{payments.length ? <div className="surface-card table-scroll"><table className="data-table"><thead><tr><th>Reference</th><th>Status</th><th>Amount</th><th>Applied</th></tr></thead><tbody>{payments.map((payment) => <tr key={payment.id}><td className="font-mono">{payment.transaction_reference || payment.id}</td><td>{payment.status}</td><td>{formatCurrency(payment.amount)}</td><td>{formatCurrency(payment.applied_amount)}</td></tr>)}</tbody></table></div> : <div className="rounded-lg bg-gray-50 p-4 text-sm text-gray-500"><AlertCircle className="mr-2 inline" size={15} />No linked payments found.</div>}</section>
            <section><h3 className="mb-2 text-sm font-semibold">Reconciliation records</h3>{reconciliations.length ? <div className="space-y-2">{reconciliations.map((record) => <div key={record.id} className="surface-card flex flex-wrap justify-between gap-2 p-3 text-xs"><span>{String(record.match_type || '').replaceAll('_', ' ')} · {record.status}</span><span>Confidence: {record.confidence_score ?? '—'}%</span></div>)}</div> : <div className="rounded-lg bg-gray-50 p-4 text-sm text-gray-500">No reconciliation record is currently linked.</div>}</section>
            {invoice.notes && <section><h3 className="mb-2 text-sm font-semibold">Notes</h3><p className="rounded-lg bg-gray-50 p-3 text-sm text-gray-700">{invoice.notes}</p></section>}
            {editing && canEdit && <form onSubmit={saveDraft} className="surface-card grid gap-3 p-4 sm:grid-cols-2"><h3 className="sm:col-span-2 text-sm font-semibold">Edit draft fields</h3><label className="form-field">Tax amount<input type="number" min="0" step="0.01" value={editData.tax_amount} onChange={(e) => setEditData({ ...editData, tax_amount: e.target.value })} /></label><label className="form-field">Discount amount<input type="number" min="0" step="0.01" value={editData.discount_amount} onChange={(e) => setEditData({ ...editData, discount_amount: e.target.value })} /></label><label className="form-field">Due date<input type="date" value={editData.due_date} onChange={(e) => setEditData({ ...editData, due_date: e.target.value })} /></label><label className="form-field sm:col-span-2">Notes<textarea rows="2" value={editData.notes} onChange={(e) => setEditData({ ...editData, notes: e.target.value })} /></label><p className="text-xs text-gray-500 sm:col-span-2">Backend editing supports these fields only; invoice items and customer are not editable here.</p><div className="flex gap-2 sm:col-span-2"><button className="button-primary" disabled={busy}>Save draft changes</button><button type="button" className="button-secondary" onClick={() => setEditing(false)}>Discard</button></div></form>}
          </div>}
        </div>
        {!loading && invoice && <footer className="flex flex-wrap justify-end gap-2 border-t border-gray-100 bg-gray-50 p-4">
          {canEdit && <><button className="button-secondary" disabled={busy} onClick={() => setEditing((value) => !value)}><Pencil size={14} />{editing ? 'Close editor' : 'Edit draft'}</button><button className="button-secondary" disabled={busy} onClick={() => runAction('delete')}>Delete draft</button><button className="button-secondary" disabled={busy} onClick={() => runAction('issue')}>{busy ? 'Working…' : 'Issue invoice'}</button></>}
          {canCancel && <button className="button-secondary" disabled={busy} onClick={() => runAction('cancel')}>{busy ? 'Working…' : 'Cancel invoice'}</button>}
          {paymentActionsAvailable && <button className="button-primary" disabled={busy} onClick={() => setIsSimulateModalOpen(true)}>Record development payment</button>}
        </footer>}
      </motion.section>
      <SimulatePaymentModal isOpen={isSimulateModalOpen} onClose={() => setIsSimulateModalOpen(false)} onSuccess={() => { void fetchData(); onUpdated?.(); }} initialInvoiceId={invoiceId} />
    </div>
  </AnimatePresence>;
}
