import { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { AlertTriangle, CheckCircle2, Info, X } from 'lucide-react';
import { notificationService } from '../api/notifications';
import { getApiErrorMessage } from '../api/axios';
import PageHeader from '../components/ui/PageHeader';
import PaginationControls from '../components/ui/PaginationControls';
import { canMarkNotificationRead, normalizePageResponse } from '../utils/apiResponse';
import { useToast } from '../context/ToastContext';

const iconFor = (type) => {
  if (['PAYMENT_RECEIVED', 'INVOICE_PAID', 'REFUND_PROCESSED'].includes(type)) return <CheckCircle2 className="text-emerald-600" size={19} />;
  if (['RECONCILIATION_REVIEW', 'RECONCILIATION_REJECTED', 'CUSTOMER_PAYMENT_PENDING', 'INVOICE_OVERDUE'].includes(type)) return <AlertTriangle className="text-amber-600" size={19} />;
  return <Info className="text-blue-600" size={19} />;
};

export default function Notifications() {
  const navigate = useNavigate();
  const { addToast } = useToast();
  const [items, setItems] = useState([]);
  const [pageInfo, setPageInfo] = useState({ count: 0, next: null, previous: null });
  const [filter, setFilter] = useState('all');
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [busyId, setBusyId] = useState('');
  const [markingAll, setMarkingAll] = useState(false);
  const [selected, setSelected] = useState(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await notificationService.getNotifications(filter === 'unread' ? false : null, page);
      const normalized = normalizePageResponse(data);
      setItems(normalized.results); setPageInfo(normalized); setError('');
    } catch (err) { setItems([]); setPageInfo({ count: 0, next: null, previous: null }); setError(getApiErrorMessage(err, 'Unable to load notifications.')); }
    finally { setLoading(false); }
  }, [filter, page]);
  useEffect(() => { void load(); }, [load]);

  async function markRead(item) {
    if (!canMarkNotificationRead(item, Boolean(busyId))) return;
    setBusyId(item.id);
    try {
      const updated = await notificationService.markAsRead(item.id);
      if (filter === 'unread') await load();
      else setItems((current) => current.map((entry) => entry.id === item.id ? updated : entry));
      setSelected((current) => current?.id === item.id ? updated : current);
      addToast('Notification marked as read.', 'success');
    } catch (err) { addToast(getApiErrorMessage(err, 'Could not update notification.'), 'error'); }
    finally { setBusyId(''); }
  }

  async function markAllRead() {
    if (markingAll || (filter === 'unread' && items.length === 0)) return;
    setMarkingAll(true);
    try { await notificationService.markAllAsRead(); addToast('Notifications marked as read.', 'success'); await load(); }
    catch (err) { addToast(getApiErrorMessage(err, 'Could not mark notifications as read.'), 'error'); }
    finally { setMarkingAll(false); }
  }

  function openRelated(item) {
    setSelected(null);
    if (item.notification_type === 'CUSTOMER_PAYMENT_PENDING' && item.related_customer) navigate(`/dashboard/customers?customerId=${item.related_customer}`);
    else if (item.related_reconciliation) navigate(`/dashboard/reconciliation?recordId=${item.related_reconciliation}`);
    else if (item.related_invoice) navigate(`/dashboard/invoices?invoiceId=${item.related_invoice}`);
  }

  return <section className="space-y-5">
    <PageHeader eyebrow="Activity & alerts" title="Notifications" description="Review payment, invoice, refund, and reconciliation updates." action={<button className="button-secondary" disabled={markingAll || (filter === 'unread' && items.length === 0)} onClick={markAllRead}>{markingAll ? 'Marking…' : 'Mark all read'}</button>} />
    <div className="surface-card overflow-hidden">
      <div className="card-header">
        <div className="inline-flex rounded-lg border border-slate-200 bg-white p-0.5">
          <button type="button" onClick={() => { setFilter('all'); setPage(1); }} className={`rounded-md px-3 py-1.5 text-xs font-semibold transition-colors ${filter === 'all' ? 'bg-blue-500/25 text-white border border-blue-400/35' : 'text-[#8e9ec0] hover:text-white border border-transparent'}`}>All</button>
          <button type="button" onClick={() => { setFilter('unread'); setPage(1); }} className={`rounded-md px-3 py-1.5 text-xs font-semibold transition-colors ${filter === 'unread' ? 'bg-blue-500/25 text-white border border-blue-400/35' : 'text-[#8e9ec0] hover:text-white border border-transparent'}`}>Unread only</button>
        </div>
        <span className="text-xs text-slate-500 tabular-nums">{pageInfo.count} notifications</span>
      </div>
      {error && <div className="state-error m-4" role="alert">{error}<button className="button-secondary" onClick={() => void load()}>Retry</button></div>}
      {loading ? <div className="p-10 text-center text-xs text-slate-500" role="status">Loading notifications…</div> : items.length === 0 ? <div className="p-14 text-center"><Info size={22} className="mx-auto mb-2 text-slate-400" /><h2 className="text-sm font-bold text-slate-900">No notifications</h2><p className="mt-1 text-xs text-slate-500">{filter === 'unread' ? 'You are all caught up — no unread alerts.' : 'No notifications are available.'}</p></div> : <ul className="divide-y divide-slate-100">{items.map((item) => <li key={item.id} className={`p-4 sm:p-5 transition-colors hover:bg-slate-50/70 ${item.is_read ? 'bg-white' : 'bg-blue-50/45'}`}><div className="flex items-start gap-3"><span className="mt-0.5">{iconFor(item.notification_type)}</span><div className="min-w-0 flex-1"><div className="flex flex-wrap items-start justify-between gap-2"><h2 className={`text-xs ${item.is_read ? 'font-semibold text-slate-800' : 'font-bold text-slate-950'}`}>{item.title}</h2><time className="text-[11px] text-slate-400 tabular-nums">{new Date(item.created_at).toLocaleString()}</time></div><p className="mt-1 whitespace-pre-wrap text-xs leading-relaxed text-slate-600">{item.message}</p><div className="mt-3 flex flex-wrap gap-3"><button className="text-xs font-semibold text-blue-700 hover:underline" onClick={() => setSelected(item)}>Details</button>{!item.is_read && <button className="text-xs font-medium text-slate-600 hover:text-slate-900" disabled={Boolean(busyId)} onClick={() => markRead(item)}>{busyId === item.id ? 'Updating…' : 'Mark as read'}</button>}</div></div>{!item.is_read && <span className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-blue-600" aria-label="Unread" />}</div></li>)}</ul>}<PaginationControls page={page} count={pageInfo.count} hasPrevious={Boolean(pageInfo.previous)} hasNext={Boolean(pageInfo.next)} loading={loading} onPrevious={() => setPage((value) => Math.max(1, value - 1))} onNext={() => setPage((value) => value + 1)} /></div>
    {selected && <div className="dialog-backdrop" role="presentation" onMouseDown={(event) => event.target === event.currentTarget && setSelected(null)}><section className="dialog-card max-w-lg" role="dialog" aria-modal="true" aria-labelledby="notification-detail-title"><div className="flex items-start justify-between gap-3"><div className="flex items-center gap-2">{iconFor(selected.notification_type)}<h2 id="notification-detail-title" className="font-semibold">{selected.title}</h2></div><button className="icon-button" aria-label="Close notification details" onClick={() => setSelected(null)}><X size={17} /></button></div><p className="mt-3 whitespace-pre-wrap text-sm text-gray-700">{selected.message}</p><p className="mt-2 text-xs text-gray-500">{selected.notification_type} · {new Date(selected.created_at).toLocaleString()}</p><div className="mt-4 flex flex-wrap gap-2">{(selected.related_customer || selected.related_invoice || selected.related_reconciliation) && <button className="button-primary" onClick={() => openRelated(selected)}>Open related record</button>}{!selected.is_read && <button className="button-secondary" disabled={Boolean(busyId)} onClick={() => markRead(selected)}>{busyId === selected.id ? 'Updating…' : 'Mark as read'}</button>}</div></section></div>}
  </section>;
}
