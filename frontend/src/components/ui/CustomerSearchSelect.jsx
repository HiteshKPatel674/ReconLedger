import { useEffect, useId, useRef, useState } from 'react';
import { Check, ChevronDown, Loader2, Search, UserRound, X } from 'lucide-react';
import axiosInstance, { getApiErrorMessage } from '../../api/axios';
import { normalizePageResponse } from '../../utils/apiResponse';

export default function CustomerSearchSelect({
  value = '',
  onChange,
  onSelectCustomer,
  placeholder = 'All customers',
  ariaLabel = 'Filter by customer',
}) {
  const inputId = useId();
  const containerRef = useRef(null);
  const searchRef = useRef(null);
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const [options, setOptions] = useState([]);
  const [selectedCustomer, setSelectedCustomer] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const onSelectCustomerRef = useRef(onSelectCustomer);
  useEffect(() => {
    onSelectCustomerRef.current = onSelectCustomer;
  }, [onSelectCustomer]);

  const activeCustomer = value && selectedCustomer && String(selectedCustomer.id) === String(value)
    ? selectedCustomer
    : null;

  // Resolve initial selected customer label if only ID is present (e.g., from URL).
  useEffect(() => {
    if (!value) return;
    if (activeCustomer) return;
    let active = true;
    axiosInstance.get(`/customers/${value}/`)
      .then((res) => {
        if (!active) return;
        setSelectedCustomer(res.data);
        onSelectCustomerRef.current?.(res.data);
      })
      .catch(() => {
        if (!active) return;
        setSelectedCustomer({ id: value, name: 'Selected customer' });
      });
    return () => { active = false; };
  }, [value, activeCustomer]);

  // Debounced server-side search by name, email, or phone number.
  useEffect(() => {
    if (!open) return;
    let active = true;
    const timer = setTimeout(async () => {
      setLoading(true);
      setError('');
      try {
        const params = { ordering: 'name', page: 1 };
        if (query.trim()) params.search = query.trim();
        const res = await axiosInstance.get('/customers/', { params });
        if (!active) return;
        const normalized = normalizePageResponse(res.data);
        setOptions(normalized.results);
      } catch (err) {
        if (!active) return;
        setOptions([]);
        setError(getApiErrorMessage(err, 'Unable to search customers.'));
      } finally {
        if (active) setLoading(false);
      }
    }, 220);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [open, query]);

  useEffect(() => {
    if (open) searchRef.current?.focus();
  }, [open]);

  useEffect(() => {
    const onPointerDown = (event) => {
      if (containerRef.current && !containerRef.current.contains(event.target)) {
        setOpen(false);
      }
    };
    const onKeyDown = (event) => {
      if (event.key === 'Escape') setOpen(false);
    };
    window.addEventListener('pointerdown', onPointerDown);
    window.addEventListener('keydown', onKeyDown);
    return () => {
      window.removeEventListener('pointerdown', onPointerDown);
      window.removeEventListener('keydown', onKeyDown);
    };
  }, []);

  const handleChoose = (customer) => {
    setSelectedCustomer(customer);
    onSelectCustomer?.(customer);
    onChange(customer ? String(customer.id) : '');
    setOpen(false);
    setQuery('');
  };

  return (
    <div className="relative min-w-0" ref={containerRef}>
      <button
        type="button"
        aria-label={ariaLabel}
        aria-haspopup="listbox"
        aria-expanded={open}
        onClick={() => setOpen((prev) => !prev)}
        className={`w-full h-10 flex items-center justify-between gap-2 px-3 rounded-xl border text-left text-xs transition-all ${
          value
            ? 'border-blue-400/45 bg-blue-500/15 text-[#f5f7ff] font-semibold'
            : 'border-slate-400/20 bg-[#070c1a]/85 text-[#9aa8c2] hover:border-blue-400/40'
        }`}
      >
        <span className="flex items-center gap-2 min-w-0 truncate">
          <UserRound className={`w-3.5 h-3.5 flex-shrink-0 ${value ? 'text-blue-600' : 'text-slate-400'}`} />
          <span className="truncate">
            {value ? (activeCustomer?.name || 'Loading customer...') : placeholder}
          </span>
        </span>
        <span className="flex items-center gap-1 flex-shrink-0">
          {value && (
            <span
              role="button"
              tabIndex={0}
              aria-label="Clear customer filter"
              onClick={(event) => {
                event.stopPropagation();
                handleChoose(null);
              }}
              onKeyDown={(event) => {
                if (event.key === 'Enter' || event.key === ' ') {
                  event.preventDefault();
                  event.stopPropagation();
                  handleChoose(null);
                }
              }}
              className="p-0.5 rounded hover:bg-blue-100 text-slate-500 hover:text-slate-800"
            >
              <X className="w-3.5 h-3.5" />
            </span>
          )}
          <ChevronDown className={`w-3.5 h-3.5 text-slate-400 transition-transform ${open ? 'rotate-180' : ''}`} />
        </span>
      </button>

      {open && (
        <div
          role="listbox"
          aria-labelledby={inputId}
          className="absolute left-0 top-[calc(100%+6px)] z-50 w-full min-w-[260px] rounded-xl border border-slate-400/25 bg-[#0c1428]/95 backdrop-blur-2xl shadow-2xl shadow-black/60 overflow-hidden"
        >
          <div className="flex items-center gap-2 px-3 py-2.5 border-b border-slate-100 bg-slate-50/70">
            <Search className="w-3.5 h-3.5 text-slate-400 flex-shrink-0" />
            <input
              id={inputId}
              ref={searchRef}
              type="text"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search name, email, or phone..."
              className="w-full min-w-0 bg-transparent text-xs text-slate-800 placeholder:text-slate-400 outline-none"
            />
            {query && (
              <button
                type="button"
                onClick={() => setQuery('')}
                className="text-slate-400 hover:text-slate-700"
                aria-label="Clear search"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            )}
          </div>

          <div className="max-h-64 overflow-y-auto p-1.5 space-y-0.5">
            <button
              type="button"
              role="option"
              aria-selected={!value}
              onClick={() => handleChoose(null)}
              className={`w-full flex items-center justify-between gap-2 px-2.5 py-2 rounded-lg text-left text-xs transition-colors ${
                !value ? 'bg-blue-50 text-blue-700 font-semibold' : 'text-slate-700 hover:bg-slate-50'
              }`}
            >
              <span>All customers</span>
              {!value && <Check className="w-3.5 h-3.5" />}
            </button>

            {loading ? (
              <div className="flex items-center justify-center gap-2 py-6 text-xs text-slate-500">
                <Loader2 className="w-3.5 h-3.5 animate-spin text-blue-600" />
                Searching customers...
              </div>
            ) : error ? (
              <div className="px-3 py-4 text-center text-xs text-red-600">{error}</div>
            ) : options.length === 0 ? (
              <div className="px-3 py-5 text-center text-xs text-slate-500">
                No matching customers found.
              </div>
            ) : (
              options.map((customer) => {
                const isSelected = String(customer.id) === String(value);
                return (
                  <button
                    key={customer.id}
                    type="button"
                    role="option"
                    aria-selected={isSelected}
                    onClick={() => handleChoose(customer)}
                    className={`w-full flex items-center justify-between gap-2 px-2.5 py-2 rounded-lg text-left transition-colors ${
                      isSelected ? 'bg-blue-50 text-blue-800' : 'hover:bg-slate-50 text-slate-800'
                    }`}
                  >
                    <div className="min-w-0">
                      <div className="text-xs font-semibold truncate">{customer.name}</div>
                      <div className="text-[10px] text-slate-500 truncate mt-0.5">
                        {[customer.email, customer.phone_number].filter(Boolean).join(' · ') || 'No contact details'}
                      </div>
                    </div>
                    {isSelected && <Check className="w-3.5 h-3.5 text-blue-600 flex-shrink-0" />}
                  </button>
                );
              })
            )}
          </div>
          <div className="px-3 py-1.5 border-t border-slate-100 bg-slate-50/60 text-[10px] text-slate-400">
            Live server-side search · Merchant scoped
          </div>
        </div>
      )}
    </div>
  );
}
