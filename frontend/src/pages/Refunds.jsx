import { useCallback, useEffect, useMemo, useState } from 'react';
import { ArrowUpRight, ExternalLink, Search, X } from 'lucide-react';
import { Link } from 'react-router-dom';
import axiosInstance, { getApiErrorMessage } from '../api/axios';
import { useToast } from '../context/ToastContext';
import PageHeader from '../components/ui/PageHeader';
import StatusBadge from '../components/ui/StatusBadge';
import PaginationControls from '../components/ui/PaginationControls';
import DemoModeNotice from '../components/ui/DemoModeNotice';
import { canSimulateRefund, normalizePageResponse } from '../utils/apiResponse';

const FILTERS = [['', 'All statuses'], ['REFUND_PENDING', 'Pending'], ['REFUND_PROCESSING', 'Processing'], ['REFUNDED', 'Refunded'], ['REFUND_FAILED', 'Failed'], ['CANCELLED', 'Cancelled']];
const money = (value) => new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR' }).format(Number(value || 0));

export default function Refunds() {
  const { addToast } = useToast();
  const [refunds, setRefunds] = useState([]);
  const [pageInfo, setPageInfo] = useState({ count: 0, next: null, previous: null });
  const [page, setPage] = useState(1);
  const [status, setStatus] = useState('');
  const [ordering, setOrdering] = useState('-created_at');
  const [query, setQuery] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [selected, setSelected] = useState(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const { data } = await axiosInstance.get('/refunds/', { params: { page, ordering, ...(status ? { status } : {}) } });
      const normalized = normalizePageResponse(data);
      setRefunds(normalized.results); setPageInfo(normalized); setError('');
    } catch (err) { setRefunds([]); setPageInfo({ count: 0, next: null, previous: null }); setError(getApiErrorMessage(err, 'Unable to load refunds.')); }
    finally { setLoading(false); }
  }, [page, status, ordering]);
  useEffect(() => { void load(); }, [load]);

  const visible = useMemo(() => {
    const term = query.trim().toLowerCase();
    return term ? refunds.filter((refund) => [refund.customer_name, refund.original_payment_reference, refund.invoice_number, refund.status, refund.reference].some((value) => String(value || '').toLowerCase().includes(term))) : refunds;
  }, [query, refunds]);

  async function processRefund(refund) {
    if (!window.confirm(`Run the simulated refund action for ${money(refund.amount)}? This updates the internal ledger only and does not transfer funds.`)) return;
    setBusy(true);
    try {
      await axiosInstance.post(`/refunds/${refund.id}/process/`, { method: refund.method || 'BANK_TRANSFER' });
      addToast('Simulated refund recorded in the internal ledger. Bank/provider settlement is not confirmed.', 'success');
      await load();
      if (selected?.id === refund.id) {
        const { data } = await axiosInstance.get(`/refunds/${refund.id}/`);
        setSelected(data);
      }
    } catch (err) { addToast(getApiErrorMessage(err, 'Refund processing failed.'), 'error'); }
    finally { setBusy(false); }
  }

  async function showDetails(id) {
    setBusy(true);
    try { const { data } = await axiosInstance.get(`/refunds/${id}/`); setSelected(data); }
    catch (err) { addToast(getApiErrorMessage(err, 'Could not load refund details.'), 'error'); }
    finally { setBusy(false); }
  }

  const breakdown = selected?.financial_breakdown;
  const rec = selected?.reconciliation_summary;
  const timeline = selected?.audit_timeline || [];

  return (
    <section className="space-y-5">
      <PageHeader
        eyebrow="Adjustments & returns"
        title="Refunds"
        description="Review backend-created refund obligations, canonical calculation breakdowns, and internal ledger processing status."
      />
      <DemoModeNotice compact title="Local Demo Mode — simulated refunds only">
        Refund processing runs only when backend <code>DEBUG=True</code> and updates the internal ledger without transferring funds or confirming provider settlement.
      </DemoModeNotice>
      <div className="surface-card overflow-hidden">
        <div className="card-header">
          <label className="relative w-full sm:max-w-sm">
            <span className="sr-only">Search loaded refunds</span>
            <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400 pointer-events-none" />
            <input
              className="filter-input pl-9"
              placeholder="Search customer, ref, invoice on this page…"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
          </label>
          <div className="flex flex-wrap gap-2">
            <select
              className="filter-select"
              value={status}
              onChange={(e) => { setStatus(e.target.value); setPage(1); }}
              aria-label="Filter refund status"
            >
              {FILTERS.map(([value, label]) => <option value={value} key={value}>{label}</option>)}
            </select>
            <select
              className="filter-select"
              value={ordering}
              onChange={(e) => { setOrdering(e.target.value); setPage(1); }}
              aria-label="Sort refunds"
            >
              <option value="-created_at">Newest first</option>
              <option value="created_at">Oldest first</option>
            </select>
          </div>
        </div>
        {error && <div className="state-error m-4" role="alert">{error}<button className="button-secondary" onClick={() => void load()}>Retry</button></div>}
        <div className="table-scroll">
          <table className="data-table">
            <thead><tr><th>Customer</th><th>Payment reference</th><th>Invoice</th><th className="text-right">Amount</th><th>Status</th><th>Updated</th><th className="text-right">Actions</th></tr></thead>
            <tbody>
              {loading ? <tr><td colSpan="7" className="empty-cell">Loading refunds…</td></tr> : visible.length === 0 ? <tr><td colSpan="7" className="empty-cell">{query ? 'No refunds on this page match your search.' : 'No refund obligations found.'}</td></tr> : visible.map((refund) => (
                <tr key={refund.id} className="cursor-pointer hover:bg-blue-50/40" onClick={() => void showDetails(refund.id)}>
                  <td className="font-semibold text-slate-900">{refund.customer_name || 'Customer unavailable'}</td>
                  <td className="font-mono text-xs">{refund.original_payment_reference || '—'}</td>
                  <td className="text-xs">{refund.invoice_number || '—'}</td>
                  <td className="text-right ledger-amount text-xs">{money(refund.amount)}</td>
                  <td><StatusBadge status={refund.status} /></td>
                  <td className="whitespace-nowrap text-xs text-slate-500 tabular-nums">{refund.processed_at ? new Date(refund.processed_at).toLocaleString() : new Date(refund.created_at).toLocaleString()}</td>
                  <td className="text-right"><div className="inline-flex flex-wrap justify-end gap-2"><button className="button-secondary" disabled={busy} onClick={(e) => { e.stopPropagation(); void showDetails(refund.id); }}>Details</button>{canSimulateRefund(refund.status, busy) && <button className="button-primary" disabled={busy} onClick={(e) => { e.stopPropagation(); void processRefund(refund); }}><ArrowUpRight size={14} />Simulate</button>}</div></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <PaginationControls page={page} count={pageInfo.count} hasPrevious={Boolean(pageInfo.previous)} hasNext={Boolean(pageInfo.next)} loading={loading} onPrevious={() => setPage((value) => Math.max(1, value - 1))} onNext={() => setPage((value) => value + 1)} />
      </div>

      {selected && (
        <div className="dialog-backdrop" role="presentation" onMouseDown={(e) => e.target === e.currentTarget && setSelected(null)}>
          <div className="dialog-card max-w-2xl space-y-5" role="dialog" aria-modal="true" aria-labelledby="refund-detail-heading">
            <header className="flex items-start justify-between gap-3 border-b border-slate-100 pb-3">
              <div>
                <h2 id="refund-detail-heading" className="text-lg font-semibold text-slate-900">Refund details</h2>
                <p className="mt-0.5 font-mono text-[11px] text-slate-500">{selected.id}</p>
              </div>
              <button className="icon-button" aria-label="Close refund details" onClick={() => setSelected(null)}><X size={18} /></button>
            </header>

            <section className="grid grid-cols-2 gap-3 rounded-xl border border-slate-200 bg-slate-50 p-4 text-sm sm:grid-cols-4">
              <div><span className="block text-[11px] text-slate-500">Status</span><div className="mt-1"><StatusBadge status={selected.status} /></div></div>
              <div><span className="block text-[11px] text-slate-500">Refund amount</span><strong className="mt-1 block text-slate-900">{money(selected.amount)}</strong></div>
              <div><span className="block text-[11px] text-slate-500">Origin</span><strong className="mt-1 block text-slate-800">{selected.origin_type === 'OVERPAYMENT' ? 'Overpayment' : 'Manual / Other'}</strong></div>
              <div><span className="block text-[11px] text-slate-500">Refund scope</span><strong className="mt-1 block text-slate-800">{breakdown?.is_full_refund ? 'Full refund' : 'Partial refund'}</strong></div>
            </section>

            <section className="space-y-1.5">
              <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500">Reason for refund</h3>
              <p className="rounded-lg border border-blue-100 bg-blue-50/60 p-3 text-sm leading-relaxed text-slate-800">{selected.explanation || selected.reason || 'No reason recorded.'}</p>
            </section>

            {breakdown && (
              <section className="space-y-2">
                <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500">Financial calculation</h3>
                <div className="grid grid-cols-2 gap-2.5 text-xs sm:grid-cols-3">
                  {[
                    ['Original payment', money(breakdown.original_payment_amount)],
                    ['Applied to invoice', money(breakdown.original_payment_applied_amount)],
                    ['Unapplied excess', money(breakdown.original_payment_unapplied_amount)],
                    ['Invoice face value', breakdown.invoice_total_amount != null ? money(breakdown.invoice_total_amount) : '—'],
                    ['Invoice outstanding', breakdown.invoice_outstanding_amount != null ? money(breakdown.invoice_outstanding_amount) : '—'],
                    ['Remaining refundable', money(breakdown.remaining_refundable_amount)],
                  ].map(([label, value]) => (
                    <div key={label} className="rounded-lg border border-slate-200 bg-white p-2.5">
                      <span className="block text-slate-500">{label}</span>
                      <strong className="mt-0.5 block text-sm text-slate-900">{value}</strong>
                    </div>
                  ))}
                </div>
              </section>
            )}

            <section className="grid gap-4 sm:grid-cols-2">
              <div className="rounded-xl border border-slate-200 p-3.5 text-xs space-y-1.5">
                <h3 className="font-bold uppercase tracking-wider text-slate-500">Original payment & invoice</h3>
                <p>Payment ref: <strong className="font-mono">{selected.original_payment_reference || '—'}</strong></p>
                <p>Payment status: <strong>{breakdown?.original_payment_status || '—'}</strong></p>
                <p>Method / provider: <strong>{breakdown?.original_payment_method || '—'}</strong> ({breakdown?.original_payment_provider || '—'})</p>
                <p>Invoice: <strong>{selected.invoice_number || 'Unlinked'}</strong> {breakdown?.invoice_status ? `(${breakdown.invoice_status})` : ''}</p>
                <div className="flex flex-wrap gap-3 pt-1">
                  {selected.invoice && <Link to="/dashboard/invoices" className="inline-flex items-center gap-1 font-semibold text-blue-700 hover:underline">Invoices <ExternalLink size={12} /></Link>}
                  <Link to="/dashboard/payments" className="inline-flex items-center gap-1 font-semibold text-blue-700 hover:underline">Payments <ExternalLink size={12} /></Link>
                </div>
              </div>

              <div className="rounded-xl border border-slate-200 p-3.5 text-xs space-y-1.5">
                <h3 className="font-bold uppercase tracking-wider text-slate-500">Customer</h3>
                {selected.customer_detail ? (
                  <>
                    <p className="text-sm font-semibold text-slate-900">{selected.customer_detail.name}</p>
                    <p className="text-slate-600">{selected.customer_detail.email || 'No email recorded'}</p>
                    <p className="text-slate-600">{selected.customer_detail.phone_number || 'No phone recorded'}</p>
                    <Link to={`/dashboard/customers?customerId=${selected.customer_detail.id}`} className="inline-flex items-center gap-1 pt-1 font-semibold text-blue-700 hover:underline">Open customer profile <ExternalLink size={12} /></Link>
                  </>
                ) : (
                  <p className="text-slate-500">No customer linked to this refund obligation.</p>
                )}
              </div>
            </section>

            <section className="rounded-xl border border-slate-200 p-3.5 text-xs space-y-1.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="font-bold uppercase tracking-wider text-slate-500">Reconciliation</h3>
                {rec?.id && <Link to={`/dashboard/reconciliation?recordId=${rec.id}`} className="inline-flex items-center gap-1 font-semibold text-blue-700 hover:underline">Open workstation <ExternalLink size={12} /></Link>}
              </div>
              {rec ? (
                <p className="text-slate-700">
                  Match: <strong>{String(rec.match_type || '').replaceAll('_', ' ')}</strong> · Status: <strong>{rec.status}</strong> · Confidence: <strong>{rec.confidence_score ?? '—'}%</strong> · Difference: <strong>{money(rec.difference_amount)}</strong>
                  {rec.matching_reason ? ` — ${rec.matching_reason}` : ''}
                </p>
              ) : (
                <p className="text-slate-500">No reconciliation record is currently linked to this refund or original payment.</p>
              )}
            </section>

            <section className="space-y-2">
              <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500">Audit timeline</h3>
              {timeline.length ? (
                <ol className="space-y-2 border-l-2 border-slate-200 pl-3.5 text-xs">
                  {timeline.map((item, idx) => (
                    <li key={`${item.event}-${idx}`} className="space-y-0.5">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <strong className="text-slate-900">{item.label}</strong>
                        <span className="text-[11px] text-slate-500">{item.timestamp ? new Date(item.timestamp).toLocaleString() : 'Timestamp unavailable'}</span>
                      </div>
                      <p className="text-slate-600">{item.detail}{item.actor ? ` · Actor: ${item.actor}` : ''}</p>
                    </li>
                  ))}
                </ol>
              ) : (
                <p className="text-xs text-slate-500">No persisted audit events were found for this refund.</p>
              )}
            </section>

            {selected.failure_reason && (
              <p className="rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-800"><strong>Failure details:</strong> {selected.failure_reason}</p>
            )}

            <footer className="space-y-2 border-t border-slate-100 pt-3">
              <p className="text-[11px] leading-relaxed text-slate-500">
                <strong>Processing status & limitations:</strong> Method <strong>{selected.method || '—'}</strong> · Ref <strong>{selected.reference || '—'}</strong> · Processed at <strong>{selected.processed_at ? new Date(selected.processed_at).toLocaleString() : '—'}</strong>. {selected.settlement_disclaimer || 'Internal ledger status only; external bank settlement is not verified.'}
              </p>
              <div className="flex justify-end gap-2">
                {canSimulateRefund(selected.status, busy) && <button className="button-secondary" disabled={busy} onClick={() => processRefund(selected)}><ArrowUpRight size={14} />Simulate refund</button>}
                <button className="button-primary" onClick={() => setSelected(null)}>Close</button>
              </div>
            </footer>
          </div>
        </div>
      )}
    </section>
  );
}
