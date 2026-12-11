import { DATE_RANGES } from '../../data/mockOverviewData';
import Icon from '../ui/Icon';
import './DateRangeFilter.css';

export default function DateRangeFilter({ value, onChange }) {
  return (
    <div className="date-filter" role="group" aria-label="Select date range">
      <span className="date-filter__icon">
        <Icon name="calendar" size={15} />
      </span>
      <div className="date-filter__options">
        {DATE_RANGES.map((range) => {
          const isActive = range.id === value;
          return (
            <button
              key={range.id}
              type="button"
              className={`date-filter__btn ${
                isActive ? 'date-filter__btn--active' : ''
              }`}
              onClick={() => onChange(range.id)}
              aria-pressed={isActive}
              title={range.label}
            >
              <span className="date-filter__label-full">{range.label}</span>
              <span className="date-filter__label-short">
                {range.shortLabel}
              </span>
            </button>
          );
        })}
      </div>
    </div>
  );
}
