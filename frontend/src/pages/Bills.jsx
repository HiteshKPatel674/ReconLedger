import { useCallback, useEffect, useState } from 'react';
import { FileUp, ScanLine, CheckCircle2, FilePlus2, Pencil, Plus, Save, Trash2, X } from 'lucide-react';
import axiosInstance, { getApiErrorMessage } from '../api/axios';
import { useToast } from '../context/ToastContext';
import PageHeader from '../components/ui/PageHeader';
import StatusBadge from '../components/ui/StatusBadge';
import PaginationControls from '../components/ui/PaginationControls';
import DemoModeNotice from '../components/ui/DemoModeNotice';
import { normalizePageResponse } from '../utils/apiResponse';

const MAX_FILE_BYTES = 10 * 1024 * 1024;
const allowedExtensions = ['jpg', 'jpeg', 'png', 'webp'];
const extractedValue = (value) => (value && typeof value === 'object' ? value.value ?? '' : value ?? '');
const safeBillError = (value) => {
  const message = String(value || '');
  return /<!doctype\s+html|<(?:html|body|table|tr|td|pre)\b|&lt;!doctype|&lt;(?:html|body|table|tr|td|pre)\b|traceback \(most recent call last\)|settings\.py|DJANGO_SETTINGS_MODULE|SECRET_KEY|ALLOWED_HOSTS/i.test(message)
    ? 'Bill processing failed. Check the image and retry. If it continues, contact support.'
    : message;
};
const correctionDraft = (bill) => {
  const data = bill.extracted_data || {};
  return {
    invoice_number: String(extractedValue(data.invoice_number)),
    total_amount: String(extractedValue(data.total_amount)),
    tax_amount: String(extractedValue(data.tax_amount) || '0.00'),
    discount_amount: String(extractedValue(data.discount_amount) || '0.00'),
    currency: data.currency || 'INR',
    customer: bill.customer || '',
    items: (data.items || []).map((item) => ({ name: item.name || '', quantity: String(item.quantity || '1'), unit_price: String(item.unit_price || '0') })),
  };
};

export default function Bills() {
  const { addToast } = useToast();
  const [bills, setBills] = useState([]);
  const [pageInfo, setPageInfo] = useState({ count: 0, next: null, previous: null });
  const [page, setPage] = useState(1);
  const [customers, setCustomers] = useState([]);
  const [selectedFile, setSelectedFile] = useState(null);
  const [customerId, setCustomerId] = useState('');
  const [busyId, setBusyId] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [editingBillId, setEditingBillId] = useState('');
  const [draft, setDraft] = useState(null);

  const load = useCallback(async () => {
    try {
      const [billResponse, customerResponse] = await Promise.all([axiosInstance.get('/bills/', { params: { page } }), axiosInstance.get('/customers/')]);
      const normalized = normalizePageResponse(billResponse.data);
      setBills(normalized.results); setPageInfo(normalized); setCustomers(normalizePageResponse(customerResponse.data).results); setError('');
    } catch (err) { setBills([]); setPageInfo({ count: 0, next: null, previous: null }); setCustomers([]); setError(getApiErrorMessage(err, 'Unable to load bills.')); }
  }, [page]);
  useEffect(() => { load(); }, [load]);

  function chooseFile(file) {
    if (!file) { setSelectedFile(null); return; }
    const extension = file.name.split('.').pop()?.toLowerCase();
    if (!allowedExtensions.includes(extension)) { addToast('Choose a JPEG, PNG, or WebP image.', 'error'); return; }
    if (file.size > MAX_FILE_BYTES) { addToast('Image must be 10 MB or smaller.', 'error'); return; }
    setSelectedFile(file);
  }

  async function upload(event) {
    event.preventDefault(); if (!selectedFile) return;
    setBusy(true);
    const data = new FormData(); data.append('image', selectedFile); if (customerId) data.append('customer', customerId);
    try { await axiosInstance.post('/bills/', data); setSelectedFile(null); addToast('Bill uploaded. Extraction has not run yet.', 'success'); await load(); }
    catch (err) { addToast(getApiErrorMessage(err, 'Bill upload failed.'), 'error'); }
    finally { setBusy(false); }
  }

  async function action(bill, name) {
    setBusyId(bill.id);
    try {
      const { data } = await axiosInstance.post(`/bills/${bill.id}/${name}/`);
      if (name === 'create_invoice') addToast(`Invoice ${data.invoice_number} created.`, 'success');
      else if (name === 'validate') addToast('Bill passed the backend validation checks.', 'success');
      else addToast('Extraction completed. Review the extracted values before continuing.', 'success');
      await load();
    } catch (err) {
      const details = err?.response?.data?.errors;
      const message = Array.isArray(details) ? details.join(' ') : getApiErrorMessage(err, 'Bill action failed.');
      addToast(message, 'error'); await load();
    } finally { setBusyId(''); }
  }

  function startReview(bill) {
    setEditingBillId(bill.id);
    setDraft(correctionDraft(bill));
  }

  async function saveCorrections(event, bill) {
    event.preventDefault();
    setBusyId(bill.id);
    try {
      await axiosInstance.patch(`/bills/${bill.id}/review/`, {
        invoice_number: draft.invoice_number,
        total_amount: draft.total_amount,
        tax_amount: draft.tax_amount || '0.00',
        discount_amount: draft.discount_amount || '0.00',
        currency: draft.currency,
        customer: draft.customer || null,
        items: draft.items,
      });
      setEditingBillId(''); setDraft(null);
      addToast('Corrections saved. Validate the reviewed bill before creating an invoice.', 'success');
      await load();
    } catch (requestError) {
      addToast(getApiErrorMessage(requestError, 'Could not save bill corrections.'), 'error');
    } finally { setBusyId(''); }
  }

  function updateDraftItem(index, field, value) {
    setDraft((current) => ({ ...current, items: current.items.map((item, itemIndex) => itemIndex === index ? { ...item, [field]: value } : item) }));
  }

  return <section className="space-y-6">
    <PageHeader title="Bills & OCR review" description="Upload a bill image, inspect extracted information, and validate it before invoice creation." />
    <DemoModeNotice title="Local OCR">
      Bill extraction uses <strong>EasyOCR</strong> locally (it does <strong>not</strong> require Ollama). Handwritten text may be misread — low-confidence extractions (&lt;50%) require manual review before validation. Original images and OCR snapshots are preserved.
    </DemoModeNotice>
    <form onSubmit={upload} className="surface-card grid gap-4 p-5 md:grid-cols-[1fr_1fr_auto] md:items-end">
      <label className="form-field"><span>Bill image (JPEG, PNG or WebP; max 10 MB)</span><input type="file" accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp" onChange={(e) => chooseFile(e.target.files?.[0])} />{selectedFile && <small>{selectedFile.name}</small>}</label>
      <label className="form-field"><span>Customer (optional)</span><select value={customerId} onChange={(e) => setCustomerId(e.target.value)}><option value="">Assign later</option>{customers.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
      <button className="button-primary" disabled={!selectedFile || busy}><FileUp size={16} />{busy ? 'Uploading…' : 'Upload bill'}</button>
    </form>
    {error && <div className="state-error" role="alert">{error}<button className="button-secondary" onClick={load}>Retry</button></div>}
    <div className="grid gap-4">{bills.length === 0 ? <div className="surface-card empty-cell">No uploaded bills yet.</div> : bills.map((bill) => { const needsManualReview = bill.confidence_score != null && bill.confidence_score < 50 && !bill.extracted_data?.manual_review; return <article key={bill.id} className="surface-card p-5">
      <div className="flex flex-wrap items-start justify-between gap-3"><div><div className="flex items-center gap-2"><h2 className="font-semibold text-slate-900">Bill {String(bill.id).slice(0, 8)}</h2><StatusBadge status={bill.status} /></div><p className="mt-1 text-xs text-slate-500">Uploaded {bill.created_at ? new Date(bill.created_at).toLocaleString() : 'date unavailable'}{bill.confidence_score != null ? ` · Extraction confidence ${bill.confidence_score}%` : ''}</p></div><div className="flex flex-wrap gap-2">
        {['UPLOADED', 'FAILED', 'PROCESSING'].includes(bill.status) && <button className="button-secondary" disabled={busyId === bill.id} onClick={() => action(bill, 'extract')}><ScanLine size={15} />Extract</button>}
        {['EXTRACTED', 'REVIEW_REQUIRED'].includes(bill.status) && !needsManualReview && <button className="button-secondary" disabled={busyId === bill.id} onClick={() => action(bill, 'validate')}><CheckCircle2 size={15} />Validate</button>}
        {bill.status === 'VALIDATED' && <button className="button-primary" disabled={busyId === bill.id} onClick={() => action(bill, 'create_invoice')}><FilePlus2 size={15} />Create invoice</button>}
      </div></div>
      {bill.error_info && <p className="mt-3 rounded-lg bg-red-50 p-3 text-sm text-red-700">{safeBillError(bill.error_info)}</p>}
      {needsManualReview && <p className="mt-3 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900"><strong>Low OCR confidence ({bill.confidence_score}%).</strong> Correct the fields against the original bill before validation. This extraction is too uncertain to approve automatically.</p>}
      {Array.isArray(bill.extracted_data?.warnings) && bill.extracted_data.warnings.length > 0 && ['EXTRACTED', 'REVIEW_REQUIRED'].includes(bill.status) && <ul className="mt-3 list-disc space-y-1 rounded-lg border border-slate-200 bg-slate-50 py-2.5 pl-7 pr-3 text-xs text-slate-700">{bill.extracted_data.warnings.map((warning, idx) => <li key={idx}>{warning}</li>)}</ul>}
      {bill.extracted_data && Object.keys(bill.extracted_data).length > 0 && ['EXTRACTED', 'REVIEW_REQUIRED'].includes(bill.status) && <div className="mt-4 grid gap-4 rounded-xl border border-slate-200 bg-slate-50/70 p-4 lg:grid-cols-[minmax(0,260px)_1fr]">
        {bill.image ? (
          <div className="overflow-hidden rounded-lg border border-slate-200 bg-white p-2">
            <img src={bill.image} alt={`Uploaded bill ${String(bill.id).slice(0, 8)}`} className="max-h-72 w-full rounded object-contain" />
            <p className="mt-1.5 text-center text-[10px] font-medium text-slate-400">Original uploaded image</p>
          </div>
        ) : (
          <div className="flex items-center justify-center rounded-lg border border-dashed border-slate-200 bg-white p-6 text-center text-xs text-slate-400">
            No image preview available
          </div>
        )}
        <div className="min-w-0">
        <div className="flex flex-wrap items-center justify-between gap-2"><div><h3 className="text-sm font-semibold text-slate-800">Review extracted fields</h3><p className="mt-1 text-xs text-slate-600">Check the original image. OCR can misread handwriting; corrections are saved with the original OCR snapshot retained.</p></div>{editingBillId !== bill.id && <button className="button-secondary" onClick={() => startReview(bill)}><Pencil size={14} />Correct fields</button>}</div>
        {editingBillId === bill.id && draft && <form className="mt-4 space-y-4" onSubmit={(event) => saveCorrections(event, bill)}>
          <div className="grid gap-3 sm:grid-cols-2"><label className="form-field">Invoice number<input required maxLength="50" value={draft.invoice_number} onChange={(event) => setDraft({ ...draft, invoice_number: event.target.value })} /></label><label className="form-field">Customer<select value={draft.customer} onChange={(event) => setDraft({ ...draft, customer: event.target.value })}><option value="">Choose customer</option>{customers.map((customer) => <option key={customer.id} value={customer.id}>{customer.name}</option>)}</select></label></div>
          <div className="space-y-2">{draft.items.map((item, index) => <div key={index} className="grid gap-2 rounded-lg border border-slate-200 bg-white p-3 sm:grid-cols-[1.5fr_.7fr_1fr_auto] sm:items-end"><label className="form-field">Item description<input required maxLength="255" value={item.name} onChange={(event) => updateDraftItem(index, 'name', event.target.value)} /></label><label className="form-field">Quantity<input type="number" required min="0.01" step="0.01" value={item.quantity} onChange={(event) => updateDraftItem(index, 'quantity', event.target.value)} /></label><label className="form-field">Unit price (INR)<input type="number" required min="0" step="0.01" value={item.unit_price} onChange={(event) => updateDraftItem(index, 'unit_price', event.target.value)} /></label><button type="button" className="button-secondary" aria-label={`Remove item ${index + 1}`} disabled={draft.items.length <= 1} onClick={() => setDraft({ ...draft, items: draft.items.filter((_, itemIndex) => itemIndex !== index) })}><Trash2 size={14} /></button></div>)}</div>
          <button type="button" className="button-secondary" onClick={() => setDraft({ ...draft, items: [...draft.items, { name: '', quantity: '1', unit_price: '0' }] })}><Plus size={14} />Add item</button>
          <div className="grid gap-3 sm:grid-cols-4"><label className="form-field">Tax (INR)<input type="number" min="0" step="0.01" value={draft.tax_amount} onChange={(event) => setDraft({ ...draft, tax_amount: event.target.value })} /></label><label className="form-field">Discount (INR)<input type="number" min="0" step="0.01" value={draft.discount_amount} onChange={(event) => setDraft({ ...draft, discount_amount: event.target.value })} /></label><label className="form-field">Invoice total (INR)<input type="number" required min="0.01" step="0.01" value={draft.total_amount} onChange={(event) => setDraft({ ...draft, total_amount: event.target.value })} /></label><label className="form-field">Currency<input required maxLength="10" value={draft.currency} onChange={(event) => setDraft({ ...draft, currency: event.target.value.toUpperCase() })} /></label></div>
          <p className="text-xs text-slate-600">The server recomputes the subtotal from item quantity and price and checks the total against tax and discount. Saving corrections does not create an invoice.</p>
          <div className="flex flex-wrap gap-2"><button className="button-primary" disabled={busyId === bill.id}><Save size={14} />{busyId === bill.id ? 'Saving…' : 'Save corrections'}</button><button type="button" className="button-secondary" onClick={() => { setEditingBillId(''); setDraft(null); }}><X size={14} />Discard</button></div>
        </form>}
        {editingBillId !== bill.id && <details className="mt-3"><summary className="cursor-pointer text-xs font-medium text-slate-600">View original OCR text</summary><pre className="mt-2 max-h-60 overflow-auto whitespace-pre-wrap break-words rounded-lg border border-slate-200 bg-white p-3 text-xs text-slate-700">{String(bill.extracted_data.raw_text || 'No raw OCR text was returned.')}</pre></details>}
        </div>
      </div>}
      {bill.invoice && <p className="mt-3 text-sm text-emerald-700">Linked invoice: {bill.invoice}</p>}
    </article>; })}<div className="surface-card"><PaginationControls page={page} count={pageInfo.count} hasPrevious={Boolean(pageInfo.previous)} hasNext={Boolean(pageInfo.next)} onPrevious={() => setPage((value) => Math.max(1, value - 1))} onNext={() => setPage((value) => value + 1)} /></div></div>
  </section>;
}
