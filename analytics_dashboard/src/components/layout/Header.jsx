import { useEffect, useMemo, useRef, useState } from 'react';
import { MOCK_NOTIFICATIONS } from '../../data/mockOverviewData';
import { getAvatarGradient, getInitials } from '../../utils/settingsStorage';
import Icon from '../ui/Icon';
import './Header.css';

export default function Header({
  title,
  searchQuery,
  onSearchChange,
  showSearch = true,
  onMenuToggle,
  isSidebarOpen,
  adminProfile,
  notificationPrefs,
  onProfileClick,
}) {
  const profile = adminProfile || {
    name: 'Alex Morgan',
    role: 'Platform Admin',
    avatarTheme: 'navy-blue',
  };
  const initials = getInitials(profile.name);
  const avatarBackground = getAvatarGradient(profile.avatarTheme);

  const [notifications, setNotifications] = useState(MOCK_NOTIFICATIONS);
  const [isNotifOpen, setIsNotifOpen] = useState(false);
  const notifRef = useRef(null);

  const visibleNotifications = useMemo(() => {
    if (!notificationPrefs) {
      return notifications;
    }
    return notifications.filter(
      (item) => !item.category || notificationPrefs[item.category] !== false
    );
  }, [notifications, notificationPrefs]);

  const unreadCount = visibleNotifications.filter((item) => item.unread).length;

  useEffect(() => {
    if (!isNotifOpen) {
      return undefined;
    }

    const handleClickOutside = (event) => {
      if (notifRef.current && !notifRef.current.contains(event.target)) {
        setIsNotifOpen(false);
      }
    };

    const handleEscape = (event) => {
      if (event.key === 'Escape') {
        setIsNotifOpen(false);
      }
    };

    document.addEventListener('mousedown', handleClickOutside);
    window.addEventListener('keydown', handleEscape);

    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
      window.removeEventListener('keydown', handleEscape);
    };
  }, [isNotifOpen]);

  const markAllRead = () => {
    setNotifications((prev) => prev.map((item) => ({ ...item, unread: false })));
  };

  return (
    <header className="dashboard-header">
      <div className="dashboard-header__left">
        <button
          type="button"
          className="dashboard-header__menu-btn"
          onClick={onMenuToggle}
          aria-label="Open navigation menu"
          aria-expanded={isSidebarOpen}
          aria-controls="dashboard-sidebar"
        >
          <Icon name="menu" size={18} />
        </button>

        <div className="dashboard-header__title-group">
          <h1 className="dashboard-header__title">{title}</h1>
          <span className="dashboard-header__subtitle">
            DealSense Admin Console
          </span>
        </div>
      </div>

      <div className="dashboard-header__actions">
        {showSearch && (
          <label
            className="header-search"
            aria-label="Search dashboard activity"
          >
            <span className="header-search__icon">
              <Icon name="search" size={16} />
            </span>
            <input
              type="search"
              className="header-search__input"
              placeholder="Search recent platform activity..."
              value={searchQuery}
              onChange={(event) => onSearchChange(event.target.value)}
            />
            {searchQuery && (
              <button
                type="button"
                className="header-search__clear"
                onClick={() => onSearchChange('')}
                aria-label="Clear search"
              >
                <Icon name="close" size={14} />
              </button>
            )}
          </label>
        )}

        <div className="header-notif" ref={notifRef}>
          <button
            type="button"
            className="header-icon-btn"
            onClick={() => setIsNotifOpen((prev) => !prev)}
            aria-label={`Notifications${unreadCount > 0 ? `, ${unreadCount} unread` : ''}`}
            aria-expanded={isNotifOpen}
          >
            <Icon name="bell" size={18} />
            {unreadCount > 0 && (
              <span className="header-notif__badge" aria-hidden="true">
                {unreadCount}
              </span>
            )}
          </button>

          {isNotifOpen && (
            <div
              className="header-notif__popover"
              role="dialog"
              aria-label="Recent notifications"
            >
              <div className="header-notif__popover-header">
                <span className="header-notif__popover-title">
                  Notifications
                </span>
                {unreadCount > 0 && (
                  <button
                    type="button"
                    className="header-notif__mark-read"
                    onClick={markAllRead}
                  >
                    Mark all read
                  </button>
                )}
              </div>

              {visibleNotifications.length === 0 ? (
                <p className="header-notif__empty">
                  All notification categories are turned off in Settings.
                </p>
              ) : (
                <ul className="header-notif__list">
                  {visibleNotifications.map((item) => (
                    <li
                      key={item.id}
                      className={`header-notif__item ${
                        item.unread ? 'header-notif__item--unread' : ''
                      }`}
                    >
                      <span className="header-notif__item-title">
                        {item.title}
                      </span>
                      <span className="header-notif__item-time">
                        {item.time}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </div>

        <button
          type="button"
          className="header-profile"
          onClick={onProfileClick}
          aria-label="Open admin profile in Settings"
          title="Admin settings"
        >
          <span
            className="header-profile__avatar"
            style={{ background: avatarBackground }}
            aria-hidden="true"
          >
            {initials}
          </span>
          <div className="header-profile__info">
            <span className="header-profile__name">{profile.name}</span>
            <span className="header-profile__role">{profile.role}</span>
          </div>
          <span className="header-profile__chevron" aria-hidden="true">
            <Icon name="chevronDown" size={15} />
          </span>
        </button>
      </div>
    </header>
  );
}
