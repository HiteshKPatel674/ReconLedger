import React, { useState, useEffect } from 'react';
import { motion } from 'framer-motion';
import {
  FileText,
  CheckCircle2,
  IndianRupee,
  AlertTriangle,
  GitCompareArrows,
  RefreshCcw,
  ArrowRight,
  FileBox,
  Ban,
  UserPlus,
  FilePlus,
  CreditCard,
  Sparkles,
  Inbox,
  TrendingUp,
  Users,
  Wallet,
  ArrowUpRight,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import axiosInstance from '../api/axios';
import { useAuth } from '../context/AuthContext';
import CustomerDetailModal from '../components/CustomerDetailModal';
import InvoiceDetailModal from '../components/InvoiceDetailModal';
import CreateCustomerModal from '../components/CreateCustomerModal';
import CreateInvoiceModal from '../components/CreateInvoiceModal';
import SimulatePaymentModal from '../components/payments/SimulatePaymentModal';
import StatusBadge from '../components/ui/StatusBadge';
import { formatINR, parseMoney, splitINR } from '../utils/payments';

const CustomChartTooltip = ({ active, payload, label }) => {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-xl border border-blue-400/30 bg-[#0b132b]/95 px-4 py-3 text-white shadow-2xl backdrop-blur-xl">
      <div className="text-[10px] font-bold uppercase tracking-widest text-blue-300/80">{label}</div>
      <div className="mt-1 text-base font-bold tabular-nums">{formatINR(payload[0].value)}</div>
      <div className="text-[10px] text-emerald-300 mt-0.5">Captured collections</div>
    </div>
  );
};

const TrendChart = ({ data }) => {
  const chartData = (data || []).map((item) => ({
    date: item.date,
    received: parseMoney(item.received),
  }));
  const hasActivity = chartData.some((d) => d.received > 0);

  if (!hasActivity) {
    return (
      <div className="h-60 flex flex-col items-center justify-center gap-2.5 rounded-2xl border border-dashed border-slate-400/20 bg-[#070d1e]/60">
        <Inbox className="w-8 h-8 text-blue-300/40" />
        <span className="text-xs font-semibold text-[#c2cee8]">No captured payment activity in the last 7 days</span>
        <span className="text-[11px] text-[#7284a8]">Daily collections chart automatically once payments are recorded.</span>
      </div>
    );
  }

  return (
    <div className="h-60 w-full min-w-0">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={chartData} margin={{ top: 10, right: 12, left: 0, bottom: 0 }}>
          <defs>
            <linearGradient id="dashCollectionsStroke" x1="0" y1="0" x2="1" y2="0">
              <stop offset="0%" stopColor="#426bff" />
              <stop offset="55%" stopColor="#7465f5" />
              <stop offset="100%" stopColor="#43d5f5" />
            </linearGradient>
            <linearGradient id="dashCollectionsFill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#426bff" stopOpacity={0.42} />
              <stop offset="65%" stopColor="#43d5f5" stopOpacity={0.10} />
              <stop offset="100%" stopColor="#070b18" stopOpacity={0.0} />
            </linearGradient>
          </defs>
          <CartesianGrid strokeDasharray="3 4" vertical={false} stroke="rgba(148,163,184,0.12)" />
          <XAxis
            dataKey="date"
            axisLine={false}
            tickLine={false}
            tick={{ fontSize: 11, fill: '#889ab9' }}
            dy={8}
          />
          <YAxis
            axisLine={false}
            tickLine={false}
            width={62}
            tick={{ fontSize: 10, fill: '#889ab9' }}
            tickFormatter={(v) => (v >= 1000 ? `₹${(v / 1000).toFixed(v % 1000 === 0 ? 0 : 1)}k` : `₹${v}`)}
          />
          <Tooltip content={<CustomChartTooltip />} />
          <Area
            type="monotone"
            dataKey="received"
            stroke="url(#dashCollectionsStroke)"
            strokeWidth={2.8}
            fillOpacity={1}
            fill="url(#dashCollectionsFill)"
            activeDot={{ r: 5.5, fill: '#43d5f5', stroke: '#070b18', strokeWidth: 2 }}
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
};

export default function Dashboard() {
  const { user } = useAuth();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [refreshing, setRefreshing] = useState(false);

  const [selectedCustomerId, setSelectedCustomerId] = useState(null);
  const [selectedInvoiceId, setSelectedInvoiceId] = useState(null);
  const [isAddCustomerOpen, setIsAddCustomerOpen] = useState(false);
  const [isCreateInvoiceOpen, setIsCreateInvoiceOpen] = useState(false);
  const [isSimulatePaymentOpen, setIsSimulatePaymentOpen] = useState(false);

  const fetchSummary = async () => {
    try {
      const response = await axiosInstance.get('/dashboard/summary/');
      setData(response.data);
      setError(null);
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to load dashboard data. Please try again.');
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useEffect(() => {
    void fetchSummary();
  }, []);

  const handleRefresh = () => {
    setRefreshing(true);
    void fetchSummary();
  };

  const merchantDisplayName = user?.first_name
    ? `${user.first_name} ${user.last_name || ''}`.trim()
    : (user?.email ? user.email.split('@')[0] : 'Merchant');

  if (error) {
    return (
      <div className="flex flex-col items-center justify-center py-16 surface-card p-8 max-w-lg mx-auto mt-10">
        <div className="w-12 h-12 rounded-2xl bg-rose-500/15 border border-rose-400/30 text-rose-300 flex items-center justify-center mb-4">
          <AlertTriangle className="w-6 h-6" />
        </div>
        <h3 className="text-lg font-bold text-[#f5f7ff] mb-1.5">Unable to load dashboard</h3>
        <p className="text-[#9aa8c2] text-center text-xs mb-6 max-w-sm">{error}</p>
        <button onClick={handleRefresh} className="button-primary">
          <RefreshCcw className="w-3.5 h-3.5" /> Retry
        </button>
      </div>
    );
  }

  const totalReceivedSplit = splitINR(data?.total_received || '0.00');
  const totalInvoicedSplit = splitINR(data?.total_invoiced_value || '0.00');
  const totalOutstandingSplit = splitINR(data?.total_outstanding || '0.00');
  const totalPendingAmount = parseMoney(data?.total_outstanding_customers_amount);
  const totalOutstandingCustomersCount = Number(data?.total_outstanding_customers_count || 0);
  const reviewRequiredCount = Number(data?.review_required_count || 0);
  const overdueCount = Number(data?.overdue_invoices?.length || 0);

  const hasAttentionItems = data && (
    reviewRequiredCount > 0 ||
    totalOutstandingCustomersCount > 0 ||
    overdueCount > 0
  );

  const isBrandNewMerchant = data && (
    parseMoney(data.total_invoiced_value) === 0 &&
    parseMoney(data.total_received) === 0 &&
    (data.total_invoices || 0) === 0 &&
    (!data.recent_payments || data.recent_payments.length === 0)
  );

  const statusRows = data ? [
    { key: 'PAID', label: 'Paid', count: Number(data.invoices_by_status?.PAID || 0), gradient: 'from-emerald-400 to-cyan-400', icon: CheckCircle2, iconColor: 'text-emerald-300' },
    { key: 'ISSUED', label: 'Issued', count: Number(data.invoices_by_status?.ISSUED || 0), gradient: 'from-blue-500 to-indigo-400', icon: FileText, iconColor: 'text-blue-300' },
    { key: 'DRAFT', label: 'Draft', count: Number(data.invoices_by_status?.DRAFT || 0), gradient: 'from-slate-400 to-slate-500', icon: FileBox, iconColor: 'text-slate-300' },
    { key: 'CANCELLED', label: 'Cancelled', count: Number(data.invoices_by_status?.CANCELLED || 0), gradient: 'from-rose-400 to-orange-400', icon: Ban, iconColor: 'text-rose-300' },
  ] : [];
  const totalStatusCount = statusRows.reduce((sum, row) => sum + row.count, 0);

  return (
    <div className="space-y-6">
      {/* ========================================================
          SCULPTURAL ELECTRIC-BLUE GLASS HERO COMMAND CENTER
          (Inspired directly by attached fintech references)
          ======================================================== */}
      <motion.section
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.32, ease: [0.22, 1, 0.36, 1] }}
        className="fintech-hero"
        aria-label="Financial command center overview"
      >
        <div className="fintech-hero-circuit" aria-hidden="true" />
        <div className="fintech-hero-beam" aria-hidden="true" />
        <div className="fintech-hero-ring" aria-hidden="true" />

        <div className="relative z-10 flex flex-col gap-7">
          {/* Top greeting bar */}
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="max-w-xl">
              <span className="inline-flex items-center gap-1.5 rounded-full border border-cyan-300/30 bg-cyan-400/10 px-3 py-1 text-[10px] font-bold uppercase tracking-[0.14em] text-cyan-200">
                <Sparkles size={11} />
                Financial intelligence command center
              </span>
              <h1 className="mt-3 text-2xl sm:text-3xl font-bold tracking-tight text-white">
                Financial clarity, without the complexity.
              </h1>
              <p className="mt-1.5 text-xs sm:text-sm text-blue-100/75 leading-relaxed">
                Welcome back, <span className="font-semibold text-white">{merchantDisplayName}</span> — live canonical balances across invoices, captured collections, and reconciliation queues.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Link to="/dashboard/payments" className="button-secondary">
                <Wallet size={14} />
                <span>Payments</span>
              </Link>
              <button
                type="button"
                onClick={handleRefresh}
                disabled={refreshing || loading}
                className="button-primary"
                aria-label="Refresh dashboard"
              >
                <RefreshCcw className={`w-3.5 h-3.5 ${refreshing ? 'animate-spin' : ''}`} />
                <span>Refresh</span>
              </button>
            </div>
          </div>

          {/* Main hero focal split: Massive Total Received + 4 frosted glass mini-KPI tiles */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-end">
            <div className="lg:col-span-5 space-y-2">
              <div className="text-[11px] font-semibold uppercase tracking-[0.14em] text-blue-200/75">
                Captured Revenue Received
              </div>
              <div className="text-4xl sm:text-5xl xl:text-[54px] font-bold tracking-[-0.04em] leading-none text-white tabular-nums">
                {loading ? '—' : (
                  <>
                    <span>{totalReceivedSplit.whole}</span>
                    <span className="hero-fraction">{totalReceivedSplit.fraction}</span>
                  </>
                )}
              </div>
              <p className="text-xs text-blue-100/65">
                Settled &amp; captured transactions only · Pending and failed excluded
              </p>
            </div>

            <div className="lg:col-span-7 grid grid-cols-1 sm:grid-cols-2 gap-3.5">
              <div className="hero-glass-tile">
                <div className="flex items-center justify-between text-[11px] text-blue-100/70">
                  <span>Total Invoiced</span>
                  <IndianRupee size={14} className="text-cyan-300" />
                </div>
                <div className="mt-2 text-2xl font-bold tracking-tight text-white tabular-nums">
                  {loading ? '—' : (
                    <>
                      <span>{totalInvoicedSplit.whole}</span>
                      <span className="hero-fraction text-lg">{totalInvoicedSplit.fraction}</span>
                    </>
                  )}
                </div>
                <div className="mt-1 text-[10.5px] text-blue-200/60 tabular-nums">{totalStatusCount} invoices recorded</div>
              </div>

              <div className="hero-glass-tile">
                <div className="flex items-center justify-between text-[11px] text-blue-100/70">
                  <span>Outstanding Balance</span>
                  <AlertTriangle size={14} className="text-amber-300" />
                </div>
                <div className="mt-2 text-2xl font-bold tracking-tight text-white tabular-nums">
                  {loading ? '—' : (
                    <>
                      <span>{totalOutstandingSplit.whole}</span>
                      <span className="hero-fraction text-lg">{totalOutstandingSplit.fraction}</span>
                    </>
                  )}
                </div>
                <div className="mt-1 text-[10.5px] text-amber-200/80 tabular-nums">
                  {totalOutstandingCustomersCount > 0 ? `${totalOutstandingCustomersCount} customer(s) pending` : 'All settled'}
                </div>
              </div>

              <Link to="/dashboard/reconciliation" className="hero-glass-tile group block">
                <div className="flex items-center justify-between text-[11px] text-blue-100/70">
                  <span>Review Required</span>
                  <ArrowUpRight size={14} className="text-violet-300 transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5" />
                </div>
                <div className="mt-2 text-2xl font-bold tracking-tight text-white tabular-nums">
                  {loading ? '—' : reviewRequiredCount}
                </div>
                <div className="mt-1 text-[10.5px] text-violet-200/75">
                  {reviewRequiredCount > 0 ? 'Open reconciliation queue' : 'Queue is clear'}
                </div>
              </Link>

              <Link to="/dashboard/customer-financials" className="hero-glass-tile group block">
                <div className="flex items-center justify-between text-[11px] text-blue-100/70">
                  <span>Overdue Invoices</span>
                  <ArrowUpRight size={14} className="text-rose-300 transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5" />
                </div>
                <div className="mt-2 text-2xl font-bold tracking-tight text-white tabular-nums">
                  {loading ? '—' : overdueCount}
                </div>
                <div className="mt-1 text-[10.5px] text-blue-200/65">
                  View customer portfolios
                </div>
              </Link>
            </div>
          </div>
        </div>
      </motion.section>

      {/* Quick Actions Bar */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
        <button
          type="button"
          onClick={() => setIsAddCustomerOpen(true)}
          className="surface-card px-4 py-3.5 flex items-center gap-3 text-left transition-all hover:border-blue-400/40 hover:-translate-y-0.5"
        >
          <span className="w-9 h-9 rounded-xl bg-blue-500/15 border border-blue-400/30 text-blue-300 flex items-center justify-center shrink-0">
            <UserPlus size={16} />
          </span>
          <div className="min-w-0">
            <div className="text-xs font-semibold text-[#f5f7ff] truncate">Add Customer</div>
            <div className="text-[10.5px] text-[#8294b5] truncate">New billing profile</div>
          </div>
        </button>
        <button
          type="button"
          onClick={() => setIsCreateInvoiceOpen(true)}
          className="surface-card px-4 py-3.5 flex items-center gap-3 text-left transition-all hover:border-violet-400/40 hover:-translate-y-0.5"
        >
          <span className="w-9 h-9 rounded-xl bg-violet-500/15 border border-violet-400/30 text-violet-300 flex items-center justify-center shrink-0">
            <FilePlus size={16} />
          </span>
          <div className="min-w-0">
            <div className="text-xs font-semibold text-[#f5f7ff] truncate">Create Invoice</div>
            <div className="text-[10.5px] text-[#8294b5] truncate">Issue &amp; track dues</div>
          </div>
        </button>
        <button
          type="button"
          onClick={() => setIsSimulatePaymentOpen(true)}
          className="surface-card px-4 py-3.5 flex items-center gap-3 text-left transition-all hover:border-emerald-400/40 hover:-translate-y-0.5"
        >
          <span className="w-9 h-9 rounded-xl bg-emerald-500/15 border border-emerald-400/30 text-emerald-300 flex items-center justify-center shrink-0">
            <CreditCard size={16} />
          </span>
          <div className="min-w-0">
            <div className="text-xs font-semibold text-[#f5f7ff] truncate">Simulate Payment</div>
            <div className="text-[10.5px] text-[#8294b5] truncate">Local demo ledger</div>
          </div>
        </button>
        <Link
          to="/dashboard/customer-financials"
          className="surface-card px-4 py-3.5 flex items-center gap-3 text-left transition-all hover:border-cyan-400/40 hover:-translate-y-0.5"
        >
          <span className="w-9 h-9 rounded-xl bg-cyan-500/15 border border-cyan-400/30 text-cyan-300 flex items-center justify-center shrink-0">
            <Users size={16} />
          </span>
          <div className="min-w-0">
            <div className="text-xs font-semibold text-[#f5f7ff] truncate">Customer Financials</div>
            <div className="text-[10.5px] text-[#8294b5] truncate">Portfolio balances</div>
          </div>
        </Link>
      </div>

      {!loading && data && isBrandNewMerchant && (
        <div className="surface-card p-6 border-blue-400/25">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <h2 className="text-sm font-bold text-[#f5f7ff]">Workspace ready for your first record</h2>
              <p className="text-xs text-[#9aa8c2] mt-1">Add a customer, create an invoice, or record a demo payment to populate live analytics.</p>
            </div>
            <div className="flex gap-2">
              <button onClick={() => setIsAddCustomerOpen(true)} className="button-primary"><UserPlus size={14} /> Add Customer</button>
              <button onClick={() => setIsCreateInvoiceOpen(true)} className="button-secondary"><FilePlus size={14} /> Create Invoice</button>
            </div>
          </div>
        </div>
      )}

      {!loading && data && (
        <>
          {/* Attention Required */}
          {hasAttentionItems && (
            <section
              className="rounded-2xl border border-amber-400/25 bg-gradient-to-r from-amber-500/10 via-[#10182e]/90 to-rose-500/10 p-5 space-y-3 backdrop-blur-xl"
              aria-label="Items requiring attention"
            >
              <h2 className="text-sm font-bold text-[#f5f7ff] flex items-center gap-2">
                <span className="w-7 h-7 rounded-lg bg-amber-400/15 border border-amber-300/30 text-amber-300 flex items-center justify-center">
                  <AlertTriangle size={15} />
                </span>
                Attention Required
              </h2>
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
                {reviewRequiredCount > 0 && (
                  <div className="flex items-center justify-between gap-3 rounded-xl border border-amber-400/20 bg-[#080e20]/70 px-4 py-3">
                    <span className="text-xs font-medium text-[#e2ebff]">
                      {reviewRequiredCount} reconciliation {reviewRequiredCount === 1 ? 'case requires' : 'cases require'} manual review
                    </span>
                    <Link to="/dashboard/reconciliation" className="text-xs font-semibold text-cyan-300 hover:underline inline-flex items-center gap-1 whitespace-nowrap">
                      Review <ArrowRight size={13} />
                    </Link>
                  </div>
                )}
                {overdueCount > 0 && (
                  <div className="flex items-center justify-between gap-3 rounded-xl border border-rose-400/20 bg-[#080e20]/70 px-4 py-3">
                    <span className="text-xs font-medium text-[#e2ebff]">
                      {overdueCount} {overdueCount === 1 ? 'invoice is' : 'invoices are'} overdue
                    </span>
                    <Link to="/dashboard/invoices" className="text-xs font-semibold text-rose-300 hover:underline inline-flex items-center gap-1 whitespace-nowrap">
                      View <ArrowRight size={13} />
                    </Link>
                  </div>
                )}
              </div>
              {totalOutstandingCustomersCount > 0 && (
                <div className="rounded-xl border border-slate-400/15 bg-[#080e20]/70 p-4 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-xs font-medium text-[#e2ebff]">
                      {totalOutstandingCustomersCount} {totalOutstandingCustomersCount === 1 ? 'customer has' : 'customers have'} pending balances ·{' '}
                      <span className="text-amber-300 font-bold tabular-nums">{formatINR(totalPendingAmount)}</span> total
                    </span>
                    <Link to="/dashboard/customer-financials" className="text-xs font-semibold text-blue-300 hover:underline inline-flex items-center gap-1">
                      Open portfolios <ArrowRight size={13} />
                    </Link>
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                    {data.outstanding_customers?.slice(0, 3).map((c) => (
                      <button
                        key={c.id}
                        type="button"
                        onClick={() => setSelectedCustomerId(c.id)}
                        className="flex items-center justify-between gap-2 px-3 py-2.5 rounded-lg border border-slate-400/15 bg-white/[0.03] hover:bg-blue-500/15 text-left transition-colors"
                      >
                        <span className="text-xs font-medium text-[#dce5fb] truncate">{c.name}</span>
                        <span className="text-xs font-bold text-rose-300 tabular-nums whitespace-nowrap">{formatINR(c.outstanding_amount)}</span>
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </section>
          )}

          {/* Analytics Row */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
            <div className="surface-card p-6 lg:col-span-1 flex flex-col">
              <div className="flex items-center justify-between mb-6">
                <div>
                  <h2 className="text-sm font-bold text-[#f5f7ff]">Invoice Status Breakdown</h2>
                  <p className="text-[11px] text-[#8294b5] mt-0.5 tabular-nums">{totalStatusCount} total invoices</p>
                </div>
                <FileText size={16} className="text-blue-300/70" />
              </div>
              <div className="space-y-4 flex-1">
                {statusRows.map(({ key, label, count, gradient, icon: Icon, iconColor }) => {
                  const pct = totalStatusCount > 0 ? Math.round((count / totalStatusCount) * 100) : 0;
                  return (
                    <div key={key} className="space-y-2">
                      <div className="flex items-center justify-between text-xs">
                        <span className="flex items-center gap-2 font-medium text-[#d4def5]">
                          <Icon size={14} className={iconColor} />
                          {label}
                        </span>
                        <span className="tabular-nums font-bold text-[#f5f7ff]">
                          {count} <span className="font-normal text-[#7486a8]">({pct}%)</span>
                        </span>
                      </div>
                      <div className="h-2 w-full rounded-full bg-white/[0.06] overflow-hidden">
                        <div className={`h-full rounded-full bg-gradient-to-r ${gradient} transition-all duration-500`} style={{ width: `${pct}%` }} />
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            <div className="surface-card p-6 lg:col-span-2 flex flex-col min-w-0">
              <div className="flex items-center justify-between gap-2 mb-5">
                <div>
                  <h2 className="text-sm font-bold text-[#f5f7ff] flex items-center gap-2">
                    <TrendingUp size={16} className="text-cyan-300" />
                    7-Day Collection Trend
                  </h2>
                  <p className="text-[11px] text-[#8294b5] mt-0.5">Daily captured revenue (INR)</p>
                </div>
                <Link to="/dashboard/payments" className="text-xs font-semibold text-blue-300 hover:text-cyan-300 transition-colors">
                  Open ledger →
                </Link>
              </div>
              <TrendChart data={data.payment_trend} />
            </div>
          </div>

          {/* Pending Customers */}
          <div className="surface-card overflow-hidden">
            <div className="card-header">
              <div>
                <h2 className="text-sm font-bold text-[#f5f7ff]">Customers with Pending Balances</h2>
                <p className="text-[11px] text-[#8294b5] mt-0.5">Sorted by highest canonical outstanding balance</p>
              </div>
              <Link to="/dashboard/customer-financials" className="text-xs font-semibold text-blue-300 hover:text-cyan-300 whitespace-nowrap">
                View all →
              </Link>
            </div>
            {!data.outstanding_customers || data.outstanding_customers.length === 0 ? (
              <div className="p-10 text-center text-[#8294b5]">
                <CheckCircle2 className="w-9 h-9 text-emerald-400/80 mx-auto mb-2" />
                <p className="text-xs font-medium text-[#b9c7e4]">All customer balances are settled or up to date.</p>
              </div>
            ) : (
              <div className="table-scroll">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Customer</th>
                      <th className="text-right">Invoiced</th>
                      <th className="text-right">Received</th>
                      <th className="text-right">Outstanding</th>
                      <th>Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.outstanding_customers.map((c) => (
                      <tr key={c.id} onClick={() => setSelectedCustomerId(c.id)} className="cursor-pointer">
                        <td className="font-semibold text-[#f5f7ff]">{c.name}</td>
                        <td className="text-right tabular-nums">{formatINR(c.total_invoiced)}</td>
                        <td className="text-right tabular-nums text-emerald-300 font-medium">{formatINR(c.total_received)}</td>
                        <td className="text-right tabular-nums text-rose-300 font-bold">{formatINR(c.outstanding_amount)}</td>
                        <td><StatusBadge status="PENDING" /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
            <div className="surface-card overflow-hidden">
              <div className="card-header">
                <h2 className="text-sm font-bold text-[#f5f7ff]">Recent Payments</h2>
                <Link to="/dashboard/payments" className="text-xs font-semibold text-blue-300 hover:text-cyan-300">View all →</Link>
              </div>
              {!data.recent_payments || data.recent_payments.length === 0 ? (
                <div className="p-10 text-center text-[#8294b5]">
                  <Inbox className="w-8 h-8 text-blue-300/40 mx-auto mb-2" />
                  <p className="text-xs">Payments appear here once recorded or imported.</p>
                </div>
              ) : (
                <div className="table-scroll">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Reference</th>
                        <th className="text-right">Amount</th>
                        <th>Status</th>
                        <th>Invoice</th>
                        <th>Date</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.recent_payments.map((p) => (
                        <tr key={p.id}>
                          <td className="font-mono text-[11px] font-semibold text-[#eaf0ff]">{p.transaction_reference}</td>
                          <td className="text-right tabular-nums font-bold text-[#f5f7ff]">{formatINR(p.amount)}</td>
                          <td><StatusBadge status={p.status} /></td>
                          <td className="text-xs text-[#9aa8c2]">{p.invoice_number || '—'}</td>
                          <td className="text-xs text-[#7e90b3] whitespace-nowrap">{p.date}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            <div className="surface-card overflow-hidden">
              <div className="card-header">
                <h2 className="text-sm font-bold text-[#f5f7ff]">Recent Reconciliation</h2>
                <Link to="/dashboard/history" className="text-xs font-semibold text-blue-300 hover:text-cyan-300">History →</Link>
              </div>
              {!data.recent_reconciliations || data.recent_reconciliations.length === 0 ? (
                <div className="p-10 text-center text-[#8294b5]">
                  <GitCompareArrows className="w-8 h-8 text-blue-300/40 mx-auto mb-2" />
                  <p className="text-xs">Reconciliation activity appears here once processed.</p>
                </div>
              ) : (
                <div className="table-scroll">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Invoice</th>
                        <th>Match</th>
                        <th className="text-right">Amount</th>
                        <th>Status</th>
                        <th>Date</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.recent_reconciliations.map((r) => (
                        <tr key={r.id}>
                          <td className="text-xs font-semibold text-[#f5f7ff]">{r.invoice_number || 'Unlinked'}</td>
                          <td>
                            <span className="inline-flex items-center px-2 py-0.5 rounded-md text-[10px] font-semibold bg-violet-500/15 text-violet-200 border border-violet-400/25">
                              {r.match_type.replaceAll('_', ' ')}
                            </span>
                          </td>
                          <td className="text-right tabular-nums font-bold text-[#f5f7ff]">{formatINR(r.amount)}</td>
                          <td><StatusBadge status={r.status} /></td>
                          <td className="text-xs text-[#7e90b3] whitespace-nowrap">{r.date}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        </>
      )}

      {selectedCustomerId && <CustomerDetailModal customerId={selectedCustomerId} onClose={() => setSelectedCustomerId(null)} onSuccess={fetchSummary} />}
      {selectedInvoiceId && <InvoiceDetailModal invoiceId={selectedInvoiceId} onClose={() => setSelectedInvoiceId(null)} onSuccess={fetchSummary} />}
      {isAddCustomerOpen && <CreateCustomerModal onClose={() => setIsAddCustomerOpen(false)} onSuccess={fetchSummary} />}
      {isCreateInvoiceOpen && <CreateInvoiceModal onClose={() => setIsCreateInvoiceOpen(false)} onSuccess={fetchSummary} />}
      {isSimulatePaymentOpen && <SimulatePaymentModal isOpen={isSimulatePaymentOpen} onClose={() => setIsSimulatePaymentOpen(false)} onSuccess={fetchSummary} />}
    </div>
  );
}
