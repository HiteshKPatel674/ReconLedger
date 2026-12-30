import { useCallback, useEffect, useState } from 'react';
import { Banknote, Plus, QrCode, X } from 'lucide-react';
import axiosInstance, { getApiErrorMessage } from '../api/axios';
import { useToast } from '../context/ToastContext';
import PageHeader from '../components/ui/PageHeader';
import StatusBadge from '../components/ui/StatusBadge';
import PaginationControls from '../components/ui/PaginationControls';
import DemoModeNotice from '../components/ui/DemoModeNotice';
import { normalizePageResponse } from '../utils/apiResponse';

const rows = normalizePageResponse;
const money = (value) => new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR' }).format(Number(value || 0));

export default function PaymentRequests() {
  const { addToast } = useToast();
  const [requests, setRequests] = useState([]);
  const [pageInfo, setPageInfo] = useState({ count: 0, next: null, previous: null });
  const [page, setPage] = useState(1);
  const [customers, setCustomers] = useState([]);
  const [invoices, setInvoices] = useState([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [form, setForm] = useState({ amount: '', customer: '', invoice: '' });
  const [qr, setQr] = useState(null);
  const customerInvoices = invoices.filter((invoice) => invoice.customer === form.customer);

  const load = useCallback(async () => {
    try {
      const [requestRes, customerRes, invoiceRes] = await Promise.all([
        axiosInstance.get('/payment-requests/', { params: { page } }), axiosInstance.get('/customers/'), axiosInstance.get('/invoices/'),
      ]);
      const normalized = rows(requestRes.data);
      setRequests(normalized.results); setPageInfo(normalized); setCustomers(rows(customerRes.data).results); setInvoices(rows(invoiceRes.data).results); setError('');
    } catch (err) { setRequests([]); setPageInfo({ count: 0, next: null, previous: null }); setCustomers([]); setInvoices([]); setError(getApiErrorMessage(err, 'Unable to load payment requests.')); }
    finally { setLoading(false); }
  }, [page]);
  useEffect(() => { load(); }, [load]);

  async function createRequest(event) {
    event.preventDefault(); setBusy(true);
    try {
      const payload = { amount: form.amount, customer: form.customer, invoice: form.invoice };
      await axiosInstance.post('/payment-requests/', payload);
      setForm({ amount: '', customer: '', invoice: '' }); addToast('Payment request created.', 'success'); await load();
    } catch (err) { addToast(getApiErrorMessage(err, 'Could not create payment request.'), 'error'); }
    finally { setBusy(false); }
  }

  async function cancelRequest(id) {
    if (!window.confirm('Cancel this payment request?')) return;
    setBusy(true);
    try { await axiosInstance.post(`/payment-requests/${id}/cancel/`); addToast('Payment request cancelled.', 'success'); await load(); }
    catch (err) { addToast(getApiErrorMessage(err, 'Could not cancel this request.'), 'error'); }
    finally { setBusy(false); }
  }

  async function showQr(item) {
    try { const { data } = await axiosInstance.get(`/payment-requests/${item.id}/qr/`); setQr({ ...data, reference: item.reference }); }
    catch (err) { addToast(getApiErrorMessage(err, 'QR information is unavailable.'), 'error'); }
  }

  async function confirmCash(item) {
    const confirmed = window.confirm(`Confirm that ${money(item.amount)} was physically received in cash for ${item.reference}? This records a successful payment and updates the invoice balance.`);
    if (!confirmed) return;
    setBusy(true);
    try {
      const { data } = await axiosInstance.post(`/payment-requests/${item.id}/confirm-cash/`);
      addToast(data.reconciliation_warning || 'Cash receipt recorded and payment request completed.', data.reconciliation_warning ? 'info' : 'success');
      await load();
    } catch (err) { addToast(getApiErrorMessage(err, 'Could not confirm cash receipt.'), 'error'); }
    finally { setBusy(false); }
  }

  return <section className="space-y-5">
    <PageHeader eyebrow="Collection links & QR" title="Payment requests" description="Create and track requests for customer payments. A request or QR code is not proof of bank settlement." />
    <DemoModeNotice compact title="Manual confirmation & QR notice">
      Displaying a UPI QR code does not verify settlement. Confirm <strong>Cash received</strong> only after physically collecting funds; no external PSP webhook is integrated.
    </DemoModeNotice>
    <form onSubmit={createRequest} className="surface-card grid gap-4 p-5 md:grid-cols-[1fr_1fr_1fr_auto] md:items-end" aria-label="Create payment request">
      <label className="form-field"><span>Amount (INR)</span><input required min="0.01" step="0.01" type="number" value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} /></label>
      <label className="form-field"><span>Customer</span><select required value={form.customer} onChange={(e) => setForm({ amount: form.amount, customer: e.target.value, invoice: '' })}><option value="">Select customer</option>{customers.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
      <label className="form-field"><span>Invoice</span><select required value={form.invoice} disabled={!form.customer} onChange={(e) => setForm({ ...form, invoice: e.target.value })}><option value="">{form.customer ? 'Select invoice' : 'Select a customer first'}</option>{customerInvoices.map((i) => <option key={i.id} value={i.id}>{i.invoice_number} · {money(i.outstanding_amount ?? i.total_amount)}</option>)}</select>{form.customer && customerInvoices.length === 0 && <small>No invoices found for this customer.</small>}</label>
      <button className="button-primary" disabled={busy || !form.customer || !form.invoice || !form.amount}><Plus size={16} />{busy ? 'Saving…' : 'Create request'}</button>
    </form>
    {error && <div className="state-error" role="alert">{error} <button className="button-secondary" onClick={load}>Retry</button></div>}
    <div className="surface-card overflow-hidden"><div className="table-scroll"><table className="data-table"><thead><tr><th>Reference</th><th>Amount</th><th>Status</th><th>Created</th><th>Expires</th><th>Actions</th></tr></thead><tbody>
      {loading ? <tr><td colSpan="6">Loading payment requests…</td></tr> : requests.length === 0 ? <tr><td colSpan="6" className="empty-cell">No payment requests yet.</td></tr> : requests.map((item) => <tr key={item.id}><td className="font-medium">{item.reference}</td><td>{money(item.amount)}</td><td><StatusBadge status={item.status} /></td><td>{item.created_at ? new Date(item.created_at).toLocaleString() : '—'}</td><td>{item.expires_at ? new Date(item.expires_at).toLocaleString() : '—'}</td><td><div className="flex flex-wrap gap-2">{!['COMPLETED', 'CANCELLED', 'EXPIRED'].includes(item.status) && <><button className="button-secondary" disabled={busy} onClick={() => showQr(item)}><QrCode size={15} /> QR</button><button className="button-secondary" disabled={busy} onClick={() => confirmCash(item)} title="Record cash only after it has been received"><Banknote size={15} /> Cash received</button><button className="button-secondary" disabled={busy} onClick={() => cancelRequest(item.id)}><X size={15} /> Cancel</button></>}</div></td></tr>)}
    </tbody></table></div></div>
    <div className="surface-card"><PaginationControls page={page} count={pageInfo.count} hasPrevious={Boolean(pageInfo.previous)} hasNext={Boolean(pageInfo.next)} loading={loading} onPrevious={() => setPage((value) => Math.max(1, value - 1))} onNext={() => setPage((value) => value + 1)} /></div>
    {qr && <div className="dialog-backdrop" role="presentation" onMouseDown={(e) => e.target === e.currentTarget && setQr(null)}><section className="dialog-card max-w-md" role="dialog" aria-modal="true" aria-labelledby="qr-title"><div className="flex items-center justify-between"><h2 id="qr-title" className="text-lg font-semibold">Payment QR</h2><button className="icon-button" aria-label="Close QR" onClick={() => setQr(null)}><X size={18} /></button></div><p className="mt-1 text-sm text-slate-500">Request {qr.reference}. Payment is not confirmed by displaying this code.</p>{qr.qr_image_base64 && <img className="mx-auto my-5 h-56 w-56 object-contain" alt="Payment request QR code" src={qr.qr_image_base64.startsWith('data:') ? qr.qr_image_base64 : `data:image/png;base64,${qr.qr_image_base64}`} />}<label className="form-field"><span>UPI URI</span><textarea readOnly rows="3" value={qr.uri || ''} /></label></section></div>}
  </section>;
}
