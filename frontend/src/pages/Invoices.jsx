import React, { useState, useEffect, useCallback } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { Search, Filter, FileText, ChevronDown, X, Check, Plus, Calendar } from 'lucide-react';
import { useSearchParams } from 'react-router-dom';
import axiosInstance, { getApiErrorMessage } from '../api/axios';
import CreateInvoiceModal from '../components/CreateInvoiceModal';
import InvoiceDetailModal from '../components/InvoiceDetailModal';
import PaginationControls from '../components/ui/PaginationControls';
import PageHeader from '../components/ui/PageHeader';
import StatusBadge from '../components/ui/StatusBadge';
import { normalizePageResponse } from '../utils/apiResponse';
import { formatINR, formatShortDate } from '../utils/payments';

const FILTER_OPTIONS = [
  { value: 'ALL', label: 'All statuses' },
  { value: 'DRAFT', label: 'Draft' },
  { value: 'ISSUED', label: 'Issued / Pending' },
  { value: 'PAID', label: 'Paid' },
  { value: 'OVERDUE', label: 'Overdue' },
  { value: 'CANCELLED', label: 'Cancelled' },
];

export default function Invoices() {
  const [searchParams] = useSearchParams();
  const invoiceIdParam = searchParams.get('invoiceId');

  const [invoices, setInvoices] = useState([]);
  const [pageInfo, setPageInfo] = useState({ count: 0, next: null, previous: null });
  const [page, setPage] = useState(1);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [isFilterOpen, setIsFilterOpen] = useState(false);
  const [isCreateModalOpen, setIsCreateModalOpen] = useState(false);
  const [selectedInvoiceId, setSelectedInvoiceId] = useState(invoiceIdParam || null);

  useEffect(() => {
    if (invoiceIdParam) setSelectedInvoiceId(invoiceIdParam);
  }, [invoiceIdParam]);

  const fetchInvoices = useCallback(async () => {
    try {
      setLoading(true);
      const params = { page };
      if (statusFilter !== 'ALL') params.status = statusFilter;
      if (searchQuery.trim()) params.search = searchQuery.trim();
      const res = await axiosInstance.get('/invoices/', { params });
      const normalized = normalizePageResponse(res.data);
      setInvoices(normalized.results);
      setPageInfo(normalized);
      setError('');
    } catch (err) {
      setInvoices([]);
      setPageInfo({ count: 0, next: null, previous: null });
      setError(getApiErrorMessage(err, 'Unable to load invoices.'));
    } finally {
      setLoading(false);
    }
  }, [statusFilter, searchQuery, page]);

  useEffect(() => {
    const timer = setTimeout(() => {
      void fetchInvoices();
    }, 250);
    return () => clearTimeout(timer);
  }, [fetchInvoices]);

  const emptyState = (() => {
    if (statusFilter !== 'ALL') {
      const label = FILTER_OPTIONS.find((o) => o.value === statusFilter)?.label.toLowerCase();
      return { title: `No ${label} invoices found`, desc: 'Try clearing the status filter or searching for another term.' };
    }
    if (searchQuery.trim()) {
      return { title: 'No matching invoices', desc: `No invoices match "${searchQuery.trim()}".` };
    }
    return { title: 'No invoices yet', desc: 'Create your first invoice to start tracking receivables and collections.' };
  })();

  const hasFilters = statusFilter !== 'ALL' || Boolean(searchQuery.trim());

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Billing & receivables"
        title="Invoices"
        description="Create, issue, monitor, and collect payments against customer invoices."
        action={(
          <button
            onClick={() => setIsCreateModalOpen(true)}
            className="button-primary"
          >
            <Plus className="w-4 h-4" />
            <span>Create invoice</span>
          </button>
        )}
      />

      {error && (
        <div className="state-error" role="alert">
          <span>{error}</span>
          <button className="button-secondary" onClick={() => void fetchInvoices()}>Retry</button>
        </div>
      )}

      <div className="surface-card overflow-hidden">
        <div className="card-header">
          <div className="relative w-full sm:w-96">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => { setSearchQuery(e.target.value); setPage(1); }}
              placeholder="Search invoice number or customer…"
              aria-label="Search invoices"
              className="filter-input pl-9 pr-8"
            />
            {searchQuery && (
              <button
                type="button"
                aria-label="Clear invoice search"
                onClick={() => { setSearchQuery(''); setPage(1); }}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-700"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            )}
          </div>

          <div className="flex items-center gap-2 w-full sm:w-auto">
            {hasFilters && (
              <button
                type="button"
                onClick={() => { setStatusFilter('ALL'); setSearchQuery(''); setPage(1); }}
                className="text-xs font-semibold text-slate-500 hover:text-slate-900 px-2"
              >
                Clear
              </button>
            )}
            <div className="relative flex-1 sm:flex-none">
              <button
                type="button"
                onClick={() => setIsFilterOpen((v) => !v)}
                className={`button-secondary w-full sm:w-auto justify-between ${
                  statusFilter !== 'ALL' ? 'border-blue-200 bg-blue-50 text-blue-700' : ''
                }`}
              >
                <span className="inline-flex items-center gap-1.5">
                  <Filter className="w-3.5 h-3.5" />
                  {statusFilter === 'ALL' ? 'Filter status' : FILTER_OPTIONS.find((o) => o.value === statusFilter)?.label}
                </span>
                <ChevronDown className={`w-3.5 h-3.5 transition-transform ${isFilterOpen ? 'rotate-180' : ''}`} />
              </button>

              <AnimatePresence>
                {isFilterOpen && (
                  <motion.div
                    initial={{ opacity: 0, y: 6 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0, y: 6 }}
                    className="absolute right-0 mt-2 w-52 bg-white border border-slate-200 rounded-xl shadow-xl shadow-slate-900/10 overflow-hidden z-20 p-1"
                  >
                    {FILTER_OPTIONS.map((option) => (
                      <button
                        key={option.value}
                        type="button"
                        onClick={() => {
                          setStatusFilter(option.value);
                          setPage(1);
                          setIsFilterOpen(false);
                        }}
                        className={`w-full text-left px-3 py-2 text-xs rounded-lg flex items-center justify-between transition-colors ${
                          statusFilter === option.value
                            ? 'bg-blue-50 text-blue-700 font-semibold'
                            : 'text-slate-700 hover:bg-slate-50'
                        }`}
                      >
                        {option.label}
                        {statusFilter === option.value && <Check className="w-3.5 h-3.5" />}
                      </button>
                    ))}
                  </motion.div>
                )}
              </AnimatePresence>
            </div>
          </div>
        </div>

        <div className="table-scroll">
          <table className="data-table">
            <thead>
              <tr>
                <th>Invoice #</th>
                <th>Customer</th>
                <th>Status</th>
                <th className="text-right">Total</th>
                <th className="text-right">Outstanding</th>
                <th>Due date</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                Array.from({ length: 5 }).map((_, i) => (
                  <tr key={i} className="animate-pulse">
                    <td><div className="h-4 w-24 bg-slate-200 rounded" /></td>
                    <td><div className="h-4 w-28 bg-slate-200 rounded" /></td>
                    <td><div className="h-5 w-16 bg-slate-200 rounded-full" /></td>
                    <td><div className="h-4 w-20 bg-slate-200 rounded ml-auto" /></td>
                    <td><div className="h-4 w-20 bg-slate-200 rounded ml-auto" /></td>
                    <td><div className="h-4 w-24 bg-slate-200 rounded" /></td>
                  </tr>
                ))
              ) : invoices.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-6 py-16 text-center">
                    <div className="flex flex-col items-center justify-center max-w-sm mx-auto">
                      <div className="w-12 h-12 bg-slate-100 rounded-2xl flex items-center justify-center mb-3 text-slate-400">
                        <FileText className="w-6 h-6" />
                      </div>
                      <h3 className="text-sm font-bold text-slate-900">{emptyState.title}</h3>
                      <p className="text-xs text-slate-500 mt-1">{emptyState.desc}</p>
                      {!hasFilters && (
                        <button onClick={() => setIsCreateModalOpen(true)} className="button-primary mt-4">
                          <Plus className="w-3.5 h-3.5" /> Create invoice
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ) : (
                invoices.map((inv) => {
                  const hasOutstanding = inv.outstanding_amount !== undefined && inv.outstanding_amount !== null;
                  return (
                    <tr
                      key={inv.id}
                      onClick={() => setSelectedInvoiceId(inv.id)}
                      className="cursor-pointer hover:bg-blue-50/40"
                    >
                      <td>
                        <div className="font-mono text-xs font-bold text-slate-900">{inv.invoice_number}</div>
                        {inv.issue_date && (
                          <div className="text-[10px] text-slate-400 mt-0.5">Issued {formatShortDate(inv.issue_date)}</div>
                        )}
                      </td>
                      <td className="text-xs font-medium text-slate-700">{inv.customer_name || '—'}</td>
                      <td><StatusBadge status={inv.status} /></td>
                      <td className="text-right ledger-amount text-xs">{formatINR(inv.total_amount)}</td>
                      <td className="text-right tabular-nums text-xs font-semibold">
                        {hasOutstanding ? (
                          <span className={Number(inv.outstanding_amount) > 0 ? 'text-rose-700' : 'text-emerald-700'}>
                            {formatINR(inv.outstanding_amount)}
                          </span>
                        ) : (
                          <span className="text-slate-400">—</span>
                        )}
                      </td>
                      <td className="text-xs text-slate-500 whitespace-nowrap">
                        <span className="inline-flex items-center gap-1.5">
                          <Calendar className="w-3.5 h-3.5 text-slate-400" />
                          {inv.due_date ? formatShortDate(inv.due_date) : '—'}
                        </span>
                      </td>
                    </tr>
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
          onPrevious={() => setPage((value) => Math.max(1, value - 1))}
          onNext={() => setPage((value) => value + 1)}
        />
      </div>

      {isCreateModalOpen && (
        <CreateInvoiceModal
          onClose={() => setIsCreateModalOpen(false)}
          onSuccess={() => void fetchInvoices()}
        />
      )}

      {selectedInvoiceId && (
        <InvoiceDetailModal
          invoiceId={selectedInvoiceId}
          onClose={() => setSelectedInvoiceId(null)}
          onUpdated={() => { void fetchInvoices(); }}
        />
      )}
    </div>
  );
}
