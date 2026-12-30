import React, { useState, useEffect, useCallback, useRef } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { 
  X, GitCompareArrows, AlertTriangle, FileText, 
  DollarSign, Check, Loader2, History, PlusCircle, RefreshCw
} from 'lucide-react';
import axiosInstance, { getApiErrorMessage } from '../api/axios';
import { useToast } from '../context/ToastContext';
import { modalOverlayVariants, modalContentVariants } from '../styles/animations';

export default function ReconciliationDetailModal({ recordId, onClose, onActionSuccess }) {
  const [record, setRecord] = useState(null);
  const [loading, setLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState(null);
  const [auditLogs, setAuditLogs] = useState([]);
  const [isDevMode, setIsDevMode] = useState(false);
  const [showAdditionalPayment, setShowAdditionalPayment] = useState(false);
  const { addToast } = useToast();

  useEffect(() => {
    // Check if DEV mode simulator is available by making an OPTIONS request
    axiosInstance.options('/simulate/')
      .then(() => setIsDevMode(true))
      .catch(() => setIsDevMode(false));
  }, []);

  const onCloseRef = useRef(onClose);
  useEffect(() => {
    onCloseRef.current = onClose;
  }, [onClose]);

  const fetchDetails = useCallback(async () => {
    try {
      setLoading(true);
      const [recordRes, logsRes] = await Promise.all([
        axiosInstance.get(`/reconciliation/${recordId}/`),
        axiosInstance.get(`/reconciliation/${recordId}/audit-logs/`)
      ]);
      setRecord(recordRes.data);
      setAuditLogs(logsRes.data.results || logsRes.data);
    } catch {
      addToast('Failed to load record details', 'error');
      onCloseRef.current?.();
    } finally {
      setLoading(false);
    }
  }, [recordId, addToast]);

  useEffect(() => {
    void fetchDetails();
  }, [fetchDetails]);

  const handleAction = async (action, invoiceId = null) => {
    setActionLoading(action);
    try {
      const targetId = invoiceId || record?.candidate_invoice?.id;
      const payload = targetId ? { invoice_id: targetId } : {};
      const response = await axiosInstance.post(`/reconciliation/${recordId}/${action}/`, payload);
      setRecord(response.data);
      addToast(`Match successfully ${action}ed!`, 'success');
      
      const logsRes = await axiosInstance.get(`/reconciliation/${recordId}/audit-logs/`);
      setAuditLogs(logsRes.data.results || logsRes.data);
      if (onActionSuccess) {
        onActionSuccess(); // Inform parent to refresh queue
      }
    } catch (err) {
      addToast(`Failed to ${action} match`, 'error');
    } finally {
      setActionLoading(null);
    }
  };

  const formatCurrency = (val) => new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR' }).format(val || 0);

  const paymentsToDisplay = record?.invoice_payments?.length > 0 
    ? record.invoice_payments 
    : record?.payment ? [record.payment] : [];

  return (
    <>
    <div className="fixed inset-0 z-[80] flex items-center justify-center p-3 sm:p-6 overflow-hidden">
      <motion.div 
        variants={modalOverlayVariants}
        initial="hidden"
        animate="visible"
        exit="hidden"
        onClick={onClose}
        className="absolute inset-0 bg-gray-900/40 backdrop-blur-sm"
      />

      <motion.div 
        variants={modalContentVariants}
        initial="hidden"
        animate="visible"
        exit="exit"
        className="relative bg-white w-full max-w-5xl max-h-[90dvh] rounded-2xl shadow-2xl flex flex-col overflow-hidden"
      >
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-gray-100 bg-gray-50/80">
          <div className="flex items-center gap-3">
            <div className="p-2 bg-brand-100 text-brand-600 rounded-lg">
              <GitCompareArrows className="w-5 h-5" />
            </div>
            <div>
              <h2 className="text-lg font-semibold text-gray-900">Reconciliation Workstation</h2>
              <p className="text-xs text-gray-500 font-mono mt-0.5">{recordId}</p>
            </div>
          </div>
          <button 
            onClick={onClose}
            className="p-2 text-gray-400 hover:text-gray-600 hover:bg-gray-100 rounded-lg transition-colors"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {loading ? (
          <div className="flex-1 flex items-center justify-center py-32">
            <Loader2 className="w-8 h-8 animate-spin text-brand-500" />
          </div>
        ) : !record ? (
          <div className="flex-1 flex items-center justify-center py-32">
            <p className="text-red-500 text-sm font-medium">Failed to load record details.</p>
          </div>
        ) : (
          <div className="flex-1 overflow-y-auto p-6 flex flex-col lg:flex-row gap-6">
            
            {/* Left Column: Details */}
            <div className="flex-1 space-y-6">
              
              {/* Decision Overview */}
              <div className="bg-white border border-gray-200 rounded-xl p-5 shadow-sm">
                <div className="flex items-start justify-between mb-4">
                  <div>
                    <h3 className="text-sm font-semibold text-gray-900 flex items-center gap-2">
                      <GitCompareArrows className="w-4 h-4 text-brand-500" />
                      Match Decision: {
                        record.status === 'AUTO_MATCHED' ? 'Automatically Matched' :
                        record.status === 'PENDING_REVIEW' ? 'Requires Review' :
                        record.status === 'UNMATCHED' ? 'Unmatched' :
                        record.status.replace('_', ' ')
                      }
                    </h3>
                    <p className="text-xs text-gray-500 mt-1">
                      {record.status === 'UNMATCHED' ? 'No sufficiently reliable invoice match was found.' : `Confidence: ${record.confidence_score}%`}
                    </p>
                  </div>
                  <span className={`inline-block px-2.5 py-1 rounded-md text-[10px] font-bold uppercase tracking-wider ${
                    record.status === 'CONFIRMED' || record.status === 'AUTO_MATCHED' ? 'bg-green-100 text-green-800' :
                    record.status === 'REJECTED' || record.status === 'UNMATCHED' ? 'bg-red-100 text-red-800' :
                    'bg-blue-100 text-blue-800'
                  }`}>
                    {record.status.replace('_', ' ')}
                  </span>
                </div>
                
                {/* Signals Breakdown */}
                {record.match_signals && Object.keys(record.match_signals).length > 0 && record.status !== 'UNMATCHED' && (
                  <div className="mt-4 pt-4 border-t border-gray-100">
                    <p className="text-xs text-gray-500 mb-2 font-medium">Why it matched:</p>
                    <div className="space-y-2">
                      {['invoice_reference', 'customer_similarity', 'amount', 'date_proximity', 'metadata'].map(key => {
                        const data = record.match_signals[key];
                        if (!data) return null;
                        return (
                          <div key={key} className="flex items-start gap-2 bg-gray-50 p-2.5 rounded-lg text-sm border border-gray-100">
                            <div className={`mt-0.5 w-4 h-4 rounded-full flex items-center justify-center shrink-0 ${data.matched ? 'bg-green-100 text-green-600' : 'bg-gray-200 text-gray-400'}`}>
                              {data.matched ? <Check className="w-3 h-3" /> : <X className="w-3 h-3" />}
                            </div>
                            <div className="flex-1 text-gray-700">
                                <span className="font-semibold text-gray-900 capitalize mr-1">{key.replace('_', ' ')}:</span>
                                {data.explanation || <span className="text-gray-400 italic">No match criteria met.</span>}
                            </div>
                            <div className="text-xs font-semibold text-gray-500 text-right min-w-[50px]">
                              {data.score}/{data.max_score}
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                )}
              </div>

              {/* Candidates Overview */}
              {(record.status === 'PENDING_REVIEW' || record.status === 'UNMATCHED') && (
                <div className="bg-white border border-gray-200 rounded-xl p-5 shadow-sm">
                  <h3 className="text-sm font-semibold text-gray-900 mb-4 flex items-center gap-2">
                    <FileText className="w-4 h-4 text-orange-500" />
                    {record.status === 'UNMATCHED' ? 'Candidates Considered' : 'Alternative Candidates'}
                  </h3>
                  
                  {(record.status === 'PENDING_REVIEW' || record.status === 'UNMATCHED') && record.candidate_invoice && (
                    <div className="mb-4">
                      <p className="text-xs text-gray-500 mb-1 font-medium">Primary Candidate</p>
                      <div className="p-3 bg-blue-50 border border-blue-100 rounded-lg flex justify-between items-center">
                        <div>
                          <p className="font-bold text-sm text-blue-900">{record.candidate_invoice.invoice_number}</p>
                          <p className="text-xs text-blue-700">{record.candidate_invoice.customer_name}</p>
                        </div>
                        <div className="text-right">
                          <p className="text-[10px] text-gray-500 uppercase tracking-wider mb-0.5 font-semibold">Invoice Total</p>
                          <p className="text-sm font-bold text-blue-900">{formatCurrency(record.candidate_invoice.total_amount)}</p>
                          <p className="text-xs font-semibold text-blue-700 mt-1">{record.confidence_score}% Match</p>
                        </div>
                      </div>
                    </div>
                  )}

                  {record.alternative_candidates && record.alternative_candidates.length > 0 && (
                    <div>
                      {(record.status === 'PENDING_REVIEW' || record.status === 'UNMATCHED') && <p className="text-xs text-gray-500 mb-1 font-medium">Alternatives</p>}
                      <div className="space-y-3">
                        {record.alternative_candidates.map((alt, idx) => (
                          <div key={idx} className="flex flex-col sm:flex-row sm:items-center justify-between p-3 bg-gray-50 border border-gray-200 rounded-lg gap-3">
                            <div>
                              <p className="font-semibold text-sm text-gray-900">{alt.invoice_number}</p>
                              <p className="text-xs text-gray-500">{alt.customer_name || 'N/A'}</p>
                            </div>
                            <div className="flex items-center gap-4">
                              <div className="text-right">
                                <p className="text-sm font-bold text-gray-900">{formatCurrency(alt.amount)}</p>
                                <p className="text-[10px] font-bold uppercase tracking-wider text-orange-600 bg-orange-100 px-2 py-0.5 rounded inline-block mt-1">Score: {alt.score}%</p>
                              </div>
                              {record.status === 'PENDING_REVIEW' || record.status === 'UNMATCHED' ? (
                                <button
                                  onClick={() => handleAction('confirm', alt.invoice_id)}
                                  disabled={actionLoading !== null}
                                  className="px-3 py-1.5 bg-white border border-gray-300 hover:border-brand-500 hover:text-brand-600 text-gray-700 text-xs font-semibold rounded-md shadow-sm transition-colors disabled:opacity-50"
                                >
                                  Select
                                </button>
                              ) : null}
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              )}

              {/* Invoice & Payments Cards */}
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                
                {/* Invoice Card */}
                <div className="bg-white border border-gray-200 rounded-xl p-5 shadow-sm relative overflow-hidden flex flex-col">
                  <div className="absolute top-0 right-0 p-3 opacity-5 pointer-events-none">
                    <FileText className="w-24 h-24" />
                  </div>
                  <h3 className="text-sm font-semibold text-gray-900 mb-4 flex items-center gap-2">
                    <FileText className="w-4 h-4 text-blue-500" />
                    Invoice Details
                  </h3>
                  
                  {record.candidate_invoice ? (
                    <div className="space-y-4 flex-1">
                      <div className="flex justify-between items-start">
                        <div>
                          <div className="text-lg font-bold text-gray-900 mb-0.5">
                            {record.candidate_invoice.invoice_number}
                          </div>
                          <div className="text-sm text-gray-500">Customer: {record.candidate_invoice.customer_name || 'N/A'}</div>
                        </div>
                        <span className={`px-2.5 py-1 rounded-md text-[10px] font-bold uppercase tracking-wider ${
                          record.candidate_invoice.status === 'PAID' ? 'bg-green-100 text-green-800' : 'bg-blue-100 text-blue-800'
                        }`}>
                          {record.candidate_invoice.status}
                        </span>
                      </div>
                      
                      <div className="grid grid-cols-2 gap-4 mt-2">
                        <div>
                          <p className="text-[10px] text-gray-500 uppercase tracking-wider mb-0.5 font-semibold">Invoice Total</p>
                          <p className="text-sm font-medium text-gray-900">{formatCurrency(record.candidate_invoice.total_amount)}</p>
                        </div>
                        <div>
                          <p className="text-[10px] text-gray-500 uppercase tracking-wider mb-0.5 font-semibold">Payment Received</p>
                          <p className="text-sm font-medium text-gray-900">{formatCurrency(record.payment?.amount || record.received_amount || 0)}</p>
                        </div>
                        <div>
                          <p className="text-[10px] text-gray-500 uppercase tracking-wider mb-0.5 font-semibold">
                            {parseFloat(record.difference_amount) > 0 ? 'Overpayment (Refund)' : 'Outstanding'}
                          </p>
                          <p className={`text-sm font-medium ${parseFloat(record.difference_amount) > 0 ? 'text-orange-600' : 'text-red-600'}`}>
                            {formatCurrency(Math.abs(parseFloat(record.difference_amount)))}
                          </p>
                        </div>
                        <div>
                          <p className="text-[10px] text-gray-500 uppercase tracking-wider mb-0.5 font-semibold">Issue Date</p>
                          <p className="text-sm font-medium text-gray-900">{record.candidate_invoice.issue_date || 'N/A'}</p>
                        </div>
                        <div>
                          <p className="text-[10px] text-gray-500 uppercase tracking-wider mb-0.5 font-semibold">Due Date</p>
                          <p className="text-sm font-medium text-gray-900">{record.candidate_invoice.due_date || 'N/A'}</p>
                        </div>
                        <div>
                          <p className="text-[10px] text-gray-500 uppercase tracking-wider mb-0.5 font-semibold">Notes</p>
                          <p className="text-sm font-medium text-gray-900 truncate" title={record.candidate_invoice.notes}>
                            {record.candidate_invoice.notes || 'None'}
                          </p>
                        </div>
                      </div>
                    </div>
                  ) : (
                    <div className="flex-1 flex items-center justify-center text-sm text-gray-500 italic">
                      No invoice associated
                    </div>
                  )}
                </div>

                {/* Payments Card */}
                <div className="bg-white border border-gray-200 rounded-xl p-5 shadow-sm relative overflow-hidden flex flex-col">
                  <div className="absolute top-0 right-0 p-3 opacity-5 pointer-events-none">
                    <DollarSign className="w-24 h-24" />
                  </div>
                  <h3 className="text-sm font-semibold text-gray-900 mb-4 flex items-center gap-2">
                    <DollarSign className="w-4 h-4 text-green-500" />
                    Payment Details
                  </h3>
                  
                  {paymentsToDisplay.length > 0 ? (
                    <div className="space-y-3 flex-1 overflow-y-auto max-h-[300px] pr-2">
                      {paymentsToDisplay.map((pay, i) => (
                        <div key={pay.id} className="bg-gray-50 p-3 rounded-lg border border-gray-100 text-sm relative z-10">
                          <div className="flex justify-between items-start mb-2">
                            <span className="font-semibold text-gray-900">Payment #{i + 1}</span>
                            <span className="px-2 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider bg-green-100 text-green-800">
                              {pay.status}
                            </span>
                          </div>
                          
                          {/* Provenance Details */}
                          <div className="mb-3 grid grid-cols-2 gap-2 text-xs bg-white p-2 rounded border border-gray-100">
                            <div>
                              <span className="text-gray-500 font-medium block">Source</span>
                              <span className="text-gray-900 font-semibold">{pay.source || 'UNKNOWN'}</span>
                            </div>
                            <div>
                              <span className="text-gray-500 font-medium block">Method</span>
                              <span className="text-gray-900 font-semibold">{pay.payment_method || 'UNKNOWN'}</span>
                            </div>
                            <div className="col-span-2 flex items-center justify-between">
                              <div>
                                <span className="text-gray-500 font-medium block">Provider</span>
                                <span className="text-gray-900 font-semibold">{pay.provider || 'UNKNOWN'}</span>
                              </div>
                              {pay.provider === 'internal_simulator' && (
                                <span className="px-1.5 py-0.5 bg-yellow-100 text-yellow-800 text-[9px] font-bold uppercase tracking-wider rounded border border-yellow-200">
                                  DEV MODE
                                </span>
                              )}
                            </div>
                          </div>

                          <div className="flex justify-between items-end">
                            <div>
                              <p className="text-xs text-gray-500 font-mono mb-1">{pay.transaction_reference}</p>
                              <p className="text-xs text-gray-400">
                                {new Date(pay.payment_timestamp || pay.created_at).toLocaleString([], { dateStyle: 'short', timeStyle: 'short' })}
                              </p>
                            </div>
                            <span className="font-bold text-gray-900">
                              {formatCurrency(pay.amount)}
                            </span>
                          </div>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="flex-1 flex items-center justify-center text-sm text-gray-500 italic">
                      No payment associated
                    </div>
                  )}
                </div>

              </div>
              
              {/* Refund Card */}
              {record.refund_summary && (
                <div className="bg-white border border-orange-200 rounded-xl p-5 shadow-sm relative overflow-hidden flex flex-col mt-4">
                  <h3 className="text-sm font-semibold text-gray-900 mb-4 flex items-center gap-2">
                    <History className="w-4 h-4 text-orange-500" />
                    Refund Details
                  </h3>
                  
                  <div className="space-y-3">
                    <div className="flex justify-between items-center pb-2 border-b border-gray-100">
                      <span className="text-gray-500 text-xs uppercase tracking-wider font-semibold">Original Overpayment</span>
                      <span className="font-semibold text-gray-900">{formatCurrency(Math.abs(parseFloat(record.difference_amount)))}</span>
                    </div>
                    <div className="flex justify-between items-center pb-2 border-b border-gray-100">
                      <span className="text-gray-500 text-xs uppercase tracking-wider font-semibold">Refunded</span>
                      <span className="font-semibold text-green-600">{formatCurrency(parseFloat(record.refund_summary.total_refunded))}</span>
                    </div>
                    <div className="flex justify-between items-center pb-2 border-b border-gray-100">
                      <span className="text-gray-500 text-xs uppercase tracking-wider font-semibold">Refund Pending</span>
                      <span className="font-semibold text-orange-600">{formatCurrency(parseFloat(record.refund_summary.total_pending))}</span>
                    </div>
                    
                    {record.refund_summary.refunds && record.refund_summary.refunds.length > 0 && (
                      <div className="pt-2">
                        <span className="text-[10px] font-semibold text-gray-500 uppercase tracking-wider block mb-2">History</span>
                        <div className="space-y-2 max-h-[120px] overflow-y-auto pr-1">
                          {record.refund_summary.refunds.map(r => (
                            <div key={r.id} className="flex justify-between text-xs items-center bg-gray-50 p-2 rounded">
                              <div className="flex items-center gap-2">
                                <span className={`px-1.5 py-0.5 rounded text-[9px] font-bold uppercase tracking-wider border ${
                                  r.status === 'REFUNDED' ? 'bg-green-50 text-green-700 border-green-200' : 
                                  r.status === 'FAILED' ? 'bg-red-50 text-red-700 border-red-200' : 
                                  'bg-orange-50 text-orange-700 border-orange-200'
                                }`}>
                                  {r.status}
                                </span>
                                <span className="text-gray-500">
                                  {r.processed_at ? new Date(r.processed_at).toLocaleDateString() : 'Pending'}
                                </span>
                              </div>
                              <span className="font-medium text-gray-700">{formatCurrency(r.amount)}</span>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                </div>
              )}
            </div>

            {/* Right Column: Timeline & Actions */}
            <div className="w-full lg:w-72 flex flex-col gap-6">
              
              {/* Audit Logs */}
              <div className="flex-1 bg-gray-50 rounded-xl border border-gray-100 p-5 overflow-hidden flex flex-col min-h-[250px]">
                <div className="flex items-center gap-2 text-gray-900 font-semibold text-sm mb-4">
                  <History className="w-4 h-4 text-gray-500" />
                  Audit Timeline
                </div>
                <div className="flex-1 overflow-y-auto space-y-4 relative">
                  <div className="absolute left-[11px] top-2 bottom-2 w-px bg-gray-200 z-0" />
                  {auditLogs.map((log) => (
                    <div key={log.id} className="relative z-10 flex gap-3">
                      <div className="w-6 h-6 rounded-full bg-white border-2 border-gray-200 flex items-center justify-center shrink-0 mt-0.5">
                        <div className="w-2 h-2 rounded-full bg-gray-400" />
                      </div>
                      <div>
                        <p className="text-sm font-medium text-gray-900">{log.action}</p>
                        <p className="text-xs text-gray-500 mt-0.5">
                          {new Date(log.created_at).toLocaleString([], { dateStyle: 'short', timeStyle: 'short' })}
                        </p>
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              {/* Actions */}
              {(record.status === 'PENDING_REVIEW' || record.status === 'UNMATCHED') ? (
                <div className="flex flex-col gap-3">
                  
                  {isDevMode && record.match_type === 'PARTIAL_MATCH' && parseFloat(record.difference_amount) < 0 && record.candidate_invoice && record.candidate_invoice.status !== 'PAID' && (
                    <div className="mb-2">
                      <div className="text-[10px] font-bold text-yellow-600 uppercase tracking-wider mb-2 flex items-center justify-center gap-1 bg-yellow-50 py-1 rounded">
                        <AlertTriangle className="w-3 h-3" /> Dev Mode Active
                      </div>
                      <button 
                        onClick={() => setShowAdditionalPayment(true)}
                        className="w-full py-2.5 bg-blue-50 border border-blue-200 hover:bg-blue-100 text-blue-700 font-semibold rounded-xl flex items-center justify-center gap-2 transition-all shadow-sm"
                      >
                        <PlusCircle className="w-5 h-5" />
                        Record Additional Payment
                      </button>
                    </div>
                  )}

                  {parseFloat(record.difference_amount) > 0 && (
                    <div className="mb-2 p-3 bg-orange-50 border border-orange-200 rounded-xl">
                      <p className="text-xs font-semibold text-orange-800 flex items-center gap-1.5 mb-1">
                        <AlertTriangle className="w-3.5 h-3.5" /> Overpayment Detected
                      </p>
                      <p className="text-xs text-orange-700">Confirming this match will automatically create a refund obligation of <b>{formatCurrency(Math.abs(parseFloat(record.difference_amount)))}</b> for the customer.</p>
                    </div>
                  )}

                  <button 
                    onClick={() => handleAction('confirm')}
                    disabled={actionLoading !== null || (!record.candidate_invoice && (!record.alternative_candidates || record.alternative_candidates.length === 0))}
                    className="w-full py-3 bg-brand-600 hover:bg-brand-700 text-white font-semibold rounded-xl flex items-center justify-center gap-2 transition-all shadow-sm shadow-brand-500/20 hover:shadow-md disabled:opacity-50 disabled:bg-gray-400 disabled:shadow-none"
                  >
                    {actionLoading === 'confirm' ? <Loader2 className="w-5 h-5 animate-spin" /> : <Check className="w-5 h-5" />}
                    Confirm Match
                  </button>
                  <button 
                    onClick={() => handleAction('reject')}
                    disabled={actionLoading !== null}
                    className="w-full py-3 bg-white border border-red-200 hover:border-red-300 text-red-600 hover:bg-red-50 font-semibold rounded-xl flex items-center justify-center gap-2 transition-all shadow-sm disabled:opacity-50"
                  >
                    {actionLoading === 'reject' ? <Loader2 className="w-5 h-5 animate-spin" /> : <X className="w-5 h-5" />}
                    Reject Match
                  </button>
                </div>
              ) : (
                <div className="bg-gray-50 border border-gray-100 rounded-xl p-5 flex flex-col items-center justify-center text-center space-y-3">
                  <div className={`w-12 h-12 rounded-full flex items-center justify-center ${record.status === 'CONFIRMED' ? 'bg-green-100 text-green-600' : 'bg-red-100 text-red-600'}`}>
                    {record.status === 'CONFIRMED' ? <Check className="w-6 h-6" /> : <X className="w-6 h-6" />}
                  </div>
                  <div>
                    <h3 className="font-semibold text-gray-900">
                      Match {record.status === 'CONFIRMED' ? 'Confirmed' : 'Rejected'}
                    </h3>
                    <p className="text-xs text-gray-500 mt-1">This record has been finalized.</p>
                  </div>
                  <button 
                    onClick={onClose}
                    className="mt-2 w-full py-2.5 bg-white border border-gray-200 hover:bg-gray-50 text-gray-700 font-medium rounded-lg transition-colors text-sm shadow-sm"
                  >
                    Close Window
                  </button>
                </div>
              )}
            </div>

          </div>
        )}
      </motion.div>
    </div>
    
    {/* Nested Modal for Additional Payment */}
    <AnimatePresence>
      {showAdditionalPayment && record && record.candidate_invoice && (
        <AdditionalPaymentModal
          invoice={record.candidate_invoice}
          outstandingAmount={Math.abs(parseFloat(record.difference_amount))}
          alreadyReceived={parseFloat(record.received_amount)}
          onClose={() => setShowAdditionalPayment(false)}
          onSuccess={() => {
            setShowAdditionalPayment(false);
            fetchDetails();
            onActionSuccess();
          }}
        />
      )}
    </AnimatePresence>
    </>
  );
}

// ----------------------------------------------------------------------
// Nested Additional Payment Modal
// ----------------------------------------------------------------------

function AdditionalPaymentModal({ invoice, outstandingAmount, alreadyReceived, onClose, onSuccess }) {
  const [formData, setFormData] = useState({
    amount: outstandingAmount.toFixed(2),
    transaction_reference: '',
    status: 'SUCCESS',
    invoice: invoice.id,
    source: 'PAYMENT_GATEWAY',
    provider: 'internal_simulator',
    payment_method: 'UPI'
  });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const validProviders = {
    BANK: ['HDFC', 'ICICI', 'SBI', 'AXIS'],
    PAYMENT_GATEWAY: ['internal_simulator', 'Razorpay', 'Paytm'],
    MANUAL: ['manual_entry'],
    IMPORT: ['bank_statement_import'],
    CASH: ['manual_cash'],
    OTHER: ['other']
  };

  useEffect(() => {
    generateRandomRef();
  }, []);

  const generateRandomRef = () => {
    const randomStr = Math.random().toString(36).substring(2, 8).toUpperCase();
    setFormData(prev => ({ ...prev, transaction_reference: `SIM-TXN-${randomStr}` }));
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError('');

    try {
      const payload = {
        ...formData,
        amount: parseFloat(formData.amount)
      };
      await axiosInstance.post('/simulate/', payload);
      onSuccess();
    } catch (err) {
      console.error(err);
      setError(getApiErrorMessage(err, 'Failed to simulate payment.'));
    } finally {
      setLoading(false);
    }
  };

  const formatCurrency = (val) => new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR' }).format(val || 0);

  return (
    <div className="fixed inset-0 z-[60] flex items-center justify-center p-4">
      <motion.div
        variants={modalOverlayVariants}
        initial="hidden"
        animate="visible"
        exit="hidden"
        className="fixed inset-0 bg-gray-900/60 backdrop-blur-sm"
        onClick={!loading ? onClose : undefined}
      />
      <motion.div
        variants={modalContentVariants}
        initial="hidden"
        animate="visible"
        exit="hidden"
        className="bg-white rounded-2xl shadow-2xl w-full max-w-md relative overflow-hidden z-[61]"
      >
        <div className="px-6 py-4 border-b border-gray-100 flex items-center justify-between bg-yellow-50">
          <div className="flex items-center gap-2 text-yellow-800">
            <AlertTriangle className="w-5 h-5" />
            <h2 className="text-lg font-bold">Record Additional Payment</h2>
          </div>
          <button
            onClick={onClose}
            disabled={loading}
            className="p-2 text-yellow-700 hover:text-yellow-900 hover:bg-yellow-100 rounded-full transition-colors"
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

          <div className="bg-gray-50 border border-gray-200 rounded-xl p-4 mb-6 text-sm">
            <div className="flex justify-between mb-2">
              <span className="text-gray-600">Invoice:</span>
              <span className="font-semibold text-gray-900">{invoice.invoice_number}</span>
            </div>
            <div className="flex justify-between mb-2">
              <span className="text-gray-600">Invoice Total:</span>
              <span className="font-semibold text-gray-900">{formatCurrency(invoice.total_amount)}</span>
            </div>
            <div className="flex justify-between mb-2">
              <span className="text-gray-600">Already Received:</span>
              <span className="font-semibold text-green-600">{formatCurrency(alreadyReceived)}</span>
            </div>
            <div className="flex justify-between pt-2 border-t border-gray-200 mt-2">
              <span className="text-gray-800 font-semibold">Outstanding:</span>
              <span className="font-bold text-red-600">{formatCurrency(outstandingAmount)}</span>
            </div>
          </div>

          <div className="space-y-4">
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
                  className="w-full px-4 py-2.5 bg-white border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-500 transition-all text-gray-900 text-sm disabled:opacity-50"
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
                  className="w-full px-4 py-2.5 bg-white border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-500 transition-all text-gray-900 text-sm disabled:opacity-50"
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
                  className="w-full px-4 py-2.5 bg-white border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-500 transition-all text-gray-900 text-sm disabled:opacity-50"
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
                  className="w-full px-4 py-2.5 bg-white border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-500 transition-all text-gray-900 text-sm disabled:opacity-50"
                >
                  <option value="SUCCESS">SUCCESS</option>
                  <option value="PENDING">PENDING</option>
                  <option value="FAILED">FAILED</option>
                </select>
              </div>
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
                  className="w-full pl-8 pr-4 py-2.5 bg-white border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-500 transition-all text-gray-900 font-mono disabled:opacity-50"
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
                  className="flex-1 px-4 py-2.5 bg-white border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-500 transition-all text-gray-900 font-mono text-sm disabled:opacity-50"
                />
                <button
                  type="button"
                  onClick={generateRandomRef}
                  className="px-3 py-2 bg-gray-100 text-gray-700 border border-gray-300 rounded-xl hover:bg-gray-200 transition-colors"
                  title="Generate Random Reference"
                >
                  <RefreshCw className="w-5 h-5" />
                </button>
              </div>
            </div>
          </div>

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
                  <Loader2 className="w-4 h-4 animate-spin" />
                  <span>Recording...</span>
                </>
              ) : (
                <>
                  <Check className="w-4 h-4" />
                  <span>Record Payment</span>
                </>
              )}
            </button>
          </div>
        </form>
      </motion.div>
    </div>
  );
}
