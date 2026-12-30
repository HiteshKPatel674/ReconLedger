import { Sparkles } from 'lucide-react';

export default function AIInsightPanel({ title = 'AI explanation', children, sourceLabel = 'Reconciliation signals' }) {
  if (!children) return null;
  return (
    <section className="ai-insight-panel" aria-label={title}>
      <div className="ai-insight-mark"><Sparkles size={16} aria-hidden="true" /></div>
      <div className="ai-insight-content"><div className="ai-insight-heading"><h3>{title}</h3><span>{sourceLabel}</span></div><div className="ai-insight-body">{children}</div></div>
    </section>
  );
}
