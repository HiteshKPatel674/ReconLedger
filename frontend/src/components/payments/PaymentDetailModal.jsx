import React from 'react';
import { createPortal } from 'react-dom';
import { motion } from 'framer-motion';
import { X, CreditCard, FileText, CheckCircle, GitCompareArrows } from 'lucide-react';
import { modalOverlayVariants, modalContentVariants } from '../../styles/animations';
import DemoModeNotice from '../ui/DemoModeNotice';

const formatCurrency = (amount) => {
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    minimumFractionDigits: 2
  }).format(amount || 0);
};

const getStatusBadge = (status) => {
  switch (status) {
    case 'SUCCESS':
      return <span className="px-2.5 py-1 rounded-md text-xs font-bold bg-green-100 text-green-800 uppercase tracking-wider border border-green-200">Success</span>;
    case 'PENDING':
      return <span className="px-2.5 py-1 rounded-md text-xs font-bold bg-yellow-100 text-yellow-800 uppercase tracking-wider border border-yellow-200">Pending</span>;
    case 'FAILED':
      return <span className="px-2.5 py-1 rounded-md text-xs font-bold bg-red-100 text-red-800 uppercase tracking-wider border border-red-200">Failed</span>;
    default:
      return <span className="px-2.5 py-1 rounded-md text-xs font-bold bg-gray-100 text-gray-800 uppercase tracking-wider border border-gray-200">{status}</span>;
  }
};

export default function PaymentDetailModal({ isOpen, onClose, payment, onReviewCandidates }) {
  if (!isOpen || !payment) return null;

  return createPortal(
    <div className="fixed inset-0 z-[90] flex items-center justify-center p-3 sm:p-6 overflow-hidden">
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
        className="relative bg-[#0c1428]/98 border border-slate-400/20 text-[#f5f7ff] w-full max-w-5xl max-h-[92vh] rounded-2xl shadow-2xl shadow-black/70 flex flex-col overflow-hidden backdrop-blur-2xl"
      >
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-gray-100 bg-gray-50/80">
          <div className="flex items-center gap-3">
            <div className="p-2 bg-indigo-100 text-indigo-600 rounded-lg">
              <CreditCard className="w-5 h-5" />
            </div>
            <div>
              <h2 className="text-lg font-semibold text-gray-900">Payment Details</h2>
              <p className="text-xs text-gray-500 font-mono mt-0.5">{payment.transaction_reference}</p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="p-2 text-gray-400 hover:text-gray-600 hover:bg-gray-100 rounded-lg transition-colors"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-6 space-y-6">
          
          {/* Dev Mode Alert */}
          {payment.provider === 'internal_simulator' && (
            <DemoModeNotice
              compact
              title="Simulated transaction — local development data only"
              message="Created by the internal simulator for testing. It does not represent real bank or payment-provider settlement."
            />
          )}

          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            
            {/* Transaction Card */}
            <div className="bg-white border border-gray-200 rounded-xl p-5 shadow-sm">
              <h3 className="text-sm font-semibold text-gray-900 mb-4 flex items-center gap-2">
                <CheckCircle className="w-4 h-4 text-green-500" />
                Transaction Overview
              </h3>
              <div className="space-y-4">
                <div className="flex justify-between items-center">
                  <span className="text-xs font-medium text-gray-500 uppercase tracking-wider">Amount</span>
                  <span className="text-xl font-bold text-gray-900">{formatCurrency(payment.amount)}</span>
                </div>
                <div className="flex justify-between items-center">
                  <span className="text-xs font-medium text-gray-500 uppercase tracking-wider">Status</span>
                  {getStatusBadge(payment.status)}
                </div>
                <div className="flex justify-between items-center">
                  <span className="text-xs font-medium text-gray-500 uppercase tracking-wider">Date</span>
                  <span className="text-sm font-medium text-gray-900">
                    {new Date(payment.payment_timestamp || payment.created_at).toLocaleString()}
                  </span>
                </div>
                <div className="flex flex-col">
                  <span className="text-xs font-medium text-gray-500 uppercase tracking-wider mb-1">Transaction Ref</span>
                  <span className="text-sm font-mono text-gray-900 bg-gray-50 p-2 rounded border border-gray-100">{payment.transaction_reference}</span>
                </div>
              </div>
            </div>

            {/* Provenance Card */}
            <div className="bg-white border border-gray-200 rounded-xl p-5 shadow-sm">
              <h3 className="text-sm font-semibold text-gray-900 mb-4 flex items-center gap-2">
                <GitCompareArrows className="w-4 h-4 text-indigo-500" />
                Payment Provenance
              </h3>
              <div className="space-y-4">
                <div className="flex justify-between items-center">
                  <span className="text-xs font-medium text-gray-500 uppercase tracking-wider">Source</span>
                  <span className="text-sm font-bold text-indigo-700 bg-indigo-50 px-2 py-1 rounded border border-indigo-100">
                    {payment.source || 'UNKNOWN'}
                  </span>
                </div>
                <div className="flex justify-between items-center">
                  <span className="text-xs font-medium text-gray-500 uppercase tracking-wider">Provider</span>
                  <span className="text-sm font-bold text-gray-700">
                    {payment.provider || 'UNKNOWN'}
                  </span>
                </div>
                <div className="flex justify-between items-center">
                  <span className="text-xs font-medium text-gray-500 uppercase tracking-wider">Method</span>
                  <span className="text-sm font-medium text-gray-900">
                    {payment.payment_method || 'UNKNOWN'}
                  </span>
                </div>
                <div className="flex flex-col">
                  <span className="text-xs font-medium text-gray-500 uppercase tracking-wider mb-1">Provider Tx ID</span>
                  <span className="text-sm font-mono text-gray-900 bg-gray-50 p-2 rounded border border-gray-100">
                    {payment.provider_transaction_id || 'N/A'}
                  </span>
                </div>
              </div>
            </div>

            {/* Financial Association Card */}
            <div className="bg-white border border-gray-200 rounded-xl p-5 shadow-sm">
              <h3 className="text-sm font-semibold text-gray-900 mb-4 flex items-center gap-2">
                <FileText className="w-4 h-4 text-blue-500" />
                Financial Association &amp; Allocation
              </h3>
              <div className="space-y-3">
                <div className="flex justify-between items-center gap-2">
                  <span className="text-xs font-medium text-gray-500 uppercase tracking-wider">Customer</span>
                  <span className="text-sm font-semibold text-gray-900 text-right">
                    {payment.customer_name || payment.customer || 'Unassigned'}
                  </span>
                </div>
                {payment.customer_email && (
                  <div className="flex justify-between items-center gap-2">
                    <span className="text-xs font-medium text-gray-500 uppercase tracking-wider">Email</span>
                    <span className="text-xs text-gray-600 text-right">{payment.customer_email}</span>
                  </div>
                )}
                <div className="flex justify-between items-center gap-2">
                  <span className="text-xs font-medium text-gray-500 uppercase tracking-wider">Invoice</span>
                  <span className="text-sm font-semibold text-gray-900 text-right">
                    {payment.invoice_number || payment.invoice || 'Unassigned'}
                  </span>
                </div>
                <div className="pt-2 border-t border-gray-100 flex justify-between items-center">
                  <span className="text-xs font-medium text-gray-500 uppercase tracking-wider">Applied to invoice</span>
                  <span className="text-sm font-bold text-emerald-700 tabular-nums">{formatCurrency(payment.applied_amount)}</span>
                </div>
                <div className="flex justify-between items-center">
                  <span className="text-xs font-medium text-gray-500 uppercase tracking-wider">Unapplied balance</span>
                  <span className="text-sm font-bold text-amber-700 tabular-nums">{formatCurrency(payment.unapplied_amount)}</span>
                </div>
              </div>
            </div>

            {/* Reconciliation Card */}
            <div className="bg-white border border-gray-200 rounded-xl p-5 shadow-sm">
              <h3 className="text-sm font-semibold text-gray-900 mb-4 flex items-center gap-2">
                <GitCompareArrows className="w-4 h-4 text-brand-500" />
                Reconciliation
              </h3>
              <div className="space-y-4">
                <div className="flex justify-between items-center">
                  <span className="text-xs font-medium text-gray-500 uppercase tracking-wider">State</span>
                  <span className={`px-2 py-1 rounded text-xs font-bold uppercase tracking-wider border ${
                    payment.reconciliation_state === 'CONFIRMED' ? 'bg-green-100 text-green-800 border-green-200' :
                    payment.reconciliation_state === 'REJECTED' ? 'bg-red-100 text-red-800 border-red-200' :
                    payment.reconciliation_state === 'PENDING_REVIEW' ? 'bg-yellow-100 text-yellow-800 border-yellow-200' :
                    'bg-gray-100 text-gray-800 border-gray-200'
                  }`}>
                    {payment.reconciliation_state ? payment.reconciliation_state.replace('_', ' ') : 'NOT PROCESSED'}
                  </span>
                </div>
                <div className="flex justify-between items-center">
                  <span className="text-xs font-medium text-gray-500 uppercase tracking-wider">Match Type</span>
                  <span className="text-sm font-bold text-gray-700 bg-gray-50 px-2 py-1 rounded border border-gray-200">
                    {payment.match_type ? payment.match_type.replace('_', ' ') : 'N/A'}
                  </span>
                </div>
              </div>
            </div>

          </div>

          {payment.candidate_matches?.length > 0 && (
            <section className="rounded-xl border border-amber-200 bg-amber-50 p-5" aria-label="Potential invoice matches">
              <h3 className="text-sm font-semibold text-amber-950">Potential invoice matches</h3>
              <p className="mt-1 text-xs text-amber-800">These are reconciliation suggestions. Review the customer and invoice before confirming a match.</p>
              <ul className="mt-3 space-y-2">{payment.candidate_matches.map((candidate) => <li key={candidate.invoice_id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-amber-100 bg-white p-3 text-sm"><span><strong>{candidate.invoice_number}</strong><span className="ml-2 text-gray-600">{candidate.customer_name || 'Customer unassigned'} · {formatCurrency(candidate.amount)}</span></span><span className="text-xs font-semibold text-amber-800">Score {candidate.score}%</span></li>)}</ul>
              <button className="button-secondary mt-3" onClick={onReviewCandidates}>Review and decide match</button>
            </section>
          )}
        </div>

      </motion.div>
    </div>,
    document.body
  );
}
