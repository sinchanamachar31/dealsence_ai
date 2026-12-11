import './ChartCard.css';

export default function ChartCard({
  title,
  subtitle,
  action,
  children,
  className = '',
}) {
  return (
    <section className={`chart-card ${className}`}>
      <div className="chart-card__header">
        <div className="chart-card__titles">
          <h3 className="chart-card__title">{title}</h3>
          {subtitle && <p className="chart-card__subtitle">{subtitle}</p>}
        </div>
        {action && <div className="chart-card__action">{action}</div>}
      </div>

      <div className="chart-card__body">{children}</div>
    </section>
  );
}
