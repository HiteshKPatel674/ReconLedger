import React, { useState, useEffect, useCallback, useMemo } from 'react';
import { motion } from 'framer-motion';
import { useNavigate, useSearchParams } from 'react-router-dom';
import {
  CheckCircle2,
  Clock,
  CreditCard,
  Filter,
  IndianRupee,
  Layers,
  PlusCircle,
  RefreshCcw,
  Search,
  SlidersHorizontal,
  UploadCloud,
  Wallet,
  X,
} from 'lucide-react';
import axiosInstance, { getApiErrorMessage } from '../api/axios';
import SimulatePaymentModal from '../components/payments/SimulatePaymentModal';
import PaymentDetailModal from '../components/payments/PaymentDetailModal';
import ImportBankStatementModal from '../components/payments/ImportBankStatementModal';
import PaginationControls from '../components/ui/PaginationControls';
import CustomerSearchSelect from '../components/ui/CustomerSearchSelect';
import DemoModeNotice from '../components/ui/DemoModeNotice';
import PageHeader from '../components/ui/PageHeader';
import StatusBadge from '../components/ui/StatusBadge';
import { normalizePageResponse } from '../utils/apiResponse';
import {
  EMPTY_PAYMENT_FILTERS,
  PAYMENT_METHOD_OPTIONS,
  PAYMENT_SORT_OPTIONS,
  PAYMENT_STATUS_OPTIONS,
  RECONCILIATION_STATUS_OPTIONS,
  buildPaymentQueryParams,
  buildSearchParamsFromFilters,
  countActivePaymentFilters,
  formatDateTime,
  formatINR,
  formatShortDate,
  normalizePaymentSummary,
  parseMoney,
  readFiltersFromSearchParams,
} from '../utils/payments';

export default function Payments() {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();

  const filters = useMemo(() => readFiltersFromSearchParams(searchParams), [searchParams]);
  const page = useMemo(() => Math.max(1, Number(searchParams.get('page')) || 1), [searchParams]);
  const activeFilterCount = useMemo(() => countActivePaymentFilters(filters), [filters]);

  const [searchDraft, setSearchDraft] = useState(filters.search);
  const [selectedCustomerInfo, setSelectedCustomerInfo] = useState(null);
  const [payments, setPayments] = useState([]);
  const [summary, setSummary] = useState(() => normalizePaymentSummary(null));
  const [pageInfo, setPageInfo] = useState({ count: 0, next: null, previous: null });
  const [loadError, setLoadError] = useState('');
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [filtersOpen, setFiltersOpen] = useState(true);
  const [isSimulateModalOpen, setIsSimulateModalOpen] = useState(false);
  const [isImportModalOpen, setIsImportModalOpen] = useState(false);
  const [selectedPayment, setSelectedPayment] = useState(null);

  useEffect(() => {
    setSearchDraft(filters.search);
  }, [filters.search]);

  const updateFilters = useCallback((patch, nextPage = 1) => {
    const merged = { ...filters, ...patch };
    setSearchParams(buildSearchParamsFromFilters(merged, nextPage), { replace: true });
  }, [filters, setSearchParams]);

  // Debounce search text into URL query params.
  useEffect(() => {
    if (searchDraft === filters.search) return;
    const timer = setTimeout(() => {
      updateFilters({ search: searchDraft.trim() }, 1);
    }, 300);
    return () => clearTimeout(timer);
  }, [searchDraft, filters.search, updateFilters]);

  const fetchPayments = useCallback(async (isRefresh = false) => {
    if (isRefresh) setRefreshing(true);
    else setLoading(true);
    try {
      const params = buildPaymentQueryParams(filters, page);
      const res = await axiosInstance.get('/payments/', { params });
      const normalized = normalizePageResponse(res.data);
      setPayments(normalized.results);
      setPageInfo(normalized);
      setSummary(normalizePaymentSummary(res.data?.summary));
      setLoadError('');
    } catch (err) {
      setPayments([]);
      setPageInfo({ count: 0, next: null, previous: null });
      setSummary(normalizePaymentSummary(null));
      setLoadError(getApiErrorMessage(err, 'Unable to load payments.'));
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [filters, page]);

  useEffect(() => {
    void fetchPayments(false);
  }, [fetchPayments]);

  const clearAllFilters = () => {
    setSearchDraft('');
    setSelectedCustomerInfo(null);
    setSearchParams(buildSearchParamsFromFilters(EMPTY_PAYMENT_FILTERS, 1), { replace: true });
  };

  const renderReconciliationBadge = (state) => {
    if (!state || state === 'Not processed') {
      return <span className="text-[11px] text-slate-400 font-medium">Not processed</span>;
    }
    return <StatusBadge status={state} />;
  };

  const customerActive = Boolean(filters.customer);

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Cash & transactions"
        title="Payments"
        description="Track, analyse, and manage every customer transaction with server-side filters and canonical balances."
        action={(
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => void fetchPayments(true)}
              disabled={refreshing || loading}
              className="button-secondary"
              aria-label="Refresh payments"
            >
              <RefreshCcw className={`w-3.5 h-3.5 ${refreshing ? 'animate-spin' : ''}`} />
              <span>Refresh</span>
            </button>
            <button
              type="button"
              onClick={() => setIsImportModalOpen(true)}
              className="button-secondary"
            >
              <UploadCloud className="w-3.5 h-3.5" />
              <span>Import statement</span>
            </button>
            <button
              type="button"
              onClick={() => setIsSimulateModalOpen(true)}
              className="button-primary"
            >
              <PlusCircle className="w-3.5 h-3.5" />
              <span>Simulate payment</span>
            </button>
          </div>
        )}
      />

      <DemoModeNotice
        compact
        title="Local Demo Mode — simulated payments only"
        message="Recorded simulator entries create local ledger data and do not confirm settlement by a bank or payment provider."
      />

      {/* Customer-level / Filtered Summary Strip */}
      <section aria-label={customerActive ? 'Customer payment summary' : 'Filtered payment summary'} className="space-y-2.5">
        {customerActive && (
          <div className="flex flex-wrap items-center justify-between gap-2 px-1">
            <div className="flex items-center gap-2 text-xs text-slate-600">
              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-blue-50 border border-blue-200 text-blue-700 font-semibold">
                Customer view: {selectedCustomerInfo?.name || 'Selected customer'}
              </span>
              {selectedCustomerInfo?.email && (
                <span className="text-slate-500">{selectedCustomerInfo.email}</span>
              )}
            </div>
            <button
              type="button"
              onClick={() => updateFilters({ customer: '' }, 1)}
              className="text-xs font-medium text-blue-700 hover:underline"
            >
              Show all customers
            </button>
          </div>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3.5">
          <div className="surface-card p-4 flex flex-col justify-between transition-transform hover:-translate-y-0.5">
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-semibold text-[#9aa8c2] uppercase tracking-wider">Payments</span>
              <span className="w-8 h-8 rounded-lg bg-blue-500/15 border border-blue-400/25 text-blue-300 flex items-center justify-center">
                <Layers className="w-4 h-4" />
              </span>
            </div>
            <div className="mt-2.5 text-2xl font-bold text-[#f5f7ff] tabular-nums">
              {loading ? '—' : summary.total_payments}
            </div>
            <div className="mt-2 flex flex-wrap gap-x-2.5 gap-y-1 text-[11px] tabular-nums">
              <span className="text-emerald-300 font-medium">{summary.successful_payments} success</span>
              <span className="text-amber-300 font-medium">{summary.pending_payments} pending</span>
              <span className="text-rose-300 font-medium">{summary.failed_payments} failed</span>
              {summary.refunded_payments > 0 && (
                <span className="text-violet-300 font-medium">{summary.refunded_payments} refunded</span>
              )}
            </div>
          </div>

          <div className="surface-card p-4 flex flex-col justify-between border-l-2 border-l-emerald-400 transition-transform hover:-translate-y-0.5">
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-semibold text-[#9aa8c2] uppercase tracking-wider">Total Received</span>
              <span className="w-8 h-8 rounded-lg bg-emerald-500/15 border border-emerald-400/25 text-emerald-300 flex items-center justify-center">
                <IndianRupee className="w-4 h-4" />
              </span>
            </div>
            <div className="mt-2.5 text-2xl font-bold text-[#f5f7ff] tabular-nums">
              {loading ? '—' : formatINR(summary.total_received)}
            </div>
            <div className="mt-2 text-[11px] text-[#8294b5]">
              Captured only (excludes pending &amp; failed)
            </div>
          </div>

          <div className="surface-card p-4 flex flex-col justify-between transition-transform hover:-translate-y-0.5">
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-semibold text-[#9aa8c2] uppercase tracking-wider">Applied vs Unapplied</span>
              <span className="w-8 h-8 rounded-lg bg-cyan-500/15 border border-cyan-400/25 text-cyan-300 flex items-center justify-center">
                <Wallet className="w-4 h-4" />
              </span>
            </div>
            <div className="mt-2.5 flex items-baseline gap-2 flex-wrap">
              <span className="text-lg font-bold text-cyan-300 tabular-nums">
                {loading ? '—' : formatINR(summary.total_applied)}
              </span>
              <span className="text-[10px] font-semibold uppercase text-[#7f91b3]">applied</span>
            </div>
            <div className="mt-1.5 text-[11px] text-amber-300 font-medium tabular-nums">
              {loading ? '—' : `${formatINR(summary.total_unapplied)} unapplied`}
            </div>
          </div>

          <div className="surface-card p-4 flex flex-col justify-between transition-transform hover:-translate-y-0.5">
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-semibold text-[#9aa8c2] uppercase tracking-wider">Latest Payment</span>
              <span className="w-8 h-8 rounded-lg bg-violet-500/15 border border-violet-400/25 text-violet-300 flex items-center justify-center">
                <Clock className="w-4 h-4" />
              </span>
            </div>
            <div className="mt-2.5 text-lg font-bold text-[#f5f7ff]">
              {loading ? '—' : (summary.latest_payment_at ? formatShortDate(summary.latest_payment_at) : 'No receipts')}
            </div>
            <div className="mt-2 text-[11px] text-[#8294b5]">
              {summary.latest_payment_at ? 'Most recent captured transaction' : 'Awaiting successful payment'}
            </div>
          </div>
        </div>
      </section>

      {/* Filter Toolbar */}
      <section className="surface-card p-4 space-y-3" aria-label="Payment filters">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Filter className="w-4 h-4 text-slate-500" />
            <h2 className="text-xs font-bold uppercase tracking-wider text-slate-700">Filter Payments</h2>
            {activeFilterCount > 0 && (
              <span className="px-2 py-0.5 rounded-full bg-blue-100 text-blue-700 text-[10px] font-bold">
                {activeFilterCount} active
              </span>
            )}
          </div>
          <div className="flex items-center gap-2">
            {activeFilterCount > 0 && (
              <button
                type="button"
                onClick={clearAllFilters}
                className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-semibold text-slate-600 hover:bg-slate-100 hover:text-slate-900 transition-colors"
              >
                <X className="w-3.5 h-3.5" />
                Clear filters
              </button>
            )}
            <button
              type="button"
              onClick={() => setFiltersOpen((prev) => !prev)}
              className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border border-slate-200 text-xs font-semibold text-slate-600 hover:bg-slate-50 sm:hidden"
            >
              <SlidersHorizontal className="w-3.5 h-3.5" />
              {filtersOpen ? 'Hide' : 'Show'}
            </button>
          </div>
        </div>

        <div className={`grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-3 ${filtersOpen ? '' : 'hidden sm:grid'}`}>
          <CustomerSearchSelect
            value={filters.customer}
            onChange={(customerId) => updateFilters({ customer: customerId }, 1)}
            onSelectCustomer={setSelectedCustomerInfo}
          />

          <div className="relative">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              type="text"
              value={searchDraft}
              onChange={(event) => setSearchDraft(event.target.value)}
              placeholder="Ref ID, UTR, provider ID, invoice #"
              aria-label="Search payments by reference, UTR, provider ID, or invoice number"
              className="w-full h-10 pl-9 pr-8 rounded-xl border border-slate-200 bg-white text-xs text-slate-800 placeholder:text-slate-400 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/15"
            />
            {searchDraft && (
              <button
                type="button"
                onClick={() => {
                  setSearchDraft('');
                  updateFilters({ search: '' }, 1);
                }}
                aria-label="Clear search query"
                className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-700"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            )}
          </div>

          <select
            aria-label="Filter by payment status"
            value={filters.status}
            onChange={(event) => updateFilters({ status: event.target.value }, 1)}
            className="w-full h-10 px-3 rounded-xl border border-slate-200 bg-white text-xs text-slate-700 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/15"
          >
            {PAYMENT_STATUS_OPTIONS.map((opt) => (
              <option key={opt.value || 'all'} value={opt.value}>{opt.label}</option>
            ))}
          </select>

          <select
            aria-label="Filter by reconciliation status"
            value={filters.reconciliation_status}
            onChange={(event) => updateFilters({ reconciliation_status: event.target.value }, 1)}
            className="w-full h-10 px-3 rounded-xl border border-slate-200 bg-white text-xs text-slate-700 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/15"
          >
            {RECONCILIATION_STATUS_OPTIONS.map((opt) => (
              <option key={opt.value || 'all'} value={opt.value}>{opt.label}</option>
            ))}
          </select>

          <select
            aria-label="Filter by payment method"
            value={filters.payment_method}
            onChange={(event) => updateFilters({ payment_method: event.target.value }, 1)}
            className="w-full h-10 px-3 rounded-xl border border-slate-200 bg-white text-xs text-slate-700 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/15"
          >
            {PAYMENT_METHOD_OPTIONS.map((opt) => (
              <option key={opt.value || 'all'} value={opt.value}>{opt.label}</option>
            ))}
          </select>

          <input
            type="date"
            aria-label="Start date"
            value={filters.start_date}
            onChange={(event) => updateFilters({ start_date: event.target.value }, 1)}
            className="w-full h-10 px-3 rounded-xl border border-slate-200 bg-white text-xs text-slate-700 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/15"
          />

          <input
            type="date"
            aria-label="End date"
            value={filters.end_date}
            onChange={(event) => updateFilters({ end_date: event.target.value }, 1)}
            className="w-full h-10 px-3 rounded-xl border border-slate-200 bg-white text-xs text-slate-700 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/15"
          />

          <select
            aria-label="Sort payments"
            value={filters.ordering}
            onChange={(event) => updateFilters({ ordering: event.target.value }, 1)}
            className="w-full h-10 px-3 rounded-xl border border-slate-200 bg-white text-xs text-slate-700 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/15"
          >
            {PAYMENT_SORT_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>{opt.label}</option>
            ))}
          </select>
        </div>

        {filters.invoice && (
          <div className="flex flex-wrap items-center gap-2 pt-1">
            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-indigo-50 border border-indigo-200 text-[11px] font-semibold text-indigo-700">
              Filtered to invoice ID: <code className="font-mono text-[10px]">{filters.invoice.slice(0, 8)}...</code>
              <button
                type="button"
                onClick={() => updateFilters({ invoice: '' }, 1)}
                aria-label="Clear invoice filter"
                className="ml-0.5 hover:text-indigo-950"
              >
                <X className="w-3 h-3" />
              </button>
            </span>
          </div>
        )}
      </section>

      {loadError && (
        <div className="state-error" role="alert">
          <span>{loadError}</span>
          <button type="button" className="button-secondary" onClick={() => void fetchPayments(true)}>
            Retry
          </button>
        </div>
      )}

      {/* Transactions Table */}
      <div className="surface-card overflow-hidden">
        <div className="px-5 py-3.5 border-b border-slate-100 flex flex-wrap items-center justify-between gap-2 bg-slate-50/50">
          <div className="text-xs font-semibold text-slate-700">
            Transaction Ledger
            <span className="ml-2 font-normal text-slate-500 tabular-nums">
              {loading ? 'Loading...' : `${pageInfo.count} ${pageInfo.count === 1 ? 'record' : 'records'}`}
            </span>
          </div>
          <div className="text-[11px] text-slate-400">
            Click any row to inspect provenance &amp; allocation
          </div>
        </div>

        <div className="table-scroll">
          <table className="data-table">
            <thead>
              <tr>
                <th>Reference / Method</th>
                <th>Customer</th>
                <th className="text-right">Amount</th>
                <th>Status</th>
                <th>Reconciliation</th>
                <th>Date</th>
                <th>Invoice</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                Array.from({ length: 5 }).map((_, i) => (
                  <tr key={i} className="animate-pulse">
                    <td><div className="h-4 w-36 bg-slate-200 rounded" /></td>
                    <td><div className="h-4 w-28 bg-slate-200 rounded" /></td>
                    <td><div className="h-4 w-20 bg-slate-200 rounded ml-auto" /></td>
                    <td><div className="h-5 w-16 bg-slate-200 rounded-full" /></td>
                    <td><div className="h-5 w-24 bg-slate-200 rounded-full" /></td>
                    <td><div className="h-4 w-24 bg-slate-200 rounded" /></td>
                    <td><div className="h-4 w-20 bg-slate-200 rounded" /></td>
                  </tr>
                ))
              ) : payments.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-6 py-16 text-center">
                    <div className="flex flex-col items-center justify-center max-w-sm mx-auto">
                      <div className="w-12 h-12 bg-slate-100 rounded-2xl flex items-center justify-center mb-3 text-slate-400">
                        <CreditCard className="w-6 h-6" />
                      </div>
                      <h3 className="text-sm font-bold text-slate-900">
                        {activeFilterCount > 0 ? 'No matching payments' : 'No payments recorded yet'}
                      </h3>
                      <p className="text-xs text-slate-500 mt-1">
                        {activeFilterCount > 0
                          ? 'Try adjusting or clearing your filters to view more transactions.'
                          : 'Import a bank statement or simulate a development payment to get started.'}
                      </p>
                      {activeFilterCount > 0 && (
                        <button type="button" onClick={clearAllFilters} className="button-secondary mt-4">
                          Clear all filters
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ) : (
                payments.map((payment) => {
                  const unapplied = parseMoney(payment.unapplied_amount);
                  const applied = parseMoney(payment.applied_amount);
                  const isCaptured = payment.status === 'SUCCESS' || payment.status === 'REFUNDED';
                  return (
                    <motion.tr
                      key={payment.id}
                      initial={{ opacity: 0 }}
                      animate={{ opacity: 1 }}
                      transition={{ duration: 0.16 }}
                      onClick={() => setSelectedPayment(payment)}
                      className="cursor-pointer transition-colors hover:bg-blue-50/40"
                    >
                      <td>
                        <div className="font-mono text-[11px] font-semibold text-slate-900">
                          {payment.transaction_reference}
                        </div>
                        <div className="flex flex-wrap items-center gap-1.5 mt-0.5 text-[10px] text-slate-500">
                          <span>{payment.payment_method || payment.source || 'UNKNOWN'}</span>
                          {payment.provider && (
                            <>
                              <span aria-hidden="true">·</span>
                              <span className={payment.provider === 'internal_simulator' ? 'text-amber-700 font-semibold' : ''}>
                                {payment.provider}
                              </span>
                            </>
                          )}
                        </div>
                      </td>
                      <td>
                        {payment.customer_name ? (
                          <button
                            type="button"
                            onClick={(event) => {
                              event.stopPropagation();
                              if (payment.effective_customer_id) {
                                updateFilters({ customer: payment.effective_customer_id }, 1);
                              }
                            }}
                            className="text-left group"
                            title="Filter payments by this customer"
                          >
                            <div className="text-xs font-semibold text-slate-800 group-hover:text-blue-700 group-hover:underline">
                              {payment.customer_name}
                            </div>
                            {payment.customer_email && (
                              <div className="text-[10px] text-slate-400">{payment.customer_email}</div>
                            )}
                          </button>
                        ) : (
                          <span className="text-[11px] text-slate-400">Unassigned</span>
                        )}
                      </td>
                      <td className="text-right tabular-nums">
                        <div className="font-bold text-slate-900 text-xs">{formatINR(payment.amount)}</div>
                        {isCaptured && (
                          <div className="text-[10px] mt-0.5">
                            {applied > 0 && (
                              <span className="text-emerald-700 font-medium">{formatINR(applied)} applied</span>
                            )}
                            {applied > 0 && unapplied > 0 && <span className="text-slate-300"> · </span>}
                            {unapplied > 0 && (
                              <span className="text-amber-700 font-medium">{formatINR(unapplied)} unapplied</span>
                            )}
                          </div>
                        )}
                      </td>
                      <td><StatusBadge status={payment.status} /></td>
                      <td>
                        <div className="flex flex-col gap-1 items-start">
                          {renderReconciliationBadge(payment.reconciliation_state)}
                          {payment.match_type && (
                            <span className="text-[9px] text-slate-500 uppercase tracking-wider font-semibold">
                              {payment.match_type.replaceAll('_', ' ')}
                            </span>
                          )}
                        </div>
                      </td>
                      <td className="text-[11px] text-slate-500 whitespace-nowrap tabular-nums">
                        {formatDateTime(payment.payment_timestamp || payment.created_at)}
                      </td>
                      <td>
                        {payment.invoice ? (
                          <button
                            type="button"
                            onClick={(event) => {
                              event.stopPropagation();
                              updateFilters({ invoice: String(payment.invoice) }, 1);
                            }}
                            className="inline-flex items-center gap-1 text-xs font-semibold text-blue-700 hover:underline"
                            title="Filter payments linked to this invoice"
                          >
                            <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
                            {payment.invoice_number || 'Linked invoice'}
                          </button>
                        ) : payment.candidate_matches?.length ? (
                          <div className="space-y-1">
                            <span className="block text-[10px] font-bold text-amber-700 uppercase tracking-wide">
                              Suggested matches
                            </span>
                            {payment.candidate_matches.slice(0, 2).map((candidate) => (
                              <button
                                key={candidate.invoice_id}
                                type="button"
                                className="block text-left text-[11px] font-medium text-blue-700 hover:underline"
                                onClick={(event) => {
                                  event.stopPropagation();
                                  navigate(`/dashboard/reconciliation?recordId=${payment.reconciliation_record_id}`);
                                }}
                              >
                                {candidate.invoice_number} · {candidate.score}%
                              </button>
                            ))}
                          </div>
                        ) : (
                          <span className="text-[11px] text-slate-400">Unlinked</span>
                        )}
                      </td>
                    </motion.tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>

        <PaginationControls
          page={page}
          count={pageInfo.count}
          hasPrevious={Boolean(pageInfo.previous)}
          hasNext={Boolean(pageInfo.next)}
          loading={loading}
          onPrevious={() => updateFilters({}, Math.max(1, page - 1))}
          onNext={() => updateFilters({}, page + 1)}
        />
      </div>

      <SimulatePaymentModal
        isOpen={isSimulateModalOpen}
        onClose={() => setIsSimulateModalOpen(false)}
        onSuccess={() => void fetchPayments(true)}
      />

      <ImportBankStatementModal
        isOpen={isImportModalOpen}
        onClose={() => setIsImportModalOpen(false)}
        onSuccess={() => void fetchPayments(true)}
      />

      <PaymentDetailModal
        isOpen={Boolean(selectedPayment)}
        onClose={() => setSelectedPayment(null)}
        payment={selectedPayment}
        onReviewCandidates={() => {
          const recordId = selectedPayment?.reconciliation_record_id;
          setSelectedPayment(null);
          if (recordId) navigate(`/dashboard/reconciliation?recordId=${recordId}`);
        }}
      />
    </div>
  );
}
