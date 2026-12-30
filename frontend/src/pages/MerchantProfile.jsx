import { useCallback, useEffect, useState } from 'react';
import { Building2, Save } from 'lucide-react';
import axiosInstance, { getApiErrorMessage } from '../api/axios';
import PageHeader from '../components/ui/PageHeader';
import { ErrorState, LoadingState } from '../components/ui/AsyncState';
import { useToast } from '../context/ToastContext';
import { merchantProfileFields, merchantProfilePayload, merchantProfileValues } from '../utils/merchantProfile';

export default function MerchantProfile() {
  const { addToast } = useToast();
  const [profile, setProfile] = useState(() => merchantProfileValues());
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  const loadProfile = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const { data } = await axiosInstance.get('/merchant/');
      setProfile(merchantProfileValues(data));
    } catch (requestError) {
      setError(getApiErrorMessage(requestError, 'Could not load the merchant profile.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { void loadProfile(); }, [loadProfile]);

  const saveProfile = async (event) => {
    event.preventDefault();
    setSaving(true);
    try {
      const { data } = await axiosInstance.patch('/merchant/', merchantProfilePayload(profile));
      setProfile(merchantProfileValues(data));
      addToast('Merchant profile saved.', 'success');
    } catch (requestError) {
      addToast(getApiErrorMessage(requestError, 'Could not save the merchant profile.'), 'error');
    } finally {
      setSaving(false);
    }
  };

  return <>
    <PageHeader eyebrow="Account" title="Merchant profile" description="Manage the business details associated with your merchant account." />
    {loading ? <LoadingState label="Loading merchant profile…" /> : error ? <ErrorState title="Merchant profile unavailable" description={error} onRetry={() => void loadProfile()} /> : <form onSubmit={saveProfile} className="surface-card p-5 sm:p-7">
      <div className="mb-5 flex items-start gap-3 border-b border-gray-100 pb-5">
        <span className="grid h-10 w-10 place-items-center rounded-xl bg-blue-50 text-blue-700"><Building2 size={19} /></span>
        <div><h2 className="text-sm font-semibold text-gray-900">Business details</h2><p className="mt-1 text-xs text-gray-500">Only fields accepted by the merchant profile API are editable here.</p></div>
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        {merchantProfileFields.map(([key, label, options]) => <label key={key} className={`form-field ${options.wide ? 'sm:col-span-2' : ''}`}>
          {label}
          {key === 'address' ? <textarea rows="3" value={profile[key]} onChange={(event) => setProfile((current) => ({ ...current, [key]: event.target.value }))} /> : <input type={options.type || 'text'} value={profile[key]} required={options.required} maxLength={options.maxLength} autoComplete={key === 'email' ? 'email' : key === 'phone_number' ? 'tel' : 'off'} onChange={(event) => setProfile((current) => ({ ...current, [key]: event.target.value }))} />}
        </label>)}
      </div>
      <div className="mt-5 flex flex-wrap items-center justify-between gap-3 border-t border-gray-100 pt-4">
        <p className="text-xs text-gray-500">Profile updates are scoped to the signed-in merchant account.</p>
        <button className="button-primary" disabled={saving}><Save size={14} />{saving ? 'Saving…' : 'Save profile'}</button>
      </div>
    </form>}
  </>;
}
