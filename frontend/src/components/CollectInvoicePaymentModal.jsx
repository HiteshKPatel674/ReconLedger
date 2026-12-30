import { useEffect, useState } from 'react';
import { X, Loader2, Banknote } from 'lucide-react';
import axiosInstance, { getApiErrorMessage } from '../api/axios';
import { useToast } from '../context/ToastContext';
import { invoiceCollectionSummary, validateCollectionAmount } from '../utils/customerFinancials';

const currency = (value) => new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR' }).format(Number(value || 0));
const makeIdempotencyKey = () => globalThis.crypto?.randomUUID?.() || `collect-${Date.now()}-${Math.random().toString(16).slice(2)}`;

export default function CollectInvoicePaymentModal({ invoice, customerName = '', onClose, onSuccess }) {
  const [amount, setAmount] = useState('');
  const [method, setMethod] = useState('CASH');
  const [idempotencyKey, setIdempotencyKey] = useState(makeIdempotencyKey);
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const { addToast } = useToast();
  const { outstandingAmount: outstanding, receivedAmount: received, defaultAmount } = invoiceCollectionSummary(invoice);
  const resolvedCustomerName = customerName || invoice?.customer_name || invoice?.customer_detail?.name || '—';

  useEffect(() => {
    setAmount(defaultAmount);
    setError('');
  }, [invoice?.id, defaultAmount]);
  if (!invoice) return null;

  const submit = async (event) => {
    event.preventDefault();
    const validationError = validateCollectionAmount(amount, invoice.outstanding ?? invoice.outstanding_amount ?? defaultAmount);
    if (validationError) {
      setError(validationError);
      addToast(validationError, 'error');
      return;
    }
    setError('');
    setSaving(true);
    try {
      await axiosInstance.post(`/invoices/${invoice.id}/collect/`, { amount, payment_method: method, idempotency_key: idempotencyKey });
      addToast('Payment recorded against the selected invoice.', 'success');
      await onSuccess?.();
      onClose();
    } catch (requestError) {
      const message = getApiErrorMessage(requestError, 'Unable to record this collection.');
      setError(message);
      addToast(message, 'error');
    } finally { setSaving(false); }
  };

  return <div className="fixed inset-0 z-[90] flex items-center justify-center p-3 sm:p-6" role="presentation">
    <button className="absolute inset-0 bg-gray-950/40" onClick={saving ? undefined : onClose} aria-label="Close payment form" />
    <form onSubmit={submit} role="dialog" aria-modal="true" aria-labelledby="collect-payment-title" className="relative bg-white rounded-2xl shadow-2xl w-full max-w-lg p-6 space-y-5">
      <header className="flex justify-between items-start"><div className="flex gap-3"><span className="p-2 rounded-xl bg-emerald-50 text-emerald-700"><Banknote /></span><div><h2 id="collect-payment-title" className="text-xl font-bold text-gray-900">Collect payment</h2><p className="text-sm text-gray-500">{resolvedCustomerName} · {invoice.invoice_number}</p></div></div><button type="button" onClick={onClose} disabled={saving} aria-label="Close"><X /></button></header>
      <div className="grid grid-cols-3 gap-3 text-sm"><div className="rounded-xl bg-gray-50 p-3"><span className="text-gray-500 text-xs">Invoice</span><b className="block mt-1 text-gray-900">{currency(invoice.total_amount)}</b></div><div className="rounded-xl bg-gray-50 p-3"><span className="text-gray-500 text-xs">Already received</span><b className="block mt-1 text-emerald-700">{currency(received)}</b></div><div className="rounded-xl bg-amber-50 p-3"><span className="text-amber-800 text-xs">Outstanding</span><b className="block mt-1 text-amber-900">{currency(outstanding)}</b></div></div>
      {error && <div className="state-error" role="alert">{error}</div>}
      <label className="block text-sm font-semibold text-gray-700">Payment method<select value={method} onChange={(event) => { setMethod(event.target.value); setError(''); setIdempotencyKey(makeIdempotencyKey()); }} className="w-full mt-1 px-3 py-2.5 border rounded-lg bg-white"><option value="CASH">Cash received</option><option value="UPI">UPI already received</option><option value="CARD">Card already received</option><option value="BANK">Bank transfer received</option><option value="OTHER">Other</option></select></label>
      <label className="block text-sm font-semibold text-gray-700">Collection amount (INR)<input autoFocus type="number" min="0.01" max={outstanding} step="0.01" value={amount} onChange={(event) => { setAmount(event.target.value); setError(''); setIdempotencyKey(makeIdempotencyKey()); }} className="w-full mt-1 px-3 py-2.5 border rounded-lg" required /></label>
      <p className="text-xs text-gray-500">This records money the merchant confirms was already received. It does not initiate a UPI or card charge. The backend revalidates the remaining balance before recording.</p>
      <footer className="flex justify-end gap-3"><button type="button" disabled={saving} onClick={onClose} className="button-secondary">Cancel</button><button disabled={saving || outstanding <= 0} className="button-primary inline-flex items-center gap-2">{saving && <Loader2 size={16} className="animate-spin" />}Record payment</button></footer>
    </form>
  </div>;
}
