import React, { useState, useEffect, useCallback, useMemo } from 'react';
import { useSearchParams, Link } from 'react-router-dom';
import { GitCompareArrows, Search, ArrowRight, CheckCircle2, ArrowLeft } from 'lucide-react';
import axiosInstance from '../api/axios';
import ReconciliationDetailModal from '../components/ReconciliationDetailModal';
import PageHeader from '../components/ui/PageHeader';
import { ErrorState } from '../components/ui/AsyncState';
import { useToast } from '../context/ToastContext';
import { formatINR } from '../utils/payments';

export default function ReviewQueue() {
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [searchQuery, setSearchQuery] = useState('');

  const [searchParams, setSearchParams] = useSearchParams();
  const [selectedRecordId, setSelectedRecordId] = useState(searchParams.get('recordId') || null);

  const [priorityFilter, setPriorityFilter] = useState('All');
  const [matchTypeFilter, setMatchTypeFilter] = useState('All');
  const [paymentStatusFilter, setPaymentStatusFilter] = useState('All');

  const { addToast } = useToast();

  const fetchQueue = useCallback(async () => {
    try {
      setLoading(true);
      const params = {};
      if (priorityFilter !== 'All') params.priority = priorityFilter;
      if (matchTypeFilter !== 'All') params.match_type = matchTypeFilter;
      if (paymentStatusFilter !== 'All') params.payment_status = paymentStatusFilter;

      const response = await axiosInstance.get('/dashboard/reconciliation/review-queue/', { params });
      setItems(Array.isArray(response.data) ? response.data : (response.data?.results || []));
      setError(null);
    } catch {
      setError('Failed to load review queue. Please try again.');
      addToast('Failed to load review queue', 'error');
    } finally {
      setLoading(false);
    }
  }, [priorityFilter, matchTypeFilter, paymentStatusFilter, addToast]);

  useEffect(() => {
    void fetchQueue();
  }, [fetchQueue]);

  const visibleItems = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return items;
    return items.filter((item) =>
      [
        item.candidate_invoice?.invoice_number,
        item.match_type,
        item.received_amount,
        item.difference_amount,
        item.payment?.transaction_reference,
        item.review_priority,
      ].some((v) => String(v ?? '').toLowerCase().includes(q)),
    );
  }, [items, searchQuery]);

  const getPriorityBadge = (priority) => {
    switch (priority) {
      case 'HIGH':
        return <span className="status-badge status-badge-negative"><span aria-hidden="true" />High</span>;
      case 'MEDIUM':
        return <span className="status-badge status-badge-warning"><span aria-hidden="true" />Medium</span>;
      case 'LOW':
        return <span className="inline-flex items-center gap-1.5 rounded-full border border-blue-200 bg-blue-50 px-2.5 py-0.5 text-[10px] font-bold text-blue-700"><span className="h-1.5 w-1.5 rounded-full bg-current" aria-hidden="true" />Low</span>;
      default:
        return <span className="status-badge status-badge-neutral"><span aria-hidden="true" />None</span>;
    }
  };

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Reconciliation review"
        title="Manual Review Queue"
        description="Investigate uncertain matches, partial payments, and overpayments before confirming ledger updates."
        action={(
          <Link to="/dashboard/reconciliation" className="button-secondary">
            <ArrowLeft className="w-3.5 h-3.5" />
            <span>Workstation</span>
          </Link>
        )}
      />

      <div className="surface-card overflow-hidden">
        <div className="card-header">
          <div className="relative w-full lg:w-80">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search loaded queue…"
              aria-label="Search review queue"
              className="filter-input pl-9"
            />
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Filter by priority"
              value={priorityFilter}
              onChange={(e) => setPriorityFilter(e.target.value)}
              className="filter-select"
            >
              <option value="All">All priorities</option>
              <option value="HIGH">High priority</option>
              <option value="MEDIUM">Medium priority</option>
              <option value="LOW">Low priority</option>
            </select>

            <select
              aria-label="Filter by match type"
              value={matchTypeFilter}
              onChange={(e) => setMatchTypeFilter(e.target.value)}
              className="filter-select"
            >
              <option value="All">All match types</option>
              <option value="POSSIBLE_MATCH">Possible match</option>
              <option value="PARTIAL_MATCH">Partial match</option>
              <option value="UNPAID_INVOICE">Unpaid invoice</option>
            </select>

            <select
              aria-label="Filter by payment status"
              value={paymentStatusFilter}
              onChange={(e) => setPaymentStatusFilter(e.target.value)}
              className="filter-select"
            >
              <option value="All">All payment statuses</option>
              <option value="SUCCESS">Success</option>
              <option value="PENDING">Pending</option>
              <option value="FAILED">Failed</option>
            </select>
          </div>
        </div>

        <div className="table-scroll">
          <table className="data-table">
            <thead>
              <tr>
                <th>Priority</th>
                <th>Match type</th>
                <th>Invoice / Payment</th>
                <th>Confidence</th>
                <th className="text-right">Difference</th>
                <th className="text-right">Action</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                Array.from({ length: 5 }).map((_, i) => (
                  <tr key={i} className="animate-pulse">
                    <td><div className="h-5 w-16 bg-slate-200 rounded-full" /></td>
                    <td><div className="h-4 w-24 bg-slate-200 rounded" /></td>
                    <td><div className="h-4 w-32 bg-slate-200 rounded" /></td>
                    <td><div className="h-4 w-20 bg-slate-200 rounded" /></td>
                    <td><div className="h-4 w-20 bg-slate-200 rounded ml-auto" /></td>
                    <td><div className="h-7 w-24 bg-slate-200 rounded-lg ml-auto" /></td>
                  </tr>
                ))
              ) : error ? (
                <tr>
                  <td colSpan={6} className="p-6">
                    <ErrorState title="Could not load review queue" description={error} onRetry={() => void fetchQueue()} />
                  </td>
                </tr>
              ) : visibleItems.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-6 py-16 text-center">
                    <div className="flex flex-col items-center justify-center">
                      <div className="w-12 h-12 bg-emerald-50 text-emerald-600 rounded-2xl flex items-center justify-center mb-3">
                        <CheckCircle2 className="w-6 h-6" />
                      </div>
                      <h3 className="text-sm font-bold text-slate-900">
                        {searchQuery.trim() ? 'No matching items' : 'Queue is clear'}
                      </h3>
                      <p className="text-xs text-slate-500 mt-1">
                        {searchQuery.trim()
                          ? 'No loaded review items match your search.'
                          : 'No items require manual review right now.'}
                      </p>
                    </div>
                  </td>
                </tr>
              ) : (
                visibleItems.map((item) => {
                  const diff = parseFloat(item.difference_amount || '0');
                  return (
                    <tr
                      key={item.id}
                      onClick={() => setSelectedRecordId(item.id)}
                      className="cursor-pointer hover:bg-blue-50/40"
                    >
                      <td className="whitespace-nowrap">{getPriorityBadge(item.review_priority)}</td>
                      <td className="whitespace-nowrap">
                        <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-800">
                          <GitCompareArrows className="w-3.5 h-3.5 text-slate-400" />
                          {String(item.match_type || '').replaceAll('_', ' ')}
                        </span>
                      </td>
                      <td>
                        <div className="text-xs font-bold text-slate-900">
                          {item.candidate_invoice ? item.candidate_invoice.invoice_number : 'No invoice linked'}
                        </div>
                        <div className="text-[11px] text-slate-500 mt-0.5 tabular-nums">
                          {formatINR(item.received_amount)} received
                        </div>
                        {item.payment?.source && (
                          <div className="text-[10px] text-slate-400 font-semibold uppercase tracking-wider mt-0.5">
                            {item.payment.source}{item.payment.provider === 'internal_simulator' ? ' · DEMO' : ''}
                          </div>
                        )}
                      </td>
                      <td className="whitespace-nowrap">
                        <div className="flex items-center gap-2">
                          <div className="w-16 h-2 bg-slate-100 rounded-full overflow-hidden">
                            <div
                              className={`h-full rounded-full ${item.confidence_score >= 90 ? 'bg-emerald-500' : item.confidence_score >= 70 ? 'bg-amber-500' : 'bg-rose-500'}`}
                              style={{ width: `${Math.max(item.confidence_score || 0, 8)}%` }}
                            />
                          </div>
                          <span className="text-xs font-semibold tabular-nums text-slate-700">{item.confidence_score}%</span>
                        </div>
                      </td>
                      <td className="text-right whitespace-nowrap tabular-nums">
                        <div className={`text-xs font-bold ${diff > 0 ? 'text-amber-700' : diff < 0 ? 'text-slate-900' : 'text-emerald-700'}`}>
                          {formatINR(Math.abs(diff))}
                        </div>
                        {diff > 0 && <div className="text-[10px] font-bold uppercase tracking-wider text-amber-600">Overpaid</div>}
                        {diff < 0 && <div className="text-[10px] font-bold uppercase tracking-wider text-slate-500">Underpaid</div>}
                      </td>
                      <td className="text-right whitespace-nowrap">
                        <button
                          type="button"
                          onClick={(e) => { e.stopPropagation(); setSelectedRecordId(item.id); }}
                          className="button-secondary"
                        >
                          Review <ArrowRight className="w-3.5 h-3.5" />
                        </button>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {selectedRecordId && (
        <ReconciliationDetailModal
          recordId={selectedRecordId}
          onClose={() => {
            setSelectedRecordId(null);
            if (searchParams.has('recordId')) {
              const next = new URLSearchParams(searchParams);
              next.delete('recordId');
              setSearchParams(next, { replace: true });
            }
          }}
          onActionSuccess={() => void fetchQueue()}
        />
      )}
    </div>
  );
}
