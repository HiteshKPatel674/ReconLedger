import { useCallback, useEffect, useMemo, useState } from 'react';
import { Activity, ArrowRight, CircleAlert, CircleDollarSign, ClipboardCheck, CreditCard, Play, RefreshCw, Search } from 'lucide-react';
import { Link, useSearchParams } from 'react-router-dom';
import axiosInstance, { getApiErrorMessage } from '../api/axios';
import PageHeader from '../components/ui/PageHeader';
import MetricCard from '../components/ui/MetricCard';
import StatusBadge from '../components/ui/StatusBadge';
import { ErrorState } from '../components/ui/AsyncState';
import PaginationControls from '../components/ui/PaginationControls';
import ReconciliationDetailModal from '../components/ReconciliationDetailModal';
import { useToast } from '../context/ToastContext';

const asPage = (data) => ({ results: Array.isArray(data) ? data : (data?.results || []), count: data?.count ?? (Array.isArray(data) ? data.length : 0), next: data?.next || null, previous: data?.previous || null });
const money = (value) => new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR' }).format(Number(value || 0));
const relatedInvoice = (record) => record.invoice || record.candidate_invoice || record.payment?.invoice;

export default function ReconciliationWorkspace() {
  const { addToast } = useToast();
  const [searchParams, setSearchParams] = useSearchParams();
  const recordIdParam = searchParams.get('recordId');
  const [summary, setSummary] = useState(null);
  const [items, setItems] = useState([]);
  const [kind, setKind] = useState('unmatched-payments');
  const [page, setPage] = useState(1);
  const [query, setQuery] = useState('');
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState('');
  const [selectedId, setSelectedId] = useState(recordIdParam);
  const [runAccepted, setRunAccepted] = useState(null);

  const load = useCallback(async (showSpinner = true) => {
    if (showSpinner) setLoading(true);
    setError('');
    try {
      const [summaryResponse, listResponse] = await Promise.all([
        axiosInstance.get('/reconciliation/summary/'),
        axiosInstance.get(`/reconciliation/${kind}/`, { params: { page } }),
      ]);
      setSummary(summaryResponse.data); setItems(asPage(listResponse.data));
    } catch (err) { setSummary(null); setItems(asPage([])); setError(getApiErrorMessage(err, 'Unable to load reconciliation data.')); }
    finally { setLoading(false); setRefreshing(false); }
  }, [kind, page]);
  useEffect(() => { void load(); }, [load]);
  useEffect(() => { setSelectedId(recordIdParam); }, [recordIdParam]);

  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase();
    if (!needle) return items.results;
    return items.results.filter((record) => {
      const payment = record.payment || {};
      const invoice = relatedInvoice(record) || {};
      return [payment.transaction_reference, payment.provider, invoice.invoice_number, record.match_type, record.status, record.received_amount]
        .some((value) => String(value ?? '').toLowerCase().includes(needle));
    });
  }, [items.results, query]);

  async function runReconciliation() {
    if (!window.confirm('Queue a reconciliation run for this merchant? It may create or update reconciliation records.')) return;
    setRunning(true); setRunAccepted(null);
    try {
      const { data, status } = await axiosInstance.post('/reconciliation/run/');
      if (status === 202) {
        setRunAccepted(data); addToast('Reconciliation run accepted and queued.', 'info');
      } else {
        setRunAccepted({ ...data, completed_synchronously: true }); addToast('Reconciliation run completed.', 'success'); await load(false);
      }
    } catch (err) { addToast(getApiErrorMessage(err, 'Could not start reconciliation.'), 'error'); }
    finally { setRunning(false); }
  }

  function changeKind(nextKind) { setKind(nextKind); setPage(1); setQuery(''); }
  const metrics = summary ? [
    ['Matched invoices', summary.matched_invoices, ClipboardCheck, false],
    ['Unmatched payments', summary.unmatched_payments, CreditCard, false],
    ['Outstanding', summary.total_outstanding, CircleDollarSign, true],
    ['Unapplied funds', summary.total_unapplied, CircleDollarSign, true],
  ] : [];

  return <section className="space-y-5">
    <PageHeader eyebrow="Financial operations" title="Reconciliation" description="Review backend-generated matches, investigate unmatched payments, and run reconciliation." action={<div className="flex flex-wrap gap-2"><Link className="button-secondary" to="/dashboard/reconciliation/review">Manual review queue <ArrowRight size={14} /></Link><Link className="button-secondary" to="/dashboard/history">History</Link><button className="button-primary" disabled={running} onClick={runReconciliation}><Play size={15} />{running ? 'Queueing…' : 'Run reconciliation'}</button></div>} />
    {runAccepted && <div className={`rounded-lg border p-3 text-sm ${runAccepted.completed_synchronously ? 'border-emerald-200 bg-emerald-50 text-emerald-800' : 'border-blue-200 bg-blue-50 text-blue-900'}`} role="status"><strong>{runAccepted.completed_synchronously ? 'Completed: ' : 'Accepted: '}</strong>{runAccepted.detail}{runAccepted.task_id && <span className="ml-1 font-mono text-xs">Task {runAccepted.task_id}</span>}{!runAccepted.completed_synchronously && <p className="mt-1 text-xs">This API only confirms queue acceptance; it does not provide a task-status endpoint. Refresh the summary and lists after the worker finishes to inspect resulting data.</p>}</div>}
    {summary && <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">{metrics.map(([title, value, icon, formatCurrency]) => <MetricCard key={title} title={title} value={value} icon={icon} formatCurrency={formatCurrency} />)}</div>}
    {summary && <div className="surface-card flex flex-wrap gap-x-6 gap-y-2 p-4 text-xs text-gray-600"><span>Total invoices: <strong>{summary.total_invoices}</strong></span><span>Unpaid invoices: <strong>{summary.unpaid_invoices}</strong></span><span>Partially paid: <strong>{summary.partially_paid_invoices}</strong></span><span>Overpaid: <strong>{summary.overpaid_invoices}</strong></span><span>Received: <strong>{money(summary.total_received)}</strong></span><span>Net applied: <strong>{money(summary.total_net_applied)}</strong></span><span>Refunded: <strong>{money(summary.total_refunded)}</strong></span></div>}
    <div className="surface-card overflow-hidden">
      <div className="flex flex-col gap-3 border-b border-gray-100 bg-gray-50/60 p-4 md:flex-row md:items-center md:justify-between"><div className="flex flex-wrap gap-2"><button className={kind === 'unmatched-payments' ? 'button-primary' : 'button-secondary'} onClick={() => changeKind('unmatched-payments')}>Unmatched payments</button><button className={kind === 'unpaid-invoices' ? 'button-primary' : 'button-secondary'} onClick={() => changeKind('unpaid-invoices')}>Unpaid invoices</button></div><div className="flex gap-2"><label className="relative"><span className="sr-only">Search loaded results</span><Search className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" size={15} /><input className="w-full rounded-lg border border-gray-200 bg-white py-2 pl-9 pr-3 text-sm md:w-72" placeholder="Search this page…" value={query} onChange={(event) => setQuery(event.target.value)} /></label><button className="button-secondary" disabled={refreshing || loading} onClick={() => { setRefreshing(true); void load(false); }}><RefreshCw size={14} />Refresh</button></div></div>
      <p className="px-4 pt-3 text-xs text-gray-500">Search filters the currently loaded page. The backend unmatched and unpaid endpoints do not expose search parameters.</p>
      {error ? <div className="p-5"><ErrorState title="Could not load reconciliation data" description={error} onRetry={() => void load()} /></div> : loading ? <div className="p-8 text-center text-sm text-gray-500">Loading reconciliation records…</div> : filtered.length === 0 ? <div className="p-10 text-center"><CircleAlert className="mx-auto mb-2 text-gray-400" /><h2 className="text-sm font-semibold">No records found</h2><p className="mt-1 text-xs text-gray-500">{query ? 'No loaded records match your search.' : 'There are no records in this category on this page.'}</p></div> : <div className="table-scroll"><table className="data-table"><thead><tr><th>Payment reference</th><th>Invoice</th><th>Match / status</th><th>Amount received</th><th>Difference</th><th>Action</th></tr></thead><tbody>{filtered.map((record) => { const invoice = relatedInvoice(record); return <tr key={record.id}><td className="font-mono">{record.payment?.transaction_reference || '—'}</td><td>{invoice?.invoice_number || 'No invoice'}{invoice?.customer_name && <small className="block text-gray-500">{invoice.customer_name}</small>}</td><td><div>{String(record.match_type || '').replaceAll('_', ' ')}</div><StatusBadge status={record.status} /></td><td>{money(record.received_amount)}</td><td>{money(record.difference_amount)}</td><td><button className="button-secondary" onClick={() => setSelectedId(record.id)}>Investigate <ArrowRight size={14} /></button></td></tr>; })}</tbody></table></div>}
      <PaginationControls page={page} count={items.count} hasPrevious={Boolean(items.previous)} hasNext={Boolean(items.next)} loading={loading} onPrevious={() => setPage((value) => Math.max(1, value - 1))} onNext={() => setPage((value) => value + 1)} />
    </div>
    <div className="flex items-start gap-2 text-xs text-gray-500"><Activity size={15} className="mt-0.5" />Import job history is not exposed as a list endpoint by the inspected backend; individual import jobs can be checked only when a job id is returned by upload.</div>
    {selectedId && <ReconciliationDetailModal recordId={selectedId} onClose={() => { setSelectedId(null); if (searchParams.has('recordId')) { const next = new URLSearchParams(searchParams); next.delete('recordId'); setSearchParams(next, { replace: true }); } }} onActionSuccess={() => { setSelectedId(null); if (searchParams.has('recordId')) { const next = new URLSearchParams(searchParams); next.delete('recordId'); setSearchParams(next, { replace: true }); } setRefreshing(true); void load(false); }} />}
  </section>;
}
