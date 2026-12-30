import React, { useState, useEffect, useCallback } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { X, AlertTriangle, CheckCircle, RefreshCw } from 'lucide-react';
import axiosInstance, { getApiErrorMessage } from '../../api/axios';
import { modalOverlayVariants, modalContentVariants } from '../../styles/animations';

export default function SimulatePaymentModal({ isOpen, onClose, onSuccess, initialInvoiceId }) {
  const [invoices, setInvoices] = useState([]);
  const [formData, setFormData] = useState({
    amount: '',
    transaction_reference: '',
    status: 'SUCCESS',
    invoice: '',
    source: 'PAYMENT_GATEWAY',
    provider: 'internal_simulator',
    payment_method: 'UPI'
  });
  const [loading, setLoading] = useState(false);
  const [fetchingInvoices, setFetchingInvoices] = useState(false);
  const [error, setError] = useState('');

  const validProviders = {
    BANK: ['HDFC', 'ICICI', 'SBI', 'AXIS'],
    PAYMENT_GATEWAY: ['internal_simulator', 'Razorpay', 'Paytm'],
    MANUAL: ['manual_entry'],
    IMPORT: ['bank_statement_import'],
    CASH: ['manual_cash'],
    OTHER: ['other']
  };

  const fetchInvoices = useCallback(async () => {
    setFetchingInvoices(true);
    try {
      const res = await axiosInstance.get('/invoices/');
      const fetchedInvoices = res.data.results || res.data;
      setInvoices(fetchedInvoices);
      
      if (initialInvoiceId) {
        const inv = fetchedInvoices.find(i => i.id === initialInvoiceId);
        if (inv) {
          setFormData(prev => ({
            ...prev,
            invoice: inv.id,
            amount: inv.outstanding_amount !== undefined ? inv.outstanding_amount : inv.total_amount
          }));
        }
      }
    } catch (err) {
      console.error('Failed to fetch invoices:', err);
    } finally {
      setFetchingInvoices(false);
    }
  }, [initialInvoiceId]);

  const generateRandomRef = useCallback(() => {
    const randomStr = Math.random().toString(36).substring(2, 8).toUpperCase();
    setFormData(prev => ({ ...prev, transaction_reference: `SIM-TXN-${randomStr}` }));
  }, []);

  useEffect(() => {
    if (isOpen) {
      void fetchInvoices();
      generateRandomRef();
    } else {
      setFormData({
        amount: '',
        transaction_reference: '',
        status: 'SUCCESS',
        invoice: '',
        source: 'PAYMENT_GATEWAY',
        provider: 'internal_simulator',
        payment_method: 'UPI'
      });
      setError('');
    }
  }, [isOpen, fetchInvoices, generateRandomRef]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError('');

    try {
      const parsedAmount = parseFloat(formData.amount);
      if (formData.invoice) {
        const selectedInv = invoices.find(i => i.id === formData.invoice);
        if (selectedInv && selectedInv.outstanding_amount !== undefined) {
          if (parsedAmount > parseFloat(selectedInv.outstanding_amount)) {
            setError(`Amount exceeds the pending amount (₹${selectedInv.outstanding_amount}). Overpayments are not supported in this simulator.`);
            setLoading(false);
            return;
          }
        }
      }

      const payload = {
        ...formData,
        amount: parsedAmount,
        invoice: formData.invoice || null
      };

      await axiosInstance.post('/simulate/', payload);
      onSuccess();
      onClose();
    } catch (err) {
      console.error(err);
      setError(getApiErrorMessage(err, 'Failed to simulate payment. Please check your inputs.'));
    } finally {
      setLoading(false);
    }
  };

  const handleInvoiceChange = (e) => {
    const selectedInvId = e.target.value;
    const inv = invoices.find(i => i.id === selectedInvId);
    setFormData(prev => ({
      ...prev,
      invoice: selectedInvId,
      amount: inv ? (inv.outstanding_amount !== undefined ? inv.outstanding_amount : inv.total_amount) : prev.amount
    }));
  };

  return (
    <AnimatePresence>
      {isOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
          <motion.div
            variants={modalOverlayVariants}
            initial="hidden"
            animate="visible"
            exit="hidden"
            className="fixed inset-0 bg-gray-900/40 backdrop-blur-sm"
            onClick={!loading ? onClose : undefined}
          />
          <motion.div
            variants={modalContentVariants}
            initial="hidden"
            animate="visible"
            exit="hidden"
            className="bg-white rounded-2xl shadow-xl w-full max-w-lg relative overflow-hidden z-10"
          >
            {/* Header */}
            <div className="px-6 py-4 border-b border-gray-100 flex items-center justify-between bg-yellow-50">
              <div className="flex items-center gap-2 text-yellow-800">
                <AlertTriangle className="w-5 h-5" />
                <h2 className="text-lg font-bold">Development Payment Simulator</h2>
              </div>
              <button
                onClick={onClose}
                disabled={loading}
                className="p-2 text-gray-400 hover:text-gray-600 hover:bg-gray-100 rounded-full transition-colors"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleSubmit} className="p-6">
              {error && (
                <div className="mb-6 p-4 bg-red-50 border border-red-100 rounded-xl flex items-start gap-3 text-red-600">
                  <AlertTriangle className="w-5 h-5 flex-shrink-0 mt-0.5" />
                  <p className="text-sm">{error}</p>
                </div>
              )}

              <div className="space-y-5">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">
                    Select Invoice (Optional)
                  </label>
                  <select
                    value={formData.invoice}
                    onChange={handleInvoiceChange}
                    disabled={loading || fetchingInvoices}
                    className="w-full px-4 py-2.5 bg-gray-50 border border-gray-200 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-500 transition-all text-gray-900 text-sm disabled:opacity-50"
                  >
                    <option value="">-- No Invoice (Unmatched Payment) --</option>
                    {invoices.map((inv) => (
                      <option key={inv.id} value={inv.id}>
                        {inv.invoice_number} - Pending: ₹{inv.outstanding_amount !== undefined ? inv.outstanding_amount : inv.total_amount} ({inv.status})
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">
                    Amount (INR)
                  </label>
                  <div className="relative">
                    <div className="absolute inset-y-0 left-0 pl-4 flex items-center pointer-events-none">
                      <span className="text-gray-500 font-medium">₹</span>
                    </div>
                    <input
                      type="number"
                      step="0.01"
                      min="0.01"
                      required
                      value={formData.amount}
                      onChange={(e) => setFormData({ ...formData, amount: e.target.value })}
                      disabled={loading}
                      placeholder="0.00"
                      className="w-full pl-8 pr-4 py-2.5 bg-gray-50 border border-gray-200 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-500 transition-all text-gray-900 font-mono disabled:opacity-50"
                    />
                  </div>
                </div>

                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">
                    Transaction Reference
                  </label>
                  <div className="flex gap-2">
                    <input
                      type="text"
                      required
                      value={formData.transaction_reference}
                      onChange={(e) => setFormData({ ...formData, transaction_reference: e.target.value })}
                      disabled={loading}
                      className="flex-1 px-4 py-2.5 bg-gray-50 border border-gray-200 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-500 transition-all text-gray-900 font-mono text-sm disabled:opacity-50"
                    />
                    <button
                      type="button"
                      onClick={generateRandomRef}
                      className="px-3 py-2 bg-gray-100 text-gray-700 border border-gray-200 rounded-xl hover:bg-gray-200 transition-colors"
                      title="Generate Random Reference"
                    >
                      <RefreshCw className="w-5 h-5" />
                    </button>
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-4">
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">
                      Payment Source
                    </label>
                    <select
                      required
                      value={formData.source}
                      onChange={(e) => {
                        const newSource = e.target.value;
                        setFormData({ 
                          ...formData, 
                          source: newSource,
                          provider: validProviders[newSource]?.[0] || ''
                        });
                      }}
                      disabled={loading}
                      className="w-full px-4 py-2.5 bg-gray-50 border border-gray-200 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-500 transition-all text-gray-900 text-sm disabled:opacity-50"
                    >
                      <option value="PAYMENT_GATEWAY">PAYMENT GATEWAY</option>
                      <option value="BANK">BANK</option>
                      <option value="MANUAL">MANUAL</option>
                      <option value="IMPORT">IMPORT</option>
                      <option value="CASH">CASH</option>
                      <option value="OTHER">OTHER</option>
                    </select>
                  </div>

                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">
                      Provider (Simulated)
                    </label>
                    <select
                      required
                      value={formData.provider}
                      onChange={(e) => setFormData({ ...formData, provider: e.target.value })}
                      disabled={loading}
                      className="w-full px-4 py-2.5 bg-gray-50 border border-gray-200 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-500 transition-all text-gray-900 text-sm disabled:opacity-50"
                    >
                      {validProviders[formData.source]?.map(prov => (
                        <option key={prov} value={prov}>{prov}</option>
                      ))}
                    </select>
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-4">
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">
                      Payment Method
                    </label>
                    <select
                      required
                      value={formData.payment_method}
                      onChange={(e) => setFormData({ ...formData, payment_method: e.target.value })}
                      disabled={loading}
                      className="w-full px-4 py-2.5 bg-gray-50 border border-gray-200 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-500 transition-all text-gray-900 text-sm disabled:opacity-50"
                    >
                      <option value="UPI">UPI</option>
                      <option value="NEFT">NEFT</option>
                      <option value="RTGS">RTGS</option>
                      <option value="IMPS">IMPS</option>
                      <option value="CARD">CARD</option>
                      <option value="CASH">CASH</option>
                      <option value="NET_BANKING">NET_BANKING</option>
                      <option value="WALLET">WALLET</option>
                      <option value="UNKNOWN">UNKNOWN</option>
                    </select>
                  </div>

                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">
                      Payment Status
                    </label>
                    <select
                      required
                      value={formData.status}
                      onChange={(e) => setFormData({ ...formData, status: e.target.value })}
                      disabled={loading}
                      className="w-full px-4 py-2.5 bg-gray-50 border border-gray-200 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-500 transition-all text-gray-900 text-sm disabled:opacity-50"
                    >
                      <option value="SUCCESS">SUCCESS</option>
                      <option value="PENDING">PENDING</option>
                      <option value="FAILED">FAILED</option>
                    </select>
                  </div>
                </div>
              </div>

              {/* Actions */}
              <div className="mt-8 flex gap-3 justify-end">
                <button
                  type="button"
                  onClick={onClose}
                  disabled={loading}
                  className="px-5 py-2.5 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-xl hover:bg-gray-50 transition-colors disabled:opacity-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={loading}
                  className="px-5 py-2.5 text-sm font-medium text-white bg-blue-600 rounded-xl hover:bg-blue-700 transition-colors disabled:opacity-50 flex items-center gap-2 shadow-sm"
                >
                  {loading ? (
                    <>
                      <div className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                      <span>Simulating...</span>
                    </>
                  ) : (
                    <>
                      <CheckCircle className="w-4 h-4" />
                      <span>Simulate Payment</span>
                    </>
                  )}
                </button>
              </div>
            </form>
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
}
