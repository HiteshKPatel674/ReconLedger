import React, { useState, useEffect, useCallback } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { X, Loader2, User, Edit2, Save, Plus, Banknote } from 'lucide-react';
import axiosInstance, { getApiErrorMessage } from '../api/axios';
import { useToast } from '../context/ToastContext';
import { modalOverlayVariants, modalContentVariants } from '../styles/animations';
import StatusBadge from './ui/StatusBadge';
import InvoiceDetailModal from './InvoiceDetailModal';
import CreateInvoiceModal from './CreateInvoiceModal';
import CollectInvoicePaymentModal from './CollectInvoicePaymentModal';

export default function CustomerDetailModal({ customerId, onClose, onSuccess }) {
  const [customer, setCustomer] = useState(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [saving, setSaving] = useState(false);
  const [isEditing, setIsEditing] = useState(false);
  const [selectedInvoiceId, setSelectedInvoiceId] = useState(null);
  const [showCreateInvoice, setShowCreateInvoice] = useState(false);
  const [collectInvoice, setCollectInvoice] = useState(null);
  const { addToast } = useToast();

  const [formData, setFormData] = useState({
    name: '',
    phone_number: '',
    email: '',
    notes: ''
  });

  const fetchCustomer = useCallback(async () => {
    try {
      setLoading(true);
      setLoadError('');
      const res = await axiosInstance.get(`/customers/${customerId}/`);
      setCustomer(res.data);
      setFormData({
        name: res.data.name || '',
        phone_number: res.data.phone_number || '',
        email: res.data.email || '',
        notes: res.data.notes || ''
      });
    } catch (err) {
      const message = getApiErrorMessage(err, 'Failed to load customer details.');
      setLoadError(message);
      addToast(message, 'error');
    } finally {
      setLoading(false);
    }
  }, [customerId, addToast]);

  useEffect(() => {
    if (customerId) void fetchCustomer();
  }, [customerId, fetchCustomer]);

  const handleChange = (e) => {
    const { name, value } = e.target;
    setFormData(prev => ({ ...prev, [name]: value }));
  };

  const handleSubmit = async (e) => {
    if (e && e.preventDefault) e.preventDefault();
    if (!formData.name.trim()) {
      addToast('Customer name is required', 'error');
      return;
    }

    setSaving(true);
    try {
      const res = await axiosInstance.patch(`/customers/${customerId}/`, formData);
      setCustomer(res.data);
      // HARD REFRESH: Ensures deeply nested/annotated data is correct
      await fetchCustomer();
      setIsEditing(false);
      addToast('Customer updated successfully', 'success');
      if (onSuccess) onSuccess();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Failed to update customer', 'error');
    } finally {
      setSaving(false);
    }
  };

  if (!customerId) return null;

  return (
    <AnimatePresence>
      <div className="fixed inset-0 z-[80] flex items-center justify-center p-3 sm:p-6">
        <motion.div 
          variants={modalOverlayVariants}
          initial="hidden"
          animate="visible"
          exit="exit"
          onClick={!isEditing ? onClose : undefined}
          className="absolute inset-0 bg-gray-900/40 backdrop-blur-sm"
        />

        <motion.div 
          variants={modalContentVariants}
          initial="hidden"
          animate="visible"
          exit="exit"
          className="relative bg-white rounded-2xl shadow-2xl w-full max-w-2xl overflow-hidden flex flex-col max-h-[90dvh]"
        >
          {/* Header */}
          <div className="flex items-center justify-between p-5 sm:p-6 border-b border-gray-100 bg-gray-50/50">
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 rounded-full bg-brand-100 flex items-center justify-center text-brand-600">
                <User className="w-5 h-5" />
              </div>
              <div>
                <h2 className="text-xl font-bold text-gray-900">
                  {isEditing ? 'Edit Customer' : 'Customer Details'}
                </h2>
                <p className="text-sm text-gray-500 mt-0.5">
                  {isEditing ? 'Update customer information' : 'View customer information'}
                </p>
              </div>
            </div>
            <button 
              onClick={onClose}
              className="p-2 text-gray-400 hover:text-gray-600 hover:bg-gray-100 rounded-full transition-colors"
            >
              <X className="w-5 h-5" />
            </button>
          </div>

          {/* Body */}
          <div className="flex-1 overflow-y-auto p-5 sm:p-6">
            {loading ? (
              <div className="flex flex-col items-center justify-center h-48 space-y-4">
                <Loader2 className="w-8 h-8 text-brand-500 animate-spin" />
                <p className="text-sm text-gray-500 font-medium">Loading customer...</p>
              </div>
            ) : loadError ? (
              <div className="state-error" role="alert">
                <span>{loadError}</span>
                <button type="button" className="button-secondary" onClick={fetchCustomer}>Retry</button>
              </div>
            ) : !customer ? (
              <div className="flex flex-col items-center justify-center h-48">
                <p className="text-red-500 text-sm font-medium">Customer not found.</p>
              </div>
            ) : isEditing ? (
              <div id="edit-customer-form" className="space-y-5">
                <div className="space-y-1.5">
                  <label className="text-sm font-semibold text-gray-700">Name <span className="text-red-500">*</span></label>
                  <input
                    type="text"
                    name="name"
                    value={formData.name}
                    onChange={handleChange}
                    autoComplete="off"
                    required
                    className="w-full px-4 py-2.5 bg-gray-50 border border-gray-200 rounded-lg focus:bg-white focus:ring-2 focus:ring-brand-500/20 focus:border-brand-500 transition-all text-sm outline-none"
                  />
                </div>
                <div className="grid grid-cols-2 gap-4">
                  <div className="space-y-1.5">
                    <label className="text-sm font-semibold text-gray-700">Email</label>
                    <input
                      type="email"
                      name="email"
                      value={formData.email}
                      onChange={handleChange}
                      autoComplete="off"
                      className="w-full px-4 py-2.5 bg-gray-50 border border-gray-200 rounded-lg focus:bg-white focus:ring-2 focus:ring-brand-500/20 focus:border-brand-500 transition-all text-sm outline-none"
                    />
                  </div>
                  <div className="space-y-1.5">
                    <label className="text-sm font-semibold text-gray-700">Phone</label>
                    <input
                      type="tel"
                      name="phone_number"
                      value={formData.phone_number}
                      onChange={handleChange}
                      autoComplete="off"
                      className="w-full px-4 py-2.5 bg-gray-50 border border-gray-200 rounded-lg focus:bg-white focus:ring-2 focus:ring-brand-500/20 focus:border-brand-500 transition-all text-sm outline-none"
                    />
                  </div>
                </div>
                <div className="space-y-1.5">
                  <label className="text-sm font-semibold text-gray-700">Notes</label>
                  <textarea
                    name="notes"
                    value={formData.notes}
                    onChange={handleChange}
                    rows="3"
                    className="w-full px-4 py-2.5 bg-gray-50 border border-gray-200 rounded-lg focus:bg-white focus:ring-2 focus:ring-brand-500/20 focus:border-brand-500 transition-all text-sm outline-none resize-none"
                  ></textarea>
                </div>
              </div>
            ) : (
              <div className="space-y-6">
                <div className="bg-gray-50 border border-gray-100 rounded-xl p-5 shadow-sm space-y-4">
                  <div>
                    <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-1">Name</h3>
                    <p className="text-base font-medium text-gray-900">{customer.name}</p>
                  </div>
                  <div className="grid grid-cols-2 gap-4">
                    <div>
                      <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-1">Email</h3>
                      <p className="text-sm font-medium text-gray-900">{customer.email || 'N/A'}</p>
                    </div>
                    <div>
                      <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-1">Phone</h3>
                      <p className="text-sm font-medium text-gray-900">{customer.phone_number || 'N/A'}</p>
                    </div>
                  </div>
                  <div>
                    <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-1">Notes</h3>
                    <p className="text-sm text-gray-700 whitespace-pre-wrap">{customer.notes || 'None'}</p>
                  </div>
                  <div>
                    <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-1">Added On</h3>
                    <p className="text-sm text-gray-500 font-mono">
                      {new Date(customer.created_at).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })}
                    </p>
                  </div>
                </div>

                {/* Financial Summary */}
                <div className="bg-white border border-gray-200 rounded-xl p-5 shadow-sm space-y-4">
                  <div className="flex items-center justify-between mb-2">
                    <h3 className="text-sm font-bold text-gray-900">Financial Summary</h3>
                    <span className={`px-2.5 py-1 text-xs font-semibold rounded-full ${
                      customer.payment_status === 'NO PENDING' 
                        ? 'bg-green-100 text-green-700' 
                        : 'bg-orange-100 text-orange-700'
                    }`}>
                      {customer.payment_status}
                    </span>
                  </div>
                  <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-4">
                    <div>
                      <h4 className="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-1">Total Invoiced</h4>
                      <p className="text-base font-semibold text-gray-900">₹{parseFloat(customer.total_invoiced || 0).toLocaleString('en-IN', { minimumFractionDigits: 2 })}</p>
                    </div>
                    <div>
                      <h4 className="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-1" title="Gross captured receipts (including unapplied)">Total Received</h4>
                      <p className="text-base font-semibold text-gray-900">₹{parseFloat(customer.total_received || 0).toLocaleString('en-IN', { minimumFractionDigits: 2 })}</p>
                    </div>
                    <div>
                      <h4 className="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-1" title="Successfully applied to invoices net of applied refunds">Net Applied</h4>
                      <p className="text-base font-semibold text-emerald-700">₹{parseFloat(customer.net_applied || 0).toLocaleString('en-IN', { minimumFractionDigits: 2 })}</p>
                    </div>
                    <div>
                      <h4 className="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-1" title="Outstanding Invoice Amount">Outstanding</h4>
                      <p className="text-base font-semibold text-red-600">₹{parseFloat(customer.outstanding_amount || 0).toLocaleString('en-IN', { minimumFractionDigits: 2 })}</p>
                    </div>
                    <div>
                      <h4 className="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-1">Overdue</h4>
                      <p className="text-base font-semibold text-amber-700">₹{parseFloat(customer.overdue_amount || 0).toLocaleString('en-IN', { minimumFractionDigits: 2 })}</p>
                    </div>
                    <div>
                      <h4 className="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-1">Unapplied</h4>
                      <p className="text-base font-semibold text-gray-700">₹{parseFloat(customer.unapplied_amount || 0).toLocaleString('en-IN', { minimumFractionDigits: 2 })}</p>
                    </div>
                    <div>
                      <h4 className="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-1">Refund Due</h4>
                      <p className="text-base font-semibold text-orange-600">₹{parseFloat(customer.refund_due || 0).toLocaleString('en-IN', { minimumFractionDigits: 2 })}</p>
                    </div>
                    <div>
                      <h4 className="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-1">Successful Refunds</h4>
                      <p className="text-base font-semibold text-gray-700">₹{parseFloat(customer.successful_refunds || 0).toLocaleString('en-IN', { minimumFractionDigits: 2 })}</p>
                    </div>
                    <div>
                      <h4 className="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-1">Invoices</h4>
                      <p className="text-base font-semibold text-gray-900">{customer.invoices?.length || 0}</p>
                    </div>
                    <div>
                      <h4 className="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-1">Successful payments</h4>
                      <p className="text-base font-semibold text-gray-900">{customer.successful_payment_count || 0}</p>
                    </div>
                  </div>
                </div>

                {/* Invoices History */}
                {customer.invoices && customer.invoices.length > 0 && (
                  <div className="bg-white border border-gray-200 rounded-xl overflow-hidden shadow-sm">
                    <div className="p-4 border-b border-gray-100 bg-gray-50 flex items-center justify-between">
                      <h3 className="text-sm font-bold text-gray-900">Invoices</h3>
                    </div>
                    <div className="overflow-x-auto">
                      <table className="w-full text-left text-sm whitespace-nowrap">
                        <thead className="bg-white border-b border-gray-100">
                          <tr>
                            <th className="px-4 py-3 font-semibold text-gray-600">Invoice Number</th>
                            <th className="px-4 py-3 font-semibold text-gray-600">Created</th>
                            <th className="px-4 py-3 font-semibold text-gray-600">Amount</th>
                            <th className="px-4 py-3 font-semibold text-gray-600">Paid</th>
                            <th className="px-4 py-3 font-semibold text-gray-600">Invoice status</th>
                            <th className="px-4 py-3 font-semibold text-gray-600">Payment status</th>
                            <th className="px-4 py-3 font-semibold text-gray-600">Due Date</th>
                            <th className="px-4 py-3 font-semibold text-gray-600 text-right">Pending</th>
                            <th className="px-4 py-3 font-semibold text-gray-600 text-right">Action</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-gray-50">
                          {customer.invoices.map((inv) => (
                            <tr 
                              key={inv.id} 
                              className="hover:bg-gray-50/50 transition-colors cursor-pointer group"
                              onClick={() => setSelectedInvoiceId(inv.id)}
                            >
                              <td className="px-4 py-3 font-medium text-gray-900 group-hover:text-brand-600 transition-colors">{inv.invoice_number}</td>
                              <td className="px-4 py-3 text-gray-600">{inv.created_at ? new Date(inv.created_at).toLocaleDateString() : '—'}</td>
                              <td className="px-4 py-3 text-gray-600">₹{parseFloat(inv.total_amount || 0).toLocaleString('en-IN')}</td>
                              <td className="px-4 py-3 text-green-600">₹{parseFloat(inv.net_applied || 0).toLocaleString('en-IN')}</td>
                              <td className="px-4 py-3">
                                <StatusBadge status={inv.status} />
                              </td>
                              <td className="px-4 py-3">
                                {inv.payment_status === 'NOT_APPLICABLE' ? <span className="text-xs text-gray-400">—</span> : <StatusBadge status={inv.payment_status} />}
                              </td>
                              <td className="px-4 py-3 text-gray-600">{inv.due_date || '-'}</td>
                              <td className="px-4 py-3 text-right font-medium text-gray-900">
                                ₹{parseFloat(inv.outstanding || 0).toLocaleString('en-IN')}
                              </td>
                              <td className="px-4 py-3 text-right">
                                {Number(inv.outstanding) > 0 && !['DRAFT', 'CANCELLED'].includes(inv.status) && <button type="button" onClick={(event) => { event.stopPropagation(); setCollectInvoice(inv); }} className="inline-flex items-center gap-1 px-3 py-1.5 text-xs font-semibold bg-brand-50 text-brand-700 rounded-lg hover:bg-brand-100"><Banknote size={14} /> Collect</button>}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}

                <section className="bg-white border border-gray-200 rounded-xl overflow-hidden shadow-sm">
                  <div className="p-4 border-b border-gray-100 bg-gray-50"><h3 className="text-sm font-bold text-gray-900">Payment history</h3></div>
                  {customer.payments?.length ? <div className="overflow-x-auto"><table className="w-full text-left text-sm"><thead className="bg-white border-b"><tr><th className="p-3">Reference</th><th className="p-3">Amount</th><th className="p-3">Method</th><th className="p-3">Status</th><th className="p-3">Invoice / refund</th><th className="p-3">Date</th></tr></thead><tbody className="divide-y">{customer.payments.map((payment) => <tr key={payment.id}><td className="p-3 font-mono text-xs">{payment.transaction_reference}</td><td className="p-3">₹{Number(payment.amount).toLocaleString('en-IN', { minimumFractionDigits: 2 })}</td><td className="p-3">{payment.payment_method || payment.source}</td><td className="p-3"><StatusBadge status={payment.status} /></td><td className="p-3">{payment.invoice_number || 'Unlinked'}{payment.refund && <span className="block text-xs text-amber-700">Refund {payment.refund.status}: ₹{Number(payment.refund.amount).toLocaleString('en-IN', { minimumFractionDigits: 2 })}</span>}</td><td className="p-3 whitespace-nowrap">{payment.payment_timestamp ? new Date(payment.payment_timestamp).toLocaleString() : '—'}</td></tr>)}</tbody></table></div> : <p className="p-5 text-sm text-gray-500">No payment transactions recorded for this customer.</p>}
                </section>
              </div>
            )}
          </div>

          {/* Footer */}
          {!loading && customer && (
            <div className="p-5 sm:p-6 border-t border-gray-100 bg-gray-50/50 flex items-center justify-end gap-3">
              {isEditing ? (
                <>
                  <button
                    type="button"
                    onClick={() => {
                      setIsEditing(false);
                      setFormData({
                        name: customer.name || '',
                        phone_number: customer.phone_number || '',
                        email: customer.email || '',
                        notes: customer.notes || ''
                      });
                    }}
                    disabled={saving}
                    className="px-5 py-2.5 bg-white border border-gray-200 hover:bg-gray-50 text-gray-700 font-semibold rounded-xl transition-colors text-sm"
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    onClick={handleSubmit}
                    disabled={saving}
                    className="px-6 py-2.5 bg-brand-600 hover:bg-brand-700 text-white font-semibold rounded-xl flex items-center justify-center gap-2 transition-all shadow-sm shadow-brand-500/20 hover:shadow-md disabled:opacity-50 text-sm"
                  >
                    {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : <Save className="w-4 h-4" />}
                    Save Changes
                  </button>
                </>
              ) : (
                <>
                  <button type="button" onClick={() => setShowCreateInvoice(true)} className="px-4 py-2.5 bg-brand-600 hover:bg-brand-700 text-white font-semibold rounded-xl inline-flex items-center gap-2 text-sm"><Plus size={16} /> Create Invoice</button>
                  <button
                    type="button"
                    onClick={onClose}
                    className="px-5 py-2.5 bg-white border border-gray-200 hover:bg-gray-50 text-gray-700 font-semibold rounded-xl transition-colors text-sm"
                  >
                    Close
                  </button>
                  <button
                    type="button"
                    onClick={() => setIsEditing(true)}
                    className="px-6 py-2.5 bg-blue-600 hover:bg-blue-700 text-white font-semibold rounded-xl flex items-center justify-center gap-2 transition-all shadow-sm text-sm"
                  >
                    <Edit2 className="w-4 h-4" />
                    Edit Details
                  </button>
                </>
              )}
            </div>
          )}
        </motion.div>
      </div>

      {selectedInvoiceId && (
        <InvoiceDetailModal
          invoiceId={selectedInvoiceId}
          onClose={() => setSelectedInvoiceId(null)}
          onUpdated={async () => { await fetchCustomer(); onSuccess?.(); }}
        />
      )}
      {showCreateInvoice && <CreateInvoiceModal initialCustomerId={customerId} initialCustomerName={customer?.name} onClose={() => setShowCreateInvoice(false)} onSuccess={async () => { await fetchCustomer(); onSuccess?.(); }} />}
      {collectInvoice && <CollectInvoicePaymentModal invoice={collectInvoice} customerName={customer?.name} onClose={() => setCollectInvoice(null)} onSuccess={async () => { await fetchCustomer(); onSuccess?.(); }} />}
    </AnimatePresence>
  );
}
