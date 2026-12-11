import Icon from './Icon';
import './StatCard.css';

export default function StatCard({
  label,
  value,
  growth,
  icon,
  subtitle,
  comparisonText,
  accent = 'blue',
}) {
  const isPositive = growth >= 0;
  const formattedGrowth = `${isPositive ? '+' : ''}${growth.toFixed(1)}%`;

  return (
    <article className="stat-card">
      <div className="stat-card__top">
        <span className="stat-card__label">{label}</span>
        <span className={`stat-card__icon stat-card__icon--${accent}`}>
          <Icon name={icon} size={18} />
        </span>
      </div>

      <div className="stat-card__value">{value}</div>

      <div className="stat-card__footer">
        <span
          className={`stat-card__trend ${
            isPositive ? 'stat-card__trend--up' : 'stat-card__trend--down'
          }`}
        >
          <Icon name={isPositive ? 'trendUp' : 'trendDown'} size={13} />
          <span>{formattedGrowth}</span>
        </span>
        <span className="stat-card__meta" title={subtitle}>
          {comparisonText || subtitle}
        </span>
      </div>

      {subtitle && <p className="stat-card__subnote">{subtitle}</p>}
    </article>
  );
}
