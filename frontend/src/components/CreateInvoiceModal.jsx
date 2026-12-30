import React, { useEffect, useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { X, Loader2, FilePlus, Calendar, Plus, Trash2 } from 'lucide-react';
import axiosInstance, { getApiErrorMessage } from '../api/axios';
import { useToast } from '../context/ToastContext';
import { modalOverlayVariants, modalContentVariants } from '../styles/animations';
import { buildInvoicePayload } from '../utils/customerFinancials';
import { normalizeListResponse } from '../utils/apiResponse';

const blankItem = () => ({ name: '', description: '', quantity: '1', unit_price: '' });

export default function CreateInvoiceModal({ onClose, onSuccess, initialCustomerId = '', initialCustomerName = '' }) {
  const [customers, setCustomers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [formData, setFormData] = useState({ customer: initialCustomerId, invoice_number: '', due_date: '', notes: '', tax_amount: '0.00', discount_amount: '0.00', status: 'ISSUED' });
  const [items, setItems] = useState([blankItem()]);
  const { addToast } = useToast();

  useEffect(() => {
    axiosInstance.get('/customers/').then(({ data }) => setCustomers(normalizeListResponse(data)))
      .catch((requestError) => {
        const message = getApiErrorMessage(requestError, 'Failed to load customers.');
        setError(message);
        addToast(message, 'error');
      })
      .finally(() => setLoading(false));
  }, [addToast]);

  const changeForm = (event) => {
    setError('');
    setFormData((current) => ({ ...current, [event.target.name]: event.target.value }));
  };
  const changeItem = (index, field, value) => {
    setError('');
    setItems((current) => current.map((item, itemIndex) => itemIndex === index ? { ...item, [field]: value } : item));
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    if (!(initialCustomerId || formData.customer) || items.some((item) => !item.name.trim() || !(Number(item.quantity) > 0) || item.unit_price === '' || Number(item.unit_price) < 0)) {
      const message = 'Choose a customer and provide a name, positive quantity, and valid unit price for each item.';
      setError(message);
      addToast(message, 'error');
      return;
    }
    setError('');
    setSubmitting(true);
    try {
      await axiosInstance.post('/invoices/', buildInvoicePayload(initialCustomerId, formData, items));
      addToast(formData.status === 'DRAFT' ? 'Draft invoice created.' : 'Invoice issued successfully.', 'success');
      await onSuccess?.();
      onClose();
    } catch (requestError) {
      const message = getApiErrorMessage(requestError, 'Failed to create invoice.');
      setError(message);
      addToast(message, 'error');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AnimatePresence>
      <div className="fixed inset-0 z-[85] flex items-center justify-center p-3 sm:p-6">
        <motion.div variants={modalOverlayVariants} initial="hidden" animate="visible" exit="exit" onClick={submitting ? undefined : onClose} className="absolute inset-0 bg-gray-900/40 backdrop-blur-sm" />
        <motion.div variants={modalContentVariants} initial="hidden" animate="visible" exit="exit" className="relative bg-white rounded-2xl shadow-2xl w-full max-w-3xl overflow-hidden flex flex-col max-h-[92vh]">
          <header className="flex items-center justify-between p-5 border-b border-gray-100 bg-gray-50/50">
            <div className="flex items-center gap-3"><span className="w-10 h-10 rounded-full bg-brand-100 flex items-center justify-center text-brand-600"><FilePlus size={19} /></span><div><h2 className="text-xl font-bold text-gray-900">Create Invoice</h2><p className="text-sm text-gray-500">Add invoice items and choose draft or issued status.</p></div></div>
            <button onClick={onClose} disabled={submitting} className="p-2 text-gray-400 hover:text-gray-600 rounded-full" aria-label="Close"><X /></button>
          </header>
          <div className="flex-1 overflow-y-auto p-5 sm:p-6">
            {loading ? <div className="h-48 flex items-center justify-center"><Loader2 className="animate-spin text-brand-600" /></div> : (
              <form id="create-invoice-form" onSubmit={handleSubmit} className="space-y-5">
                {error && <div className="state-error" role="alert">{error}</div>}
                <div className="grid sm:grid-cols-2 gap-4">
                  <label className="space-y-1.5 text-sm font-semibold text-gray-700">Customer<select name="customer" value={formData.customer} onChange={changeForm} required disabled={Boolean(initialCustomerId)} className="w-full mt-1 px-3 py-2.5 border rounded-lg bg-white"><option value="">Select a customer</option>{initialCustomerId && !customers.some((customer) => customer.id === initialCustomerId) && <option value={initialCustomerId}>{initialCustomerName || 'Selected customer'}</option>}{customers.map((customer) => <option key={customer.id} value={customer.id}>{customer.name}</option>)}</select></label>
                  <label className="space-y-1.5 text-sm font-semibold text-gray-700">Invoice number<input name="invoice_number" value={formData.invoice_number} onChange={changeForm} placeholder="Generated automatically when blank" className="w-full mt-1 px-3 py-2.5 border rounded-lg" /></label>
                  <label className="space-y-1.5 text-sm font-semibold text-gray-700">Due date<div className="relative mt-1"><Calendar size={16} className="absolute left-3 top-3 text-gray-400" /><input type="date" name="due_date" value={formData.due_date} onChange={changeForm} className="w-full pl-9 pr-3 py-2.5 border rounded-lg" /></div></label>
                  <label className="space-y-1.5 text-sm font-semibold text-gray-700">Invoice status<select name="status" value={formData.status} onChange={changeForm} className="w-full mt-1 px-3 py-2.5 border rounded-lg bg-white"><option value="ISSUED">Issue invoice</option><option value="DRAFT">Save as draft</option></select></label>
                </div>
                <section className="space-y-3">
                  <div className="flex justify-between items-center"><h3 className="font-semibold text-gray-900">Items</h3><button type="button" onClick={() => setItems((current) => [...current, blankItem()])} className="button-secondary inline-flex items-center gap-1"><Plus size={15} /> Add item</button></div>
                  {items.map((item, index) => <div key={index} className="grid sm:grid-cols-[1.5fr_1fr_.7fr_1fr_auto] gap-2 p-3 border rounded-xl">
                    <input aria-label={`Item ${index + 1} name`} placeholder="Item name" value={item.name} onChange={(event) => changeItem(index, 'name', event.target.value)} required className="px-3 py-2 border rounded-lg" />
                    <input aria-label={`Item ${index + 1} description`} placeholder="Description" value={item.description} onChange={(event) => changeItem(index, 'description', event.target.value)} className="px-3 py-2 border rounded-lg" />
                    <input aria-label={`Item ${index + 1} quantity`} type="number" min="0.01" step="0.01" placeholder="Qty" value={item.quantity} onChange={(event) => changeItem(index, 'quantity', event.target.value)} required className="px-3 py-2 border rounded-lg" />
                    <input aria-label={`Item ${index + 1} unit price`} type="number" min="0" step="0.01" placeholder="Unit price" value={item.unit_price} onChange={(event) => changeItem(index, 'unit_price', event.target.value)} required className="px-3 py-2 border rounded-lg" />
                    <button type="button" aria-label={`Remove item ${index + 1}`} disabled={items.length === 1} onClick={() => setItems((current) => current.filter((_, itemIndex) => itemIndex !== index))} className="p-2 text-gray-500 disabled:opacity-30"><Trash2 size={17} /></button>
                  </div>)}
                </section>
                <div className="grid sm:grid-cols-2 gap-4">
                  <label className="text-sm font-semibold text-gray-700">Tax amount<input type="number" min="0" step="0.01" name="tax_amount" value={formData.tax_amount} onChange={changeForm} className="w-full mt-1 px-3 py-2.5 border rounded-lg" /></label>
                  <label className="text-sm font-semibold text-gray-700">Discount amount<input type="number" min="0" step="0.01" name="discount_amount" value={formData.discount_amount} onChange={changeForm} className="w-full mt-1 px-3 py-2.5 border rounded-lg" /></label>
                </div>
                <label className="block text-sm font-semibold text-gray-700">Notes<textarea name="notes" value={formData.notes} onChange={changeForm} rows="2" className="w-full mt-1 px-3 py-2.5 border rounded-lg" /></label>
                <p className="text-right text-sm text-gray-500">Tax, discount, and the final invoice total are validated and calculated by the backend when you save.</p>
              </form>
            )}
          </div>
          <footer className="p-5 border-t bg-gray-50/50 flex justify-end gap-3"><button type="button" disabled={submitting} onClick={onClose} className="button-secondary">Cancel</button><button type="submit" form="create-invoice-form" disabled={submitting || loading} className="button-primary inline-flex items-center gap-2">{submitting && <Loader2 size={16} className="animate-spin" />}{formData.status === 'DRAFT' ? 'Save draft' : 'Create and issue'}</button></footer>
        </motion.div>
      </div>
    </AnimatePresence>
  );
}
