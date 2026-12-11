import { HEALTH_TIME_FILTERS } from '../../data/mockPlatformHealthData';
import Icon from '../ui/Icon';
import './HealthTimeFilter.css';

export default function HealthTimeFilter({ value, onChange }) {
  return (
    <div
      className="health-filter"
      role="group"
      aria-label="Select monitoring time window"
    >
      <span className="health-filter__icon">
        <Icon name="calendar" size={15} />
      </span>
      <div className="health-filter__options">
        {HEALTH_TIME_FILTERS.map((range) => {
          const isActive = range.id === value;
          return (
            <button
              key={range.id}
              type="button"
              className={`health-filter__btn ${
                isActive ? 'health-filter__btn--active' : ''
              }`}
              onClick={() => onChange(range.id)}
              aria-pressed={isActive}
              title={range.label}
            >
              <span className="health-filter__label-full">{range.label}</span>
              <span className="health-filter__label-short">
                {range.shortLabel}
              </span>
            </button>
          );
        })}
      </div>
    </div>
  );
}
