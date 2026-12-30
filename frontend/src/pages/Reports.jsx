import React, { useState, useEffect, useCallback } from 'react';
import {
  Area, AreaChart, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer,
  PieChart, Pie, Cell,
} from 'recharts';
import { format } from 'date-fns';
import { Download, TrendingUp, IndianRupee, AlertCircle, Calendar } from 'lucide-react';
import { reportsApi } from '../api/reports';
import { getApiErrorMessage } from '../api/axios';
import { useToast } from '../context/ToastContext';
import { ErrorState, LoadingState } from '../components/ui/AsyncState';
import PageHeader from '../components/ui/PageHeader';
import MetricCard from '../components/ui/MetricCard';
import { formatINR } from '../utils/payments';

const CHART_COLORS = ['#22c58b', '#426bff', '#f26b7a', '#f5b449'];

const TrendTooltip = ({ active, payload, label }) => {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-xl border border-blue-400/30 bg-[#0b132b]/95 px-4 py-3 text-white shadow-2xl backdrop-blur-xl">
      <div className="text-[10px] font-bold uppercase tracking-widest text-blue-300/80">{label}</div>
      <div className="mt-1 text-base font-bold tabular-nums">{formatINR(payload[0].value)}</div>
    </div>
  );
};

export default function Reports() {
  const [summary, setSummary] = useState(null);
  const [trend, setTrend] = useState([]);
  const [topCustomers, setTopCustomers] = useState([]);
  const [overdue, setOverdue] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [exporting, setExporting] = useState(false);
  const { addToast } = useToast();

  const [dateRange, setDateRange] = useState({
    startDate: format(new Date(new Date().setMonth(new Date().getMonth() - 1)), 'yyyy-MM-dd'),
    endDate: format(new Date(), 'yyyy-MM-dd'),
  });

  const fetchReportData = useCallback(async () => {
    if (dateRange.startDate > dateRange.endDate) {
      setError('Start date must be on or before the end date.');
      setLoading(false);
      return;
    }
    try {
      setLoading(true);
      setError(null);
      const [summaryRes, trendRes, customersRes, overdueRes] = await Promise.all([
        reportsApi.getSummary(dateRange.startDate, dateRange.endDate),
        reportsApi.getPaymentTrend(dateRange.startDate, dateRange.endDate),
        reportsApi.getTopCustomers(),
        reportsApi.getOverdueInvoices(),
      ]);

      setSummary(summaryRes.data);
      const formattedTrend = (Array.isArray(trendRes.data) ? trendRes.data : []).map((item) => ({
        ...item,
        date: format(new Date(item.date), 'MMM dd'),
      }));
      setTrend(formattedTrend);
      setTopCustomers(Array.isArray(customersRes.data) ? customersRes.data : []);
      setOverdue(Array.isArray(overdueRes.data) ? overdueRes.data : []);
    } catch (requestError) {
      setError(getApiErrorMessage(requestError, 'Could not load report data.'));
    } finally {
      setLoading(false);
    }
  }, [dateRange.endDate, dateRange.startDate]);

  useEffect(() => {
    void fetchReportData();
  }, [fetchReportData]);

  const handleExport = async () => {
    if (dateRange.startDate > dateRange.endDate) {
      addToast('Choose a valid date range before exporting.', 'error');
      return;
    }
    setExporting(true);
    try {
      const response = await reportsApi.exportReport(dateRange.startDate, dateRange.endDate);
      const url = window.URL.createObjectURL(new Blob([response.data]));
      const link = document.createElement('a');
      link.href = url;
      link.setAttribute('download', `merchant_report_${dateRange.startDate}_to_${dateRange.endDate}.csv`);
      document.body.appendChild(link);
      link.click();
      link.parentNode.removeChild(link);
      window.URL.revokeObjectURL(url);
      addToast('CSV report downloaded.', 'success');
    } catch (requestError) {
      addToast(getApiErrorMessage(requestError, 'Could not export the report.'), 'error');
    } finally {
      setExporting(false);
    }
  };

  if (loading && !summary) {
    return <LoadingState label="Loading financial reports…" />;
  }

  if (error) {
    return (
      <div className="space-y-5">
        <PageHeader eyebrow="Analytics" title="Financial reports" description="Review payments, invoices, and collection activity." />
        <ErrorState title="Report data unavailable" description={error} onRetry={() => void fetchReportData()} />
      </div>
    );
  }

  const invoiceStatusData = summary ? [
    { name: 'Paid', value: summary.invoices.paid_count },
    { name: 'Pending', value: summary.invoices.pending_count },
    { name: 'Overdue', value: summary.invoices.overdue_count },
  ] : [];

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Analytics & exports"
        title="Financial reports"
        description="Period-filtered revenue, payment trends, customer rankings, and CSV exports backed by canonical totals."
        action={(
          <button
            onClick={handleExport}
            disabled={exporting || dateRange.startDate > dateRange.endDate}
            className="button-primary"
          >
            <Download className="w-3.5 h-3.5" />
            <span>{exporting ? 'Preparing CSV…' : 'Export CSV'}</span>
          </button>
        )}
      />

      <div className="surface-card p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2 text-xs font-semibold text-slate-600">
          <Calendar className="w-4 h-4 text-slate-400" />
          <span>Reporting period</span>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <input
            type="date"
            value={dateRange.startDate}
            max={dateRange.endDate}
            onChange={(e) => setDateRange((current) => ({ ...current, startDate: e.target.value }))}
            aria-label="Report start date"
            className="filter-input w-auto"
          />
          <span className="text-xs text-slate-400">to</span>
          <input
            type="date"
            value={dateRange.endDate}
            min={dateRange.startDate}
            onChange={(e) => setDateRange((current) => ({ ...current, endDate: e.target.value }))}
            aria-label="Report end date"
            className="filter-input w-auto"
          />
        </div>
      </div>

      {summary && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <MetricCard
            title="Total Invoiced"
            value={summary.financials.total_invoiced}
            subtitle={`${summary.invoices.count} invoices in period`}
            icon={TrendingUp}
            tone="blue"
            formatCurrency
          />
          <MetricCard
            title="Total Received"
            value={summary.financials.total_received}
            subtitle={`${summary.payments.success_count} successful payments`}
            icon={IndianRupee}
            tone="teal"
            formatCurrency
          />
          <MetricCard
            title="Total Pending"
            value={summary.financials.total_pending}
            subtitle={`${summary.invoices.overdue_count} overdue invoices`}
            icon={AlertCircle}
            tone="amber"
            formatCurrency
            highlight={Number(summary.financials.total_pending || 0) > 0}
          />
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="surface-card p-5 min-w-0">
          <div className="mb-4">
            <h2 className="text-sm font-bold text-slate-900">Payment Trend</h2>
            <p className="text-[11px] text-slate-500 mt-0.5">Daily captured payment volume (INR)</p>
          </div>
          <div className="h-72">
            {trend.length > 0 ? (
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={trend} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                  <defs>
                    <linearGradient id="reportTrendStroke" x1="0" y1="0" x2="1" y2="0">
                      <stop offset="0%" stopColor="#426bff" />
                      <stop offset="55%" stopColor="#7465f5" />
                      <stop offset="100%" stopColor="#43d5f5" />
                    </linearGradient>
                    <linearGradient id="reportTrendFill" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#426bff" stopOpacity={0.38} />
                      <stop offset="70%" stopColor="#43d5f5" stopOpacity={0.08} />
                      <stop offset="100%" stopColor="#070b18" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 4" vertical={false} stroke="rgba(148,163,184,0.12)" />
                  <XAxis dataKey="date" axisLine={false} tickLine={false} tick={{ fontSize: 11, fill: '#889ab9' }} />
                  <YAxis
                    axisLine={false}
                    tickLine={false}
                    width={62}
                    tick={{ fontSize: 10, fill: '#889ab9' }}
                    tickFormatter={(v) => (v >= 1000 ? `₹${(v / 1000).toFixed(0)}k` : `₹${v}`)}
                  />
                  <Tooltip content={<TrendTooltip />} />
                  <Area type="monotone" dataKey="amount" stroke="url(#reportTrendStroke)" strokeWidth={2.8} fill="url(#reportTrendFill)" activeDot={{ r: 5.5, fill: '#43d5f5', stroke: '#070b18', strokeWidth: 2 }} />
                </AreaChart>
              </ResponsiveContainer>
            ) : (
              <div className="flex items-center justify-center h-full rounded-xl border border-dashed border-slate-200 text-xs text-slate-500">
                No payment data for this period.
              </div>
            )}
          </div>
        </div>

        <div className="surface-card p-5 min-w-0">
          <div className="mb-4">
            <h2 className="text-sm font-bold text-slate-900">Invoice Status Overview</h2>
            <p className="text-[11px] text-slate-500 mt-0.5">Distribution across paid, pending, and overdue</p>
          </div>
          <div className="h-72">
            {summary?.invoices.count > 0 ? (
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={invoiceStatusData}
                    cx="50%"
                    cy="50%"
                    innerRadius={62}
                    outerRadius={94}
                    paddingAngle={4}
                    dataKey="value"
                  >
                    {invoiceStatusData.map((entry, index) => (
                      <Cell key={`cell-${entry.name}`} fill={CHART_COLORS[index % CHART_COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip contentStyle={{ backgroundColor: '#0b132b', border: '1px solid rgba(94,132,255,0.32)', borderRadius: '12px', color: '#f5f7ff' }} />
                  <Legend wrapperStyle={{ color: '#b7c4de', fontSize: '12px' }} />
                </PieChart>
              </ResponsiveContainer>
            ) : (
              <div className="flex items-center justify-center h-full rounded-xl border border-dashed border-slate-200 text-xs text-slate-500">
                No invoices in this period.
              </div>
            )}
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="surface-card overflow-hidden">
          <div className="card-header">
            <h2 className="text-sm font-bold text-slate-900">Top Customers (by revenue)</h2>
          </div>
          <ul className="divide-y divide-slate-100">
            {topCustomers.length > 0 ? topCustomers.map((customer) => (
              <li key={customer.id} className="px-5 py-3.5 flex justify-between items-center gap-3 hover:bg-slate-50/70">
                <div className="min-w-0">
                  <p className="text-xs font-semibold text-slate-900 truncate">{customer.name}</p>
                  <p className="text-[11px] text-slate-500 tabular-nums">Pending: {formatINR(customer.pending_amount)}</p>
                </div>
                <p className="text-xs font-bold text-emerald-700 tabular-nums whitespace-nowrap">{formatINR(customer.total_received)}</p>
              </li>
            )) : (
              <li className="px-5 py-8 text-xs text-slate-500 text-center">No customer data available.</li>
            )}
          </ul>
        </div>

        <div className="surface-card overflow-hidden">
          <div className="card-header">
            <h2 className="text-sm font-bold text-slate-900">Overdue Invoices</h2>
            <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-rose-50 text-rose-700 border border-rose-200 tabular-nums">
              {overdue.length} total
            </span>
          </div>
          <div className="max-h-96 overflow-y-auto">
            <ul className="divide-y divide-slate-100">
              {overdue.length > 0 ? overdue.map((inv) => (
                <li key={inv.id} className="px-5 py-3.5 flex justify-between items-center gap-3 hover:bg-slate-50/70">
                  <div className="min-w-0">
                    <p className="text-xs font-mono font-bold text-slate-900">{inv.invoice_number}</p>
                    <p className="text-[11px] text-slate-500 truncate">{inv.customer_name}</p>
                  </div>
                  <div className="text-right whitespace-nowrap">
                    <p className="text-xs font-bold text-slate-900 tabular-nums">{formatINR(inv.pending)}</p>
                    <p className="text-[10px] font-semibold text-rose-600 tabular-nums">{inv.days_overdue} days overdue</p>
                  </div>
                </li>
              )) : (
                <li className="px-5 py-8 text-xs text-slate-500 text-center">No overdue invoices.</li>
              )}
            </ul>
          </div>
        </div>
      </div>
    </div>
  );
}
