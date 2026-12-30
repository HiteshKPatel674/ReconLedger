import { NavLink, useLocation } from 'react-router-dom';
import {
  ArrowRightLeft, BarChart3, Bell, Bot, Building2, ChevronRight,
  CreditCard, FileText, GitCompareArrows, History, LayoutDashboard, LogOut,
  PanelLeftClose, PanelLeftOpen, QrCode, ReceiptText, ScanLine, Settings2, Users, Wallet, X,
} from 'lucide-react';

const groups = [
  {
    label: 'Overview',
    items: [{ path: '/dashboard', label: 'Dashboard', icon: LayoutDashboard, exact: true }],
  },
  {
    label: 'Financial Operations',
    items: [
      { path: '/dashboard/customers', label: 'Customers', icon: Users },
      { path: '/dashboard/customer-financials', label: 'Customer Financials', icon: Wallet },
      { path: '/dashboard/invoices', label: 'Invoices', icon: FileText },
      { path: '/dashboard/payments', label: 'Payments', icon: CreditCard },
      { path: '/dashboard/payment-requests', label: 'Payment Requests', icon: QrCode },
      { path: '/dashboard/reconciliation', label: 'Reconciliation', icon: GitCompareArrows },
      { path: '/dashboard/history', label: 'Match History', icon: History },
      { path: '/dashboard/refunds', label: 'Refunds', icon: ArrowRightLeft },
    ],
  },
  {
    label: 'Intelligence',
    items: [
      { path: '/reports', label: 'Reports', icon: BarChart3 },
      { path: '/dashboard/bills', label: 'Bills & OCR', icon: ScanLine },
    ],
  },
  {
    label: 'Administration',
    items: [
      { path: '/notifications', label: 'Notifications', icon: Bell },
      { path: '/dashboard/merchant', label: 'Merchant Settings', icon: Settings2 },
    ],
  },
];

function navClass(active) {
  return `sidebar-link ${active ? 'sidebar-link-active' : ''}`;
}

export default function Sidebar({ collapsed, onToggle, mobileOpen, onCloseMobile, onOpenVoice, onRegister, onLogout }) {
  const location = useLocation();
  return (
    <>
      {mobileOpen && <button className="nav-scrim" aria-label="Close navigation" onClick={onCloseMobile} />}
      <aside className={`sidebar ${collapsed ? 'sidebar-collapsed' : ''} ${mobileOpen ? 'sidebar-mobile-open' : ''}`} aria-label="Main navigation">
        <div className="sidebar-brand-row">
          <NavLink to="/dashboard" className="brand-lockup" onClick={onCloseMobile} aria-label="PaytmReconcile overview">
            <span className="brand-mark" aria-hidden="true"><ReceiptText size={18} /></span>
            <span className="brand-name">PaytmReconcile<span>Financial OS</span></span>
          </NavLink>
          <button className="icon-button sidebar-mobile-close" onClick={onCloseMobile} aria-label="Close navigation"><X size={18} /></button>
          <button className="icon-button sidebar-toggle" onClick={onToggle} aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'} title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}>
            {collapsed ? <PanelLeftOpen size={17} /> : <PanelLeftClose size={17} />}
          </button>
        </div>

        <nav className="sidebar-nav">
          {groups.map((group) => (
            <div className="nav-group" key={group.label}>
              <div className="nav-group-label">{group.label}</div>
              {group.items.map(({ path, label, icon: Icon, exact }) => {
                const active = exact ? location.pathname === path : location.pathname.startsWith(path);
                return (
                  <NavLink key={path} to={path} onClick={onCloseMobile} className={navClass(active)} title={collapsed ? label : undefined} aria-current={active ? 'page' : undefined}>
                    <Icon size={17} strokeWidth={active ? 2.2 : 1.8} aria-hidden="true" />
                    <span>{label}</span>
                    {active && <span className="nav-active-indicator" aria-hidden="true" />}
                  </NavLink>
                );
              })}
              {group.label === 'Intelligence' && (
                <button type="button" className="sidebar-link" onClick={() => { onOpenVoice(); onCloseMobile(); }} title={collapsed ? 'AI Assistant' : undefined}>
                  <Bot size={17} strokeWidth={1.8} aria-hidden="true" />
                  <span>AI Assistant</span>
                  <span className="ai-live-dot" aria-label="Voice assistant available" />
                </button>
              )}
            </div>
          ))}
        </nav>

        <div className="sidebar-footer">
          <button type="button" className="sidebar-link sidebar-create-link" onClick={() => { onRegister(); onCloseMobile(); }} title={collapsed ? 'Register merchant' : undefined}>
            <Building2 size={17} aria-hidden="true" />
            <span>Register merchant</span>
            {!collapsed && <ChevronRight size={14} className="ml-auto opacity-50" />}
          </button>
          <button type="button" className="sidebar-link sidebar-logout-link" onClick={onLogout} title={collapsed ? 'Sign out' : undefined}>
            <LogOut size={17} aria-hidden="true" /><span>Sign out</span>
          </button>
          {!collapsed && <div className="sidebar-footer-note">Merchant-scoped · Decimal exact</div>}
        </div>
      </aside>
    </>
  );
}
