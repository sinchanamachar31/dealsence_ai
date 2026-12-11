import { NAV_ITEMS } from '../../data/mockOverviewData';
import Icon from '../ui/Icon';
import './Sidebar.css';

export default function Sidebar({ activeItem, onSelectItem, isOpen, onClose }) {
  const handleSelect = (id) => {
    onSelectItem(id);
    onClose();
  };

  return (
    <aside
      id="dashboard-sidebar"
      className={`sidebar ${isOpen ? 'sidebar--open' : ''}`}
      aria-label="Primary navigation"
    >
      <div className="sidebar__header">
        <div className="sidebar__brand">
          <span className="sidebar__logo" aria-hidden="true">
            DS
          </span>
          <div className="sidebar__brand-text">
            <span className="sidebar__title">DealSense</span>
            <span className="sidebar__subtitle">Analytics Admin</span>
          </div>
        </div>

        <button
          type="button"
          className="sidebar__close-btn"
          onClick={onClose}
          aria-label="Close navigation menu"
        >
          <Icon name="close" size={18} />
        </button>
      </div>

      <nav className="sidebar__nav">
        <p className="sidebar__section-label">Analytics</p>
        <ul className="sidebar__list">
          {NAV_ITEMS.slice(0, 6).map((item) => {
            const isActive = item.id === activeItem;
            return (
              <li key={item.id}>
                <button
                  type="button"
                  className={`sidebar__link ${isActive ? 'sidebar__link--active' : ''}`}
                  onClick={() => handleSelect(item.id)}
                  aria-current={isActive ? 'page' : undefined}
                >
                  <span className="sidebar__link-icon">
                    <Icon name={item.icon} size={18} />
                  </span>
                  <span>{item.label}</span>
                </button>
              </li>
            );
          })}
        </ul>

        <p className="sidebar__section-label sidebar__section-label--spaced">
          Administration
        </p>
        <ul className="sidebar__list">
          {NAV_ITEMS.slice(6).map((item) => {
            const isActive = item.id === activeItem;
            return (
              <li key={item.id}>
                <button
                  type="button"
                  className={`sidebar__link ${isActive ? 'sidebar__link--active' : ''}`}
                  onClick={() => handleSelect(item.id)}
                  aria-current={isActive ? 'page' : undefined}
                >
                  <span className="sidebar__link-icon">
                    <Icon name={item.icon} size={18} />
                  </span>
                  <span>{item.label}</span>
                </button>
              </li>
            );
          })}
        </ul>
      </nav>

      <div className="sidebar__footer">
        <div className="sidebar__workspace-card">
          <span className="sidebar__status-dot" aria-hidden="true" />
          <div className="sidebar__workspace-meta">
            <span className="sidebar__workspace-name">Production Insights</span>
            <span className="sidebar__version">Mock Environment &middot; v1.0</span>
          </div>
        </div>
      </div>
    </aside>
  );
}
