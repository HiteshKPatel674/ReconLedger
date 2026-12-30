import { Info } from 'lucide-react';

export default function DemoModeNotice({ title = 'Demo Mode', message, compact = false, children }) {
  const body = children || message;
  return (
    <aside
      role="note"
      className={`demo-mode-notice ${compact ? 'demo-mode-notice-compact' : ''}`}
    >
      <span className="demo-mode-pill">
        <Info size={12} aria-hidden="true" />
        {title}
      </span>
      {body && <div className="min-w-0 flex-1 text-[#b8c4e0]">{body}</div>}
    </aside>
  );
}
