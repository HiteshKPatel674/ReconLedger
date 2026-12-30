import React, { useState, useEffect, useCallback, useMemo } from 'react';
import { GitCompareArrows, Search } from 'lucide-react';
import axiosInstance, { getApiErrorMessage } from '../api/axios';
import ReconciliationDetailModal from '../components/ReconciliationDetailModal';
import PaginationControls from '../components/ui/PaginationControls';
import PageHeader from '../components/ui/PageHeader';
import StatusBadge from '../components/ui/StatusBadge';
import { ErrorState } from '../components/ui/AsyncState';
import { normalizePageResponse } from '../utils/apiResponse';
import { formatINR, formatShortDate } from '../utils/payments';

export default function ReconciliationHistory() {
  const [history, setHistory] = useState([]);
  const [pageInfo, setPageInfo] = useState({ count: 0, next: null, previous: null });
  const [page, setPage] = useState(1);
  const [query, setQuery] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [selectedRecordId, setSelectedRecordId] = useState(null);

  const fetchHistory = useCallback(async () => {
    try {
      const res = await axiosInstance.get('/reconciliation/history/', { params: { page } });
      const normalized = normalizePageResponse(res.data);
      setHistory(normalized.results);
      setPageInfo(normalized);
      setError('');
    } catch (err) {
      setHistory([]);
      setPageInfo({ count: 0, next: null, previous: null });
      setError(getApiErrorMessage(err, 'Unable to load reconciliation history.'));
    } finally {
      setLoading(false);
    }
  }, [page]);

  useEffect(() => {
    void fetchHistory();
  }, [fetchHistory]);

  const visible = useMemo(() => {
    const term = query.trim().toLowerCase();
    return term
      ? history.filter((record) =>
          [
            record.match_type,
            record.status,
            record.payment?.transaction_reference,
            record.invoice?.invoice_number,
            record.candidate_invoice?.invoice_number,
            record.received_amount,
          ].some((value) => String(value || '').toLowerCase().includes(term)),
        )
      : history;
  }, [history, query]);

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Audit archive"
        title="Reconciliation history"
        description="Finalized reconciliation decisions. This archive is distinct from background Celery or statement-import jobs."
      />

      {error && <ErrorState title="Could not load history" description={error} onRetry={() => void fetchHistory()} />}

      <div className="surface-card overflow-hidden">
        <div className="card-header">
          <div className="relative w-full sm:w-80">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search reference, invoice, status…"
              aria-label="Search reconciliation history"
              className="filter-input pl-9"
            />
          </div>
          <span className="text-xs text-slate-500 tabular-nums">
            {loading ? 'Loading…' : `${pageInfo.count} finalized records`}
          </span>
        </div>

        <div className="table-scroll">
          <table className="data-table">
            <thead>
              <tr>
                <th>Date</th>
                <th>Match type</th>
                <th>Invoice</th>
                <th className="text-right">Received</th>
                <th className="text-center">Confidence</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                Array.from({ length: 5 }).map((_, i) => (
                  <tr key={i} className="animate-pulse">
                    <td><div className="h-4 w-20 bg-slate-200 rounded" /></td>
                    <td><div className="h-5 w-24 bg-slate-200 rounded" /></td>
                    <td><div className="h-4 w-24 bg-slate-200 rounded" /></td>
                    <td><div className="h-4 w-20 bg-slate-200 rounded ml-auto" /></td>
                    <td><div className="h-4 w-12 bg-slate-200 rounded mx-auto" /></td>
                    <td><div className="h-5 w-20 bg-slate-200 rounded-full" /></td>
                  </tr>
                ))
              ) : visible.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-6 py-16 text-center">
                    <div className="flex flex-col items-center justify-center">
                      <div className="w-12 h-12 bg-slate-100 rounded-2xl flex items-center justify-center mb-3 text-slate-400">
                        <GitCompareArrows className="w-6 h-6" />
                      </div>
                      <h3 className="text-sm font-bold text-slate-900">No history found</h3>
                      <p className="text-xs text-slate-500 mt-1">
                        {query ? 'No finalized records on this page match your search.' : 'Finalized reconciliation decisions will appear here.'}
                      </p>
                    </div>
                  </td>
                </tr>
              ) : (
                visible.map((record) => (
                  <tr
                    key={record.id}
                    onClick={() => setSelectedRecordId(record.id)}
                    className="cursor-pointer hover:bg-blue-50/40"
                  >
                    <td className="text-xs text-slate-500 whitespace-nowrap tabular-nums">{formatShortDate(record.created_at)}</td>
                    <td>
                      <div className="flex flex-col items-start gap-1">
                        <span className="px-2 py-0.5 rounded-md text-[10px] font-bold bg-indigo-50 text-indigo-700 border border-indigo-100">
                          {String(record.match_type || '').replaceAll('_', ' ')}
                        </span>
                        {record.refund_summary && (
                          <span className={`px-2 py-0.5 rounded text-[9px] font-bold uppercase tracking-wider border ${
                            parseFloat(record.refund_summary.total_pending) > 0
                              ? 'bg-amber-50 text-amber-800 border-amber-200'
                              : parseFloat(record.refund_summary.total_refunded) > 0
                                ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                                : 'bg-slate-50 text-slate-600 border-slate-200'
                          }`}>
                            Refund {parseFloat(record.refund_summary.total_pending) > 0 ? 'pending' : 'recorded'}
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="text-xs font-medium text-slate-800">
                      {(record.invoice || record.candidate_invoice)?.invoice_number || 'Unlinked'}
                    </td>
                    <td className="text-right ledger-amount text-xs">{formatINR(record.received_amount)}</td>
                    <td className="text-center text-xs font-semibold tabular-nums text-slate-700">{record.confidence_score}%</td>
                    <td><StatusBadge status={record.status} /></td>
                  </tr>
                ))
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

      {selectedRecordId && (
        <ReconciliationDetailModal
          recordId={selectedRecordId}
          onClose={() => setSelectedRecordId(null)}
          onActionSuccess={() => void fetchHistory()}
        />
      )}
    </div>
  );
}
