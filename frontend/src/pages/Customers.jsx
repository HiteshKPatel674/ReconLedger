import React, { useState, useEffect, useCallback } from 'react';
import { Users, Search, Plus, Mail, Phone, ArrowRight, X } from 'lucide-react';
import { useSearchParams } from 'react-router-dom';
import axiosInstance, { getApiErrorMessage } from '../api/axios';
import CreateCustomerModal from '../components/CreateCustomerModal';
import CustomerDetailModal from '../components/CustomerDetailModal';
import { useDebounce } from '../hooks/useDebounce';
import PaginationControls from '../components/ui/PaginationControls';
import PageHeader from '../components/ui/PageHeader';
import { normalizePageResponse } from '../utils/apiResponse';
import { formatShortDate } from '../utils/payments';

export default function Customers() {
  const [customers, setCustomers] = useState([]);
  const [page, setPage] = useState(1);
  const [pageInfo, setPageInfo] = useState({ count: 0, next: null, previous: null });
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [searchQuery, setSearchQuery] = useState('');
  const debouncedSearch = useDebounce(searchQuery, 260);
  const [searchParams, setSearchParams] = useSearchParams();
  const paymentStatusParam = searchParams.get('payment_status');
  const customerIdParam = searchParams.get('customerId');

  const [isCreateModalOpen, setIsCreateModalOpen] = useState(false);
  const [selectedCustomerId, setSelectedCustomerId] = useState(customerIdParam || null);

  useEffect(() => {
    if (customerIdParam) setSelectedCustomerId(customerIdParam);
  }, [customerIdParam]);

  const fetchCustomers = useCallback(async () => {
    try {
      setLoading(true);
      const params = { page };
      if (debouncedSearch) params.search = debouncedSearch;
      if (paymentStatusParam) params.payment_status = paymentStatusParam;
      const res = await axiosInstance.get('/customers/', { params });
      const normalized = normalizePageResponse(res.data);
      setCustomers(normalized.results);
      setPageInfo(normalized);
      setLoadError('');
    } catch (err) {
      setCustomers([]);
      setPageInfo({ count: 0, next: null, previous: null });
      setLoadError(getApiErrorMessage(err, 'Unable to load customers.'));
    } finally {
      setLoading(false);
    }
  }, [debouncedSearch, paymentStatusParam, page]);

  useEffect(() => {
    void fetchCustomers();
  }, [fetchCustomers]);

  const emptyState = searchQuery.trim()
    ? { title: 'No matching customers', desc: `No customers match "${searchQuery.trim()}".` }
    : { title: 'No customers yet', desc: 'Add your first customer to start issuing invoices and recording collections.' };

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Directory"
        title="Customers"
        description="Manage merchant-scoped customer profiles, contact details, and billing history."
        action={(
          <button onClick={() => setIsCreateModalOpen(true)} className="button-primary">
            <Plus className="w-4 h-4" />
            <span>Add customer</span>
          </button>
        )}
      />

      {loadError && (
        <div className="state-error" role="alert">
          <span>{loadError}</span>
          <button className="button-secondary" onClick={() => void fetchCustomers()}>Retry</button>
        </div>
      )}

      <div className="surface-card overflow-hidden">
        <div className="card-header">
          <div className="relative w-full sm:w-96">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => { setSearchQuery(e.target.value); setPage(1); }}
              placeholder="Search by name, email, or phone…"
              aria-label="Search customers"
              className="filter-input pl-9 pr-8"
            />
            {searchQuery && (
              <button
                type="button"
                aria-label="Clear customer search"
                onClick={() => { setSearchQuery(''); setPage(1); }}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-700"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            )}
          </div>

          <div className="flex items-center gap-2 text-xs text-slate-500">
            {paymentStatusParam === 'pending' && (
              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 bg-amber-50 text-amber-800 border border-amber-200 rounded-full text-[11px] font-semibold">
                Pending balances only
                <button
                  type="button"
                  aria-label="Remove pending filter"
                  onClick={() => {
                    const next = new URLSearchParams(searchParams);
                    next.delete('payment_status');
                    setSearchParams(next);
                  }}
                  className="hover:text-amber-950"
                >
                  <X className="w-3 h-3" />
                </button>
              </span>
            )}
            <span className="tabular-nums">{loading ? 'Loading…' : `${pageInfo.count} total`}</span>
          </div>
        </div>

        <div className="table-scroll">
          <table className="data-table">
            <thead>
              <tr>
                <th>Customer</th>
                <th>Contact</th>
                <th className="hidden lg:table-cell">Notes</th>
                <th className="hidden md:table-cell">Added</th>
                <th className="text-right">Action</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                Array.from({ length: 5 }).map((_, i) => (
                  <tr key={i} className="animate-pulse">
                    <td><div className="h-4 w-36 bg-slate-200 rounded" /></td>
                    <td><div className="h-4 w-40 bg-slate-200 rounded" /></td>
                    <td className="hidden lg:table-cell"><div className="h-4 w-28 bg-slate-200 rounded" /></td>
                    <td className="hidden md:table-cell"><div className="h-4 w-20 bg-slate-200 rounded" /></td>
                    <td><div className="h-7 w-20 bg-slate-200 rounded-lg ml-auto" /></td>
                  </tr>
                ))
              ) : customers.length === 0 ? (
                <tr>
                  <td colSpan={5} className="px-6 py-16 text-center">
                    <div className="flex flex-col items-center justify-center max-w-sm mx-auto">
                      <div className="w-12 h-12 bg-slate-100 rounded-2xl flex items-center justify-center mb-3 text-slate-400">
                        <Users className="w-6 h-6" />
                      </div>
                      <h3 className="text-sm font-bold text-slate-900">{emptyState.title}</h3>
                      <p className="text-xs text-slate-500 mt-1">{emptyState.desc}</p>
                      {!searchQuery.trim() && (
                        <button onClick={() => setIsCreateModalOpen(true)} className="button-primary mt-4">
                          <Plus className="w-3.5 h-3.5" /> Add first customer
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ) : (
                customers.map((customer) => (
                  <tr
                    key={customer.id}
                    onClick={() => setSelectedCustomerId(customer.id)}
                    className="cursor-pointer hover:bg-blue-50/40"
                  >
                    <td>
                      <div className="flex items-center gap-3">
                        <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-blue-50 to-indigo-100 border border-blue-200/70 text-blue-700 flex items-center justify-center font-bold text-xs shrink-0">
                          {customer.name?.charAt(0).toUpperCase() || 'C'}
                        </div>
                        <div className="font-semibold text-slate-900 truncate max-w-[200px]">{customer.name}</div>
                      </div>
                    </td>
                    <td>
                      <div className="space-y-0.5 text-xs text-slate-600">
                        {customer.email && (
                          <div className="flex items-center gap-1.5">
                            <Mail className="w-3 h-3 text-slate-400" />
                            <span className="truncate max-w-[200px]">{customer.email}</span>
                          </div>
                        )}
                        {customer.phone_number && (
                          <div className="flex items-center gap-1.5 tabular-nums">
                            <Phone className="w-3 h-3 text-slate-400" />
                            <span>{customer.phone_number}</span>
                          </div>
                        )}
                        {!customer.email && !customer.phone_number && (
                          <span className="text-slate-400">No contact info</span>
                        )}
                      </div>
                    </td>
                    <td className="hidden lg:table-cell text-xs text-slate-500 max-w-[220px] truncate">
                      {customer.notes || '—'}
                    </td>
                    <td className="hidden md:table-cell text-xs text-slate-500 whitespace-nowrap tabular-nums">
                      {formatShortDate(customer.created_at)}
                    </td>
                    <td className="text-right">
                      <button
                        type="button"
                        onClick={(event) => {
                          event.stopPropagation();
                          setSelectedCustomerId(customer.id);
                        }}
                        className="button-secondary"
                      >
                        Profile <ArrowRight className="w-3.5 h-3.5" />
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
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
      </div>

      {isCreateModalOpen && (
        <CreateCustomerModal
          onClose={() => setIsCreateModalOpen(false)}
          onSuccess={() => void fetchCustomers()}
        />
      )}

      {selectedCustomerId && (
        <CustomerDetailModal
          customerId={selectedCustomerId}
          onClose={() => setSelectedCustomerId(null)}
          onSuccess={() => void fetchCustomers()}
        />
      )}
    </div>
  );
}
