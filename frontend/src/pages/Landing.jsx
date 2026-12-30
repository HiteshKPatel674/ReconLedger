import { useState } from 'react';
import { Link } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  ArrowRight,
  BarChart3,
  CheckCircle2,
  ChevronRight,
  FileText,
  GitCompareArrows,
  Layers,
  Lock,
  Menu,
  ReceiptText,
  Shield,
  Sparkles,
  TrendingUp,
  Users,
  X,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
} from 'recharts';
import { useAuth } from '../context/AuthContext';
import { EASE_PREMIUM } from '../styles/animations';

// Strictly illustrative decorative data for the landing hero showcase only.
// Explicitly badged in the UI as sample preview content — never used in app views.
const PREVIEW_TREND = [
  { day: 'Mon', val: 38200 },
  { day: 'Tue', val: 52400 },
  { day: 'Wed', val: 46800 },
  { day: 'Thu', val: 68900 },
  { day: 'Fri', val: 62100 },
  { day: 'Sat', val: 84600 },
  { day: 'Sun', val: 94200 },
];

const PREVIEW_ACTIVITY = [
  { ref: 'INV-2041 · Northwind Retail', amount: '₹42,500.00', status: 'Auto matched', tone: 'positive' },
  { ref: 'TXN-8812 · Apex Logistics', amount: '₹18,200.00', status: 'Partial', tone: 'warning' },
  { ref: 'REF-0109 · Meridian Supply', amount: '₹3,400.00', status: 'Refund pending', tone: 'info' },
];

const FEATURES = [
  {
    icon: GitCompareArrows,
    accent: 'from-blue-500/20 to-cyan-400/10 border-blue-400/30 text-cyan-300',
    title: 'Payment Reconciliation',
    description: 'Match incoming payments with invoices and identify unmatched transactions.',
  },
  {
    icon: Users,
    accent: 'from-violet-500/20 to-blue-500/10 border-violet-400/30 text-violet-300',
    title: 'Customer Financial Tracking',
    description: 'Understand customer-wise payments, outstanding balances and payment history.',
  },
  {
    icon: FileText,
    accent: 'from-emerald-500/20 to-cyan-400/10 border-emerald-400/30 text-emerald-300',
    title: 'Invoice and Refund Management',
    description: 'Track invoice settlements, payment allocations and refund activity.',
  },
  {
    icon: BarChart3,
    accent: 'from-cyan-500/20 to-indigo-500/10 border-cyan-400/30 text-sky-300',
    title: 'Financial Reporting',
    description: 'Access meaningful summaries and transaction-level financial visibility.',
  },
];

const CAPABILITIES = [
  {
    icon: Lock,
    title: 'Merchant-scoped access',
    detail: 'All queries and mutations are isolated to the authenticated merchant profile server-side.',
  },
  {
    icon: Layers,
    title: 'Decimal-precise financial calculations',
    detail: 'Canonical Python Decimal arithmetic across invoice totals, allocations, refunds, and balances.',
  },
  {
    icon: CheckCircle2,
    title: 'Traceable transaction activity',
    detail: 'Audit timelines link payment recording, reconciliation decisions, and refund obligations.',
  },
  {
    icon: Shield,
    title: 'Centralized financial operations',
    detail: 'Invoices, collections, bills OCR, reconciliation, and reports unified in one workspace.',
  },
];

export default function Landing() {
  const { isAuthenticated } = useAuth();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const primaryHref = isAuthenticated ? '/dashboard' : '/login';
  const startHref = isAuthenticated ? '/dashboard' : '/login?mode=register';

  return (
    <div className="landing-page">
      {/* Ambient lighting layers */}
      <div className="landing-orb landing-orb-blue" aria-hidden="true" />
      <div className="landing-orb landing-orb-violet" aria-hidden="true" />
      <div className="landing-grid-overlay" aria-hidden="true" />

      {/* Glassmorphic Navigation */}
      <header className="landing-nav">
        <div className="landing-nav-inner">
          <Link to="/" className="brand-lockup" aria-label="PaytmReconcile home">
            <span className="brand-mark" aria-hidden="true"><ReceiptText size={18} /></span>
            <span className="brand-name">PaytmReconcile<span>Financial OS</span></span>
          </Link>

          <nav className="landing-nav-links" aria-label="Primary navigation">
            <a href="#product">Product</a>
            <a href="#features">Features</a>
            <a href="#capabilities">Capabilities</a>
            <a href="#docs">Documentation</a>
          </nav>

          <div className="landing-nav-actions">
            <Link to={primaryHref} className="landing-link-btn">
              {isAuthenticated ? 'Dashboard' : 'Sign In'}
            </Link>
            <Link to={startHref} className="button-primary landing-cta-sm">
              <span>{isAuthenticated ? 'Open Workspace' : 'Get Started'}</span>
              <ArrowRight size={14} />
            </Link>
          </div>

          <button
            type="button"
            className="icon-button landing-mobile-toggle"
            aria-label={mobileMenuOpen ? 'Close menu' : 'Open menu'}
            aria-expanded={mobileMenuOpen}
            onClick={() => setMobileMenuOpen((v) => !v)}
          >
            {mobileMenuOpen ? <X size={20} /> : <Menu size={20} />}
          </button>
        </div>

        {mobileMenuOpen && (
          <div className="landing-mobile-menu">
            <a href="#product" onClick={() => setMobileMenuOpen(false)}>Product</a>
            <a href="#features" onClick={() => setMobileMenuOpen(false)}>Features</a>
            <a href="#capabilities" onClick={() => setMobileMenuOpen(false)}>Capabilities</a>
            <a href="#docs" onClick={() => setMobileMenuOpen(false)}>Documentation</a>
            <div className="flex flex-col gap-2 pt-2 border-t border-white/10">
              <Link to={primaryHref} className="button-secondary w-full" onClick={() => setMobileMenuOpen(false)}>
                {isAuthenticated ? 'Dashboard' : 'Sign In'}
              </Link>
              <Link to={startHref} className="button-primary w-full" onClick={() => setMobileMenuOpen(false)}>
                {isAuthenticated ? 'Open Workspace' : 'Get Started'}
              </Link>
            </div>
          </div>
        )}
      </header>

      <main className="relative z-10">
        {/* Hero Section */}
        <section id="product" className="landing-section landing-hero">
          <motion.div
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.45, ease: EASE_PREMIUM }}
            className="landing-hero-copy"
          >
            <span className="landing-eyebrow">
              <Sparkles size={12} aria-hidden="true" />
              Financial operations platform
            </span>
            <h1 className="landing-headline">
              Every payment accounted for.{' '}
              <span className="landing-headline-gradient">Every detail in control.</span>
            </h1>
            <p className="landing-subcopy">
              Bring invoices, payments and bank statements together. Reconcile transactions, track outstanding balances and understand your financial position from one workspace.
            </p>
            <div className="landing-hero-ctas">
              <Link to={primaryHref} className="button-primary landing-cta-lg">
                <span>Explore Workspace</span>
                <ArrowRight size={16} />
              </Link>
              <a href="#features" className="button-secondary landing-cta-lg">
                <span>Explore Features</span>
                <ChevronRight size={16} />
              </a>
            </div>
          </motion.div>

          {/* Floating Product Preview Showcase (Illustrative Sample Data Only) */}
          <motion.div
            initial={{ opacity: 0, y: 24, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            transition={{ duration: 0.55, delay: 0.12, ease: EASE_PREMIUM }}
            className="landing-preview-wrap"
            aria-label="Illustrative product preview"
          >
            <div className="landing-preview-ring" aria-hidden="true" />
            <div className="landing-preview-shell">
              <div className="landing-preview-bar">
                <div className="flex items-center gap-2">
                  <span className="h-2.5 w-2.5 rounded-full bg-rose-400/70" />
                  <span className="h-2.5 w-2.5 rounded-full bg-amber-300/70" />
                  <span className="h-2.5 w-2.5 rounded-full bg-emerald-400/70" />
                  <span className="ml-3 text-[11px] font-medium text-[#8fa1c4]">PaytmReconcile · Workspace Preview</span>
                </div>
                <span className="rounded-full border border-amber-300/30 bg-amber-400/10 px-2.5 py-0.5 text-[10px] font-semibold text-amber-200">
                  Illustrative preview · Sample figures
                </span>
              </div>

              <div className="landing-preview-grid">
                {/* Main balance & mini chart */}
                <div className="landing-preview-hero-card">
                  <div className="flex flex-wrap items-start justify-between gap-4">
                    <div>
                      <div className="text-[10px] font-bold uppercase tracking-[0.14em] text-cyan-200/80">
                        Total reconciled balance
                      </div>
                      <div className="mt-2 text-3xl sm:text-4xl font-bold tracking-tight text-white tabular-nums">
                        ₹3,75,928<span className="hero-fraction text-2xl sm:text-3xl">.00</span>
                      </div>
                      <p className="mt-1 text-[11px] text-blue-100/70">Illustrative merchant snapshot</p>
                    </div>
                    <div className="grid grid-cols-2 gap-2.5 w-full sm:w-auto">
                      <div className="hero-glass-tile !p-3">
                        <div className="text-[10px] text-blue-100/70">Outstanding</div>
                        <div className="mt-1 text-sm font-bold text-white tabular-nums">₹48,500.00</div>
                      </div>
                      <div className="hero-glass-tile !p-3">
                        <div className="text-[10px] text-blue-100/70">Reconciliation</div>
                        <div className="mt-1 text-sm font-bold text-emerald-300 tabular-nums">92.8% matched</div>
                      </div>
                    </div>
                  </div>

                  <div className="mt-5 h-32 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <AreaChart data={PREVIEW_TREND} margin={{ top: 6, right: 6, left: 6, bottom: 0 }}>
                        <defs>
                          <linearGradient id="landingPreviewStroke" x1="0" y1="0" x2="1" y2="0">
                            <stop offset="0%" stopColor="#426bff" />
                            <stop offset="55%" stopColor="#7465f5" />
                            <stop offset="100%" stopColor="#43d5f5" />
                          </linearGradient>
                          <linearGradient id="landingPreviewFill" x1="0" y1="0" x2="0" y2="1">
                            <stop offset="5%" stopColor="#426bff" stopOpacity={0.40} />
                            <stop offset="95%" stopColor="#070b18" stopOpacity={0} />
                          </linearGradient>
                        </defs>
                        <XAxis dataKey="day" axisLine={false} tickLine={false} tick={{ fontSize: 10, fill: '#92a5c8' }} />
                        <Tooltip
                          contentStyle={{
                            backgroundColor: '#0b132b',
                            border: '1px solid rgba(94,132,255,0.32)',
                            borderRadius: '10px',
                            fontSize: '11px',
                            color: '#f5f7ff',
                          }}
                          formatter={(val) => [`₹${Number(val).toLocaleString('en-IN')}`, 'Sample inflows']}
                        />
                        <Area
                          type="monotone"
                          dataKey="val"
                          stroke="url(#landingPreviewStroke)"
                          strokeWidth={2.4}
                          fill="url(#landingPreviewFill)"
                        />
                      </AreaChart>
                    </ResponsiveContainer>
                  </div>
                </div>

                {/* Activity card */}
                <div className="landing-preview-side-card">
                  <div className="flex items-center justify-between mb-3">
                    <span className="text-xs font-semibold text-white flex items-center gap-1.5">
                      <TrendingUp size={14} className="text-cyan-300" />
                      Recent Activity
                    </span>
                    <span className="text-[10px] text-[#7f91b3]">Sample</span>
                  </div>
                  <ul className="space-y-2.5">
                    {PREVIEW_ACTIVITY.map((row) => (
                      <li key={row.ref} className="rounded-xl border border-white/[0.08] bg-white/[0.03] px-3 py-2.5">
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-[11px] font-medium text-[#e6eeff] truncate">{row.ref}</span>
                          <span className="text-[11px] font-bold text-white tabular-nums whitespace-nowrap">{row.amount}</span>
                        </div>
                        <div className="mt-1.5">
                          <span className={`status-badge status-badge-${row.tone} !py-0.5 !px-2 !text-[9.5px]`}>
                            <span aria-hidden="true" />
                            {row.status}
                          </span>
                        </div>
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            </div>
          </motion.div>
        </section>

        {/* Features Section */}
        <section id="features" className="landing-section">
          <div className="landing-section-head">
            <span className="page-eyebrow">Core capabilities</span>
            <h2>Designed for clarity across every transaction</h2>
            <p>Purpose-built modules for tracking customer receivables, allocating receipts, and resolving reconciliation exceptions.</p>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
            {FEATURES.map(({ icon: Icon, accent, title, description }, index) => (
              <motion.article
                key={title}
                initial={{ opacity: 0, y: 14 }}
                whileInView={{ opacity: 1, y: 0 }}
                viewport={{ once: true, amount: 0.25 }}
                transition={{ duration: 0.35, delay: index * 0.06, ease: EASE_PREMIUM }}
                className="landing-feature-card"
              >
                <span className={`inline-flex h-11 w-11 items-center justify-center rounded-xl border bg-gradient-to-br ${accent}`}>
                  <Icon size={20} />
                </span>
                <h3 className="mt-4 text-lg font-bold tracking-tight text-white">{title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-[#9aa8c2]">{description}</p>
              </motion.article>
            ))}
          </div>
        </section>

        {/* Trust & Capabilities Section */}
        <section id="capabilities" className="landing-section">
          <div className="landing-trust-panel">
            <div className="landing-section-head !text-left !mx-0">
              <span className="page-eyebrow">Engineering foundations</span>
              <h2>Built around financial integrity</h2>
              <p>PaytmReconcile is a local portfolio financial operations platform focused on traceable ledger rules and clean architecture — not a certified bank or PCI-accredited processor.</p>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 mt-8">
              {CAPABILITIES.map(({ icon: Icon, title, detail }) => (
                <div key={title} className="rounded-2xl border border-white/[0.09] bg-[#070d1e]/65 p-5">
                  <div className="flex items-center gap-3">
                    <span className="grid h-9 w-9 place-items-center rounded-lg border border-blue-400/25 bg-blue-500/12 text-blue-300">
                      <Icon size={17} />
                    </span>
                    <h3 className="text-sm font-bold text-white">{title}</h3>
                  </div>
                  <p className="mt-2.5 text-xs leading-relaxed text-[#9aa8c2]">{detail}</p>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* Documentation / Stack Strip */}
        <section id="docs" className="landing-section">
          <div className="surface-card p-7 sm:p-9 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-6">
            <div className="max-w-2xl">
              <span className="page-eyebrow">Documentation &amp; demo scope</span>
              <h2 className="text-xl sm:text-2xl font-bold text-white tracking-tight">
                Transparent local architecture
              </h2>
              <p className="mt-2 text-xs sm:text-sm text-[#9aa8c2] leading-relaxed">
                Powered by Django 5, Django REST Framework, PostgreSQL, and React 19. Simulated payments and refunds update the internal ledger only for development demonstrations; external bank settlement webhooks are not integrated. Handwritten bill OCR uses local EasyOCR with manual review for low-confidence results.
              </p>
            </div>
            <div className="flex flex-wrap gap-3 shrink-0">
              <Link to={primaryHref} className="button-primary landing-cta-lg">
                <span>{isAuthenticated ? 'Go to Dashboard' : 'Sign In to Workspace'}</span>
                <ArrowRight size={15} />
              </Link>
            </div>
          </div>
        </section>
      </main>

      {/* Footer */}
      <footer className="landing-footer">
        <div className="landing-footer-inner">
          <div>
            <Link to="/" className="brand-lockup">
              <span className="brand-mark" aria-hidden="true"><ReceiptText size={17} /></span>
              <span className="brand-name">PaytmReconcile<span>Financial OS</span></span>
            </Link>
            <p className="mt-3 max-w-sm text-xs leading-relaxed text-[#7f91b3]">
              Local portfolio demonstration for merchant invoicing, customer financial tracking, payment allocation, and reconciliation workflows.
            </p>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-8 text-xs">
            <div>
              <h3 className="font-semibold text-white mb-2.5">Product</h3>
              <ul className="space-y-2 text-[#8c9ec0]">
                <li><a href="#features" className="hover:text-white transition-colors">Features</a></li>
                <li><a href="#capabilities" className="hover:text-white transition-colors">Capabilities</a></li>
                <li><Link to={primaryHref} className="hover:text-white transition-colors">Workspace</Link></li>
              </ul>
            </div>
            <div>
              <h3 className="font-semibold text-white mb-2.5">Documentation</h3>
              <ul className="space-y-2 text-[#8c9ec0]">
                <li><a href="#docs" className="hover:text-white transition-colors">Architecture overview</a></li>
                <li><Link to={startHref} className="hover:text-white transition-colors">Create account</Link></li>
              </ul>
            </div>
            <div>
              <h3 className="font-semibold text-white mb-2.5">Support</h3>
              <ul className="space-y-2 text-[#8c9ec0]">
                <li><span>support@example.local</span></li>
                <li><span className="text-[#697b9e]">Demo / dev environment</span></li>
              </ul>
            </div>
          </div>
        </div>
        <div className="landing-footer-bottom">
          <span>© 2026 PaytmReconcile · Portfolio Demonstration Project</span>
          <span>Simulated payments &amp; refunds do not represent verified bank or provider settlement.</span>
        </div>
      </footer>
    </div>
  );
}
