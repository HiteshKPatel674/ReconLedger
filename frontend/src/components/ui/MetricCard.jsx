import { motion } from 'framer-motion';
import { formatINR, parseMoney, splitINR } from '../../utils/payments';

export default function MetricCard({
  title,
  value,
  subtitle = null,
  icon: Icon,
  tone = 'blue',
  formatCurrency = false,
  highlight = false,
}) {
  const split = formatCurrency ? splitINR(value) : null;
  const countText = !formatCurrency
    ? (Number.isFinite(Number(value)) ? new Intl.NumberFormat('en-IN').format(parseMoney(value)) : (value ?? 0))
    : null;

  return (
    <motion.article
      whileHover={{ y: -3 }}
      transition={{ duration: 0.18, ease: [0.22, 1, 0.36, 1] }}
      className={`metric-card metric-card-${tone} ${highlight ? 'metric-card-highlight' : ''}`}
      title={formatCurrency ? formatINR(value) : undefined}
    >
      <div className="metric-card-top">
        <span className="metric-label">{title}</span>
        {Icon && (
          <span className="metric-icon">
            <Icon size={16} strokeWidth={1.9} aria-hidden="true" />
          </span>
        )}
      </div>
      <div className="metric-value tabular-nums">
        {split ? (
          <>
            <span>{split.whole}</span>
            <span className="metric-value-fraction">{split.fraction}</span>
          </>
        ) : (
          countText
        )}
      </div>
      {subtitle && <div className="metric-subtitle">{subtitle}</div>}
    </motion.article>
  );
}
