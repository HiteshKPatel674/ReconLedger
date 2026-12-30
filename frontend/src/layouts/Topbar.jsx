import { useEffect, useMemo, useRef, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { ChevronRight, Command, LogOut, Menu, Search, Sparkles, UserRound, X } from 'lucide-react';
import NotificationBell from '../components/common/NotificationBell';

const destinations = [
  { label: 'Dashboard', section: 'Overview', path: '/dashboard', keywords: 'dashboard home overview summary' },
  { label: 'Customers', section: 'Operations', path: '/dashboard/customers', keywords: 'clients directory' },
  { label: 'Customer Financials', section: 'Operations', path: '/dashboard/customer-financials', keywords: 'balances outstanding receivables portfolio' },
  { label: 'Invoices', section: 'Operations', path: '/dashboard/invoices', keywords: 'billing invoices' },
  { label: 'Payments', section: 'Operations', path: '/dashboard/payments', keywords: 'transactions collection ledger customer filter' },
  { label: 'Payment Requests', section: 'Operations', path: '/dashboard/payment-requests', keywords: 'qr cash link collect' },
  { label: 'Reconciliation', section: 'Operations', path: '/dashboard/reconciliation', keywords: 'review matching queue' },
  { label: 'Review Queue', section: 'Operations', path: '/dashboard/reconciliation/review', keywords: 'manual review exceptions' },
  { label: 'Match History', section: 'Operations', path: '/dashboard/history', keywords: 'reconciliation archive audit' },
  { label: 'Refunds', section: 'Operations', path: '/dashboard/refunds', keywords: 'returns overpayment reversal' },
  { label: 'Reports', section: 'Intelligence', path: '/reports', keywords: 'analytics export csv' },
  { label: 'Bills & OCR', section: 'Intelligence', path: '/dashboard/bills', keywords: 'handwritten scan extract ocr' },
  { label: 'Notifications', section: 'Admin', path: '/notifications', keywords: 'alerts updates' },
  { label: 'Merchant Settings', section: 'Admin', path: '/dashboard/merchant', keywords: 'account business profile settings' },
];

export default function Topbar({ user, onOpenMobileNav, onOpenVoice, onLogout }) {
  const [searchOpen, setSearchOpen] = useState(false);
  const [query, setQuery] = useState('');
  const [profileOpen, setProfileOpen] = useState(false);
  const inputRef = useRef(null);
  const profileRef = useRef(null);
  const navigate = useNavigate();
  const location = useLocation();
  const activeRoute = destinations.find(({ path }) => path === location.pathname);
  const routeTitle = activeRoute?.label || 'Workspace';
  const routeSection = activeRoute?.section || 'Financial OS';
  const results = useMemo(
    () => destinations.filter((item) => `${item.label} ${item.section} ${item.keywords}`.toLowerCase().includes(query.toLowerCase())),
    [query],
  );
  const displayName = user?.first_name ? `${user.first_name} ${user.last_name || ''}`.trim() : user?.email || 'Merchant account';
  const initial = displayName.charAt(0).toUpperCase() || 'M';

  useEffect(() => {
    if (searchOpen) inputRef.current?.focus();
  }, [searchOpen]);

  useEffect(() => {
    const onKeyDown = (event) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault();
        setSearchOpen(true);
      }
      if (event.key === 'Escape') setSearchOpen(false);
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

  useEffect(() => {
    const onPointerDown = (event) => {
      if (profileRef.current && !profileRef.current.contains(event.target)) setProfileOpen(false);
    };
    window.addEventListener('pointerdown', onPointerDown);
    return () => window.removeEventListener('pointerdown', onPointerDown);
  }, []);

  const selectDestination = (path) => {
    navigate(path);
    setSearchOpen(false);
    setQuery('');
  };

  return (
    <>
      <header className="topbar">
        <div className="topbar-leading">
          <button className="icon-button mobile-menu-button" onClick={onOpenMobileNav} aria-label="Open navigation"><Menu size={20} /></button>
          <div className="topbar-heading">
            <span className="topbar-breadcrumb">
              <span>PaytmReconcile</span>
              <ChevronRight size={11} aria-hidden="true" />
              <strong>{routeSection}</strong>
            </span>
            <span className="topbar-title">{routeTitle}</span>
          </div>
        </div>
        <div className="topbar-actions">
          <button className="jump-button" onClick={() => setSearchOpen(true)} aria-label="Jump to a page">
            <Search size={15} /><span>Jump to…</span><kbd><Command size={10} /> K</kbd>
          </button>
          <button className="topbar-ai-button" onClick={onOpenVoice}><Sparkles size={15} /><span>Ask AI</span></button>
          <NotificationBell />
          <span className="topbar-divider" />
          <div className="profile-anchor" ref={profileRef}>
            <button className={`profile-trigger ${profileOpen ? 'profile-trigger-open' : ''}`} onClick={() => setProfileOpen((value) => !value)} aria-expanded={profileOpen} aria-label="Open user menu">
              <span className="profile-avatar">{initial}</span>
              <span className="profile-name">{displayName}</span>
            </button>
            {profileOpen && (
              <div className="profile-menu">
                <div className="profile-menu-identity"><span className="profile-avatar">{initial}</span><span><strong>{displayName}</strong><small>{user?.email}</small></span></div>
                <div className="profile-account-note"><UserRound size={14} /> Merchant account</div>
                <button className="profile-menu-action" onClick={() => { setProfileOpen(false); onLogout(); }}><LogOut size={15} /> Sign out</button>
              </div>
            )}
          </div>
        </div>
      </header>

      {searchOpen && (
        <div className="command-overlay" onMouseDown={(event) => { if (event.target === event.currentTarget) setSearchOpen(false); }}>
          <section className="command-dialog" role="dialog" aria-modal="true" aria-label="Jump to a page">
            <div className="command-input-row"><Search size={18} /><input ref={inputRef} value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Jump to any workspace screen…" aria-label="Find a workspace page" /><button className="icon-button" onClick={() => setSearchOpen(false)} aria-label="Close search"><X size={17} /></button></div>
            <div className="command-section-label">Navigation</div>
            <div className="command-results">
              {results.length ? results.map((item) => <button key={item.path} className="command-result" onClick={() => selectDestination(item.path)}><span>{item.label}</span><span>{item.section} ↵</span></button>) : <p className="command-empty">No matching workspace pages</p>}
            </div>
            <div className="command-footnote">Quick navigation across PaytmReconcile modules · Press Esc to close.</div>
          </section>
        </div>
      )}
    </>
  );
}
