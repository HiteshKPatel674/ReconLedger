import { useCallback, useEffect, useState } from 'react';
import {
  ArrowDownUp,
  Banknote,
  CircleAlert,
  CircleDollarSign,
  CreditCard,
  FilePlus,
  Loader2,
  ReceiptText,
  Search,
  UserRound,
  Users,
  X,
} from 'lucide-react';
import axiosInstance, { getApiErrorMessage } from '../api/axios';
import { useDebounce } from '../hooks/useDebounce';
import { normalizePageResponse } from '../utils/apiResponse';
import PaginationControls from '../components/ui/PaginationControls';
import MetricCard from '../components/ui/MetricCard';
import PageHeader from '../components/ui/PageHeader';
import StatusBadge from '../components/ui/StatusBadge';
import CustomerDetailModal from '../components/CustomerDetailModal';
import CreateInvoiceModal from '../components/CreateInvoiceModal';
import { formatINR, formatShortDate } from '../utils/payments';

export default function CustomerFinancials() {
  const [rows, setRows] = useState([]);
  const [overview, setOverview] = useState({});
  const [pageInfo, setPageInfo] = useState({ count: 0, next: null, previous: null });
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState('');
  const [status, setStatus] = useState('all');
  const [ordering, setOrdering] = useState('name');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [customerId, setCustomerId] = useState(null);
  const [invoiceCustomer, setInvoiceCustomer] = useState(null);
  const debouncedSearch = useDebounce(search, 250);

  const fetchData = useCallback(async () => {
    setLoading(true);
    try {
      const { data } = await axiosInstance.get('/customer-financials/', {
        params: { page, search: debouncedSearch, ordering, ...(status === 'all' ? {} : { status }) },
      });
      const normalized = normalizePageResponse(data);
      setRows(normalized.results);
      setPageInfo(normalized);
      setOverview(data.overview || {});
      setError('');
    } catch (requestError) {
      setError(getApiErrorMessage(requestError, 'Could not load customer financials.'));
      setRows([]);
    } finally {
      setLoading(false);
    }
  }, [page, debouncedSearch, ordering, status]);

  useEffect(() => {
    void fetchData();
  }, [fetchData]);

  const toggleSort = () => {
    setOrdering((value) => (value.startsWith('-') ? value.slice(1) : `-${value}`));
    setPage(1);
  };

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Receivables & portfolio"
        title="Customer Financials"
        description="Canonical customer-level balances, invoice history, and collected payments with pending and failed transactions excluded."
      />

      <section className="space-y-3.5" aria-label="Portfolio financial metrics">
        <div className="grid sm:grid-cols-3 gap-4">
          <MetricCard title="Total invoiced" value={overview.total_invoiced || '0.00'} subtitle="Issued & billable portfolio" icon={ReceiptText} tone="blue" formatCurrency />
          <MetricCard title="Total received" value={overview.total_received || '0.00'} subtitle="Captured receipts only" icon={CreditCard} tone="teal" formatCurrency />
          <MetricCard title="Total outstanding" value={overview.total_outstanding || '0.00'} subtitle="Remaining canonical balance" icon={CircleDollarSign} tone="amber" formatCurrency highlight />
        </div>
        <div className="grid grid-cols-2 xl:grid-cols-4 gap-3.5">
          <MetricCard title="Customers with dues" value={overview.customers_with_outstanding ?? 0} icon={Users} tone="amber" />
          <MetricCard title="Unpaid invoices" value={overview.unpaid_invoices ?? 0} icon={CircleAlert} tone="amber" />
          <MetricCard title="Partially paid" value={overview.partially_paid_invoices ?? 0} icon={Banknote} tone="blue" />
          <MetricCard title="Fully paid" value={overview.fully_paid_invoices ?? 0} icon={ReceiptText} tone="teal" />
        </div>
      </section>

      {error && (
        <div className="state-error" role="alert">
          <span>{error}</span>
          <button className="button-secondary" onClick={() => void fetchData()}>Retry</button>
        </div>
      )}

      <section className="surface-card overflow-hidden">
        <div className="card-header">
          <div className="relative w-full lg:max-w-sm">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              value={search}
              onChange={(event) => { setSearch(event.target.value); setPage(1); }}
              placeholder="Search name, email, or phone…"
              aria-label="Search customer financials"
              className="filter-input pl-9 pr-8"
            />
            {search && (
              <button
                type="button"
                aria-label="Clear search"
                onClick={() => { setSearch(''); setPage(1); }}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-700"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            )}
          </div>

          <div className="flex flex-wrap gap-2">
            <select
              value={status}
              onChange={(event) => { setStatus(event.target.value); setPage(1); }}
              aria-label="Filter customer financial status"
              className="filter-select"
            >
              <option value="all">All customers</option>
              <option value="outstanding">Has outstanding balance</option>
              <option value="unpaid">Unpaid</option>
              <option value="partially_paid">Partially paid</option>
              <option value="paid">Paid</option>
            </select>
            <select
              value={ordering}
              onChange={(event) => { setOrdering(event.target.value); setPage(1); }}
              aria-label="Sort customer financials"
              className="filter-select"
            >
              <option value="name">Name A to Z</option>
              <option value="-name">Name Z to A</option>
              <option value="outstanding_amount">Outstanding low to high</option>
              <option value="-outstanding_amount">Outstanding high to low</option>
              <option value="total_invoiced">Invoiced low to high</option>
              <option value="-total_invoiced">Invoiced high to low</option>
              <option value="invoice_count">Invoice count low to high</option>
              <option value="-invoice_count">Invoice count high to low</option>
              <option value="last_payment_at">Last payment oldest first</option>
              <option value="-last_payment_at">Last payment newest first</option>
            </select>
            <button type="button" className="button-secondary" onClick={toggleSort}>
              <ArrowDownUp size={14} />
              {ordering.startsWith('-') ? 'Desc' : 'Asc'}
            </button>
          </div>
        </div>

        <div className="table-scroll">
          {loading ? (
            <div className="h-52 flex items-center justify-center gap-2.5 text-xs text-slate-500">
              <Loader2 className="w-4 h-4 animate-spin text-blue-600" />
              Loading customer financial summaries…
            </div>
          ) : rows.length === 0 ? (
            <div className="p-14 text-center text-xs text-slate-500">
              No matching customer financial records.
            </div>
          ) : (
            <table className="data-table min-w-[1040px]">
              <thead>
                <tr>
                  <th>Customer</th>
                  <th className="text-right">Invoiced</th>
                  <th className="text-right" title="Successfully applied payment amount net of applied refunds">Received (net)</th>
                  <th className="text-right">Outstanding</th>
                  <th className="text-center">Invoices</th>
                  <th className="text-center">Unpaid / Partial</th>
                  <th>Last payment</th>
                  <th>Status</th>
                  <th className="text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.id} className="hover:bg-blue-50/40">
                    <td>
                      <button
                        type="button"
                        onClick={() => setCustomerId(row.id)}
                        className="text-left flex items-center gap-3 group"
                      >
                        <span className="w-9 h-9 rounded-xl bg-gradient-to-br from-blue-50 to-indigo-100 border border-blue-200/70 text-blue-700 grid place-items-center shrink-0">
                          <UserRound size={16} />
                        </span>
                        <span>
                          <b className="block text-xs font-semibold text-slate-900 group-hover:text-blue-700 group-hover:underline">
                            {row.name}
                          </b>
                          <small className="text-[11px] text-slate-400">
                            {row.email || row.phone_number || 'No contact details'}
                          </small>
                        </span>
                      </button>
                    </td>
                    <td className="text-right tabular-nums text-xs">{formatINR(row.total_invoiced)}</td>
                    <td
                      className="text-right tabular-nums text-xs font-semibold text-emerald-700"
                      title={`Gross captured receipts: ${formatINR(row.total_received)}`}
                    >
                      {formatINR(row.net_applied ?? row.total_received)}
                    </td>
                    <td className={`text-right tabular-nums text-xs font-bold ${Number(row.outstanding_amount) > 0 ? 'text-rose-700' : 'text-slate-700'}`}>
                      {formatINR(row.outstanding_amount)}
                    </td>
                    <td className="text-center tabular-nums text-xs">{row.invoice_count}</td>
                    <td className="text-center tabular-nums text-xs text-slate-600">
                      {row.unpaid_invoice_count} / {row.partially_paid_invoice_count}
                    </td>
                    <td className="text-xs text-slate-500 whitespace-nowrap tabular-nums">
                      {formatShortDate(row.last_payment_at)}
                    </td>
                    <td><StatusBadge status={row.financial_status} /></td>
                    <td className="text-right">
                      <div className="inline-flex items-center gap-1.5">
                        <button type="button" onClick={() => setCustomerId(row.id)} className="button-secondary">View</button>
                        <button
                          type="button"
                          onClick={() => setInvoiceCustomer({ id: row.id, name: row.name })}
                          className="button-secondary"
                        >
                          <FilePlus size={13} /> Invoice
                        </button>
                        {Number(row.outstanding_amount) > 0 && (
                          <button type="button" onClick={() => setCustomerId(row.id)} className="button-primary">
                            <Banknote size={13} /> Collect
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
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
      </section>

      {customerId && <CustomerDetailModal customerId={customerId} onClose={() => setCustomerId(null)} onSuccess={() => void fetchData()} />}
      {invoiceCustomer && (
        <CreateInvoiceModal
          initialCustomerId={invoiceCustomer.id}
          initialCustomerName={invoiceCustomer.name}
          onClose={() => setInvoiceCustomer(null)}
          onSuccess={() => void fetchData()}
        />
      )}
    </div>
  );
}
