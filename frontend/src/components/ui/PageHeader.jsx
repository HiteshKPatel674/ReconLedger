export default function PageHeader({ eyebrow, title, description, action, className = '' }) {
  return (
    <div className={`page-header ${className}`.trim()}>
      <div className="page-header-copy">
        {eyebrow && <div className="page-eyebrow">{eyebrow}</div>}
        <h1>{title}</h1>
        {description && <p>{description}</p>}
      </div>
      {action && <div className="page-header-action">{action}</div>}
    </div>
  );
}
