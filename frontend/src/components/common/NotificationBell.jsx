import { useCallback, useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Bell, Check, LoaderCircle } from 'lucide-react';
import { notificationService } from '../../api/notifications';
import { getApiErrorMessage } from '../../api/axios';
import { normalizePageResponse } from '../../utils/apiResponse';
import { useToast } from '../../context/ToastContext';

export default function NotificationBell() {
  const [notifications, setNotifications] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [isOpen, setIsOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const dropdownRef = useRef(null);
  const navigate = useNavigate();
  const { addToast } = useToast();

  const fetchNotifications = useCallback(async () => {
    try {
      const data = await notificationService.getNotifications(false, 1);
      const page = normalizePageResponse(data);
      setNotifications(page.results.slice(0, 5)); setUnreadCount(page.count); setError('');
    } catch (err) { setError(getApiErrorMessage(err, 'Could not load notifications.')); }
  }, []);

  useEffect(() => {
    void fetchNotifications();
    const interval = window.setInterval(() => { void fetchNotifications(); }, 30000);
    return () => window.clearInterval(interval);
  }, [fetchNotifications]);
  useEffect(() => {
    const onPointerDown = (event) => { if (dropdownRef.current && !dropdownRef.current.contains(event.target)) setIsOpen(false); };
    document.addEventListener('pointerdown', onPointerDown);
    return () => document.removeEventListener('pointerdown', onPointerDown);
  }, []);
  async function openNotification(item) {
    setBusy(true);
    try {
      if (!item.is_read) await notificationService.markAsRead(item.id);
      await fetchNotifications(); setIsOpen(false);
      if (item.notification_type === 'CUSTOMER_PAYMENT_PENDING' && item.related_customer) navigate(`/dashboard/customers?customerId=${item.related_customer}`);
      else if (item.related_reconciliation) navigate(`/dashboard/reconciliation?recordId=${item.related_reconciliation}`);
      else if (item.related_invoice) navigate(`/dashboard/invoices?invoiceId=${item.related_invoice}`);
      else navigate('/notifications');
    } catch (err) { addToast(getApiErrorMessage(err, 'Could not open notification.'), 'error'); }
    finally { setBusy(false); }
  }

  async function markAllRead() {
    setBusy(true);
    try { await notificationService.markAllAsRead(); await fetchNotifications(); }
    catch (err) { addToast(getApiErrorMessage(err, 'Could not mark notifications as read.'), 'error'); }
    finally { setBusy(false); }
  }

  return <div className="relative" ref={dropdownRef}>
    <button className="icon-button notification-trigger" onClick={() => { setIsOpen((value) => !value); if (!isOpen) { setLoading(true); void fetchNotifications().finally(() => setLoading(false)); } }} aria-label={unreadCount ? `Notifications, ${unreadCount} unread` : 'Notifications'} aria-expanded={isOpen} aria-haspopup="dialog" title={unreadCount ? `${unreadCount} unread notifications` : 'Notifications'}>
      <Bell size={17} aria-hidden="true" />{unreadCount > 0 && <span className="notification-count" aria-hidden="true">{unreadCount > 99 ? '99+' : unreadCount}</span>}
    </button>
    {isOpen && <section className="notification-popover" role="dialog" aria-label="Unread notifications"><header className="notification-popover-header"><div><h2>Notifications</h2><p>{unreadCount} unread</p></div><button className="button-secondary" disabled={busy || unreadCount === 0} onClick={markAllRead}><Check size={13} />Mark all read</button></header>
      <div className="notification-popover-content">{loading ? <div className="notification-popover-state" role="status"><LoaderCircle className="async-spinner" size={17} />Loading…</div> : error ? <div className="notification-popover-state" role="alert">{error}<button className="button-secondary" onClick={() => { setLoading(true); void fetchNotifications().finally(() => setLoading(false)); }}>Retry</button></div> : notifications.length === 0 ? <div className="notification-popover-state">No new notifications</div> : <ul className="notification-popover-list">{notifications.map((item) => <li key={item.id}><button disabled={busy} className="notification-popover-item" onClick={() => openNotification(item)}><strong>{item.title}</strong><span>{item.message}</span><time>{new Date(item.created_at).toLocaleString()}</time></button></li>)}</ul>}</div>
      <footer className="notification-popover-footer"><button onClick={() => { setIsOpen(false); navigate('/notifications'); }}>View all notifications</button></footer>
    </section>}
  </div>;
}
