import { AlertCircle, Inbox, LoaderCircle } from 'lucide-react';

export function LoadingState({ label = 'Loading...' }) {
  return <div className="async-state" role="status"><LoaderCircle size={19} className="async-spinner" /><span>{label}</span></div>;
}

export function EmptyState({ title = 'Nothing here yet', description, icon: Icon = Inbox }) {
  return <div className="async-state async-state-empty"><span className="async-state-icon"><Icon size={19} /></span><strong>{title}</strong>{description && <span>{description}</span>}</div>;
}

export function ErrorState({ title = 'Something went wrong', description, onRetry }) {
  return <div className="async-state async-state-error" role="alert"><AlertCircle size={19} /><strong>{title}</strong>{description && <span>{description}</span>}{onRetry && <button className="button-secondary" onClick={onRetry}>Try again</button>}</div>;
}
