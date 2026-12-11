import './ToggleSwitch.css';

export default function ToggleSwitch({
  id,
  label,
  description,
  checked,
  onChange,
}) {
  return (
    <div className="toggle-row">
      <div className="toggle-row__info">
        <label htmlFor={id} className="toggle-row__label">
          {label}
        </label>
        {description && <p className="toggle-row__desc">{description}</p>}
      </div>

      <button
        id={id}
        type="button"
        role="switch"
        aria-checked={checked}
        className={`toggle-switch ${checked ? 'toggle-switch--on' : ''}`}
        onClick={() => onChange(!checked)}
      >
        <span className="toggle-switch__thumb" aria-hidden="true" />
      </button>
    </div>
  );
}
