import { useState } from 'react';
import { DATE_RANGES, NAV_ITEMS } from '../data/mockOverviewData';
import ChartCard from '../components/ui/ChartCard';
import Icon from '../components/ui/Icon';
import ToggleSwitch from '../components/ui/ToggleSwitch';
import ConfirmDialog from '../components/ui/ConfirmDialog';
import AdminProfileCard from '../components/settings/AdminProfileCard';
import './SettingsPage.css';

const LANDING_PAGE_OPTIONS = NAV_ITEMS.filter(
  (item) => item.id !== 'settings'
);

const NOTIFICATION_ITEMS = [
  {
    key: 'campaignActivity',
    label: 'Campaign Activity Notifications',
    description:
      'Receive alerts when campaigns launch, hit pacing thresholds, or complete.',
  },
  {
    key: 'newSellerRegistration',
    label: 'New Seller Registration Notifications',
    description:
      'Get notified when new seller storefronts register or require verification.',
  },
  {
    key: 'newCreatorRegistration',
    label: 'New Creator Registration Notifications',
    description:
      'Stay updated when new creators join or reach verification milestones.',
  },
  {
    key: 'matchingActivity',
    label: 'Matching Activity Notifications',
    description:
      'Receive updates on high-fit match batches and creator acceptance rates.',
  },
  {
    key: 'reportGeneration',
    label: 'Report Generation Notifications',
    description:
      'Show alerts when scheduled or manual CSV/PDF exports finish generating.',
  },
];

export default function SettingsPage({
  settings,
  onUpdateSettings,
  onResetDemoData,
}) {
  const [isResetDialogOpen, setIsResetDialogOpen] = useState(false);
  const [statusMessage, setStatusMessage] = useState('');

  const handleProfileSave = (nextProfile) => {
    onUpdateSettings({
      ...settings,
      profile: nextProfile,
    });
    setStatusMessage('Admin profile saved.');
  };

  const handleGeneralChange = (field, value) => {
    onUpdateSettings({
      ...settings,
      general: {
        ...settings.general,
        [field]: value,
      },
    });
    setStatusMessage('General dashboard preference updated.');
  };

  const handleNotificationToggle = (key, nextValue) => {
    onUpdateSettings({
      ...settings,
      notifications: {
        ...settings.notifications,
        [key]: nextValue,
      },
    });
  };

  const handleThemeChange = (theme) => {
    onUpdateSettings({
      ...settings,
      appearance: {
        ...settings.appearance,
        theme,
      },
    });
    setStatusMessage(
      `Switched appearance to ${theme === 'dark' ? 'Dark' : 'Light'} theme.`
    );
  };

  const handleConfirmReset = () => {
    onResetDemoData();
    setIsResetDialogOpen(false);
    setStatusMessage(
      'Demo preferences have been reset to factory defaults. Source datasets remain unchanged.'
    );
  };

  return (
    <div className="settings-page">
      <div className="settings-page__header">
        <div>
          <h2 className="settings-page__heading">Settings</h2>
          <p className="settings-page__subheading">
            Configure your admin profile, dashboard preferences, notifications,
            and appearance. Changes persist locally in your browser.
          </p>
        </div>

        {statusMessage && (
          <div className="settings-page__toast" role="status">
            <span>{statusMessage}</span>
            <button
              type="button"
              className="settings-page__toast-close"
              onClick={() => setStatusMessage('')}
              aria-label="Dismiss status message"
            >
              &times;
            </button>
          </div>
        )}
      </div>

      <AdminProfileCard
        profile={settings.profile}
        onSave={handleProfileSave}
      />

      <div className="settings-page__two-col">
        <ChartCard
          title="General Settings"
          subtitle="Dashboard display defaults and layout density"
        >
          <div className="settings-general">
            <label className="settings-field">
              <span className="settings-field__label">Default Date Range</span>
              <span className="settings-field__hint">
                Preferred reporting window applied when loading analytics views
              </span>
              <select
                className="settings-field__select"
                value={settings.general.defaultDateRange}
                onChange={(event) =>
                  handleGeneralChange('defaultDateRange', event.target.value)
                }
              >
                {DATE_RANGES.map((range) => (
                  <option key={range.id} value={range.id}>
                    {range.label} ({range.shortLabel})
                  </option>
                ))}
              </select>
            </label>

            <label className="settings-field">
              <span className="settings-field__label">
                Default Landing Page
              </span>
              <span className="settings-field__hint">
                Initial workspace section shown when opening the dashboard
              </span>
              <select
                className="settings-field__select"
                value={settings.general.defaultLandingPage}
                onChange={(event) =>
                  handleGeneralChange('defaultLandingPage', event.target.value)
                }
              >
                {LANDING_PAGE_OPTIONS.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.label}
                  </option>
                ))}
              </select>
            </label>

            <div className="settings-field">
              <span className="settings-field__label">
                Layout Density Preference
              </span>
              <span className="settings-field__hint">
                Adjust spacing across cards and panels
              </span>
              <div
                className="density-toggle"
                role="group"
                aria-label="Layout density preference"
              >
                {['comfortable', 'compact'].map((density) => {
                  const isActive = settings.general.layoutDensity === density;
                  return (
                    <button
                      key={density}
                      type="button"
                      className={`density-toggle__btn ${
                        isActive ? 'density-toggle__btn--active' : ''
                      }`}
                      onClick={() =>
                        handleGeneralChange('layoutDensity', density)
                      }
                      aria-pressed={isActive}
                    >
                      {density === 'comfortable' ? 'Comfortable' : 'Compact'}
                    </button>
                  );
                })}
              </div>
            </div>
          </div>
        </ChartCard>

        <ChartCard
          title="Appearance"
          subtitle="Choose how DealSense Analytics looks on your device"
        >
          <div className="theme-picker" role="radiogroup" aria-label="Theme">
            <button
              type="button"
              role="radio"
              aria-checked={settings.appearance.theme === 'light'}
              className={`theme-card ${
                settings.appearance.theme === 'light'
                  ? 'theme-card--active'
                  : ''
              }`}
              onClick={() => handleThemeChange('light')}
            >
              <div className="theme-card__preview theme-card__preview--light">
                <span className="theme-card__bar" />
                <span className="theme-card__block" />
              </div>
              <div className="theme-card__meta">
                <span className="theme-card__title">
                  <Icon name="sun" size={16} />
                  <span>Light Theme</span>
                </span>
                <span className="theme-card__desc">
                  Crisp daylight surfaces with navy &amp; blue accents
                </span>
              </div>
            </button>

            <button
              type="button"
              role="radio"
              aria-checked={settings.appearance.theme === 'dark'}
              className={`theme-card ${
                settings.appearance.theme === 'dark' ? 'theme-card--active' : ''
              }`}
              onClick={() => handleThemeChange('dark')}
            >
              <div className="theme-card__preview theme-card__preview--dark">
                <span className="theme-card__bar" />
                <span className="theme-card__block" />
              </div>
              <div className="theme-card__meta">
                <span className="theme-card__title">
                  <Icon name="moon" size={16} />
                  <span>Dark Theme</span>
                </span>
                <span className="theme-card__desc">
                  Low-glare slate surfaces for extended monitoring
                </span>
              </div>
            </button>
          </div>
        </ChartCard>
      </div>

      <ChartCard
        title="Notification Preferences"
        subtitle="Control which platform activity alerts appear in your admin console"
      >
        <div className="settings-notifications">
          {NOTIFICATION_ITEMS.map((item) => (
            <ToggleSwitch
              key={item.key}
              id={`notif-${item.key}`}
              label={item.label}
              description={item.description}
              checked={Boolean(settings.notifications[item.key])}
              onChange={(val) => handleNotificationToggle(item.key, val)}
            />
          ))}
        </div>
      </ChartCard>

      <div className="settings-page__two-col">
        <ChartCard
          title="Data Management"
          subtitle="Standalone environment status and local demo reset"
        >
          <div className="settings-info-box">
            <div className="settings-info-box__header">
              <span className="settings-info-box__icon">
                <Icon name="database" size={18} />
              </span>
              <div>
                <h4 className="settings-info-box__title">
                  Simulated Dataset Mode
                </h4>
                <p className="settings-info-box__text">
                  This dashboard runs entirely standalone using local simulated
                  datasets with no connection to external backends, databases, or
                  APIs.
                </p>
              </div>
            </div>

            <div className="settings-info-box__footer">
              <p className="settings-info-box__note">
                Resetting demo data clears saved local browser preferences and
                restores defaults without altering source files or datasets.
              </p>
              <button
                type="button"
                className="settings-danger-btn"
                onClick={() => setIsResetDialogOpen(true)}
              >
                Reset Demo Data
              </button>
            </div>
          </div>
        </ChartCard>

        <ChartCard
          title="Security Information"
          subtitle="Access role context and future integration plan"
        >
          <div className="settings-info-box">
            <div className="settings-info-box__header">
              <span className="settings-info-box__icon settings-info-box__icon--navy">
                <Icon name="shield" size={18} />
              </span>
              <div>
                <div className="settings-security__title-row">
                  <h4 className="settings-info-box__title">
                    Access &amp; Authorization
                  </h4>
                  <span className="settings-role-badge">
                    Admin &middot; {settings.profile.role}
                  </span>
                </div>
                <p className="settings-info-box__text">
                  Real user authentication, session validation, and backend
                  role-based authorization will be connected during future
                  DealSense AI platform integration.
                </p>
              </div>
            </div>

            <p className="settings-security__disclaimer">
              Note: Frontend preferences are stored locally in{' '}
              <code>localStorage</code> for display customization only and do
              not enforce server-side access control.
            </p>
          </div>
        </ChartCard>
      </div>

      <ConfirmDialog
        isOpen={isResetDialogOpen}
        title="Reset Demo Data?"
        message="This will restore your admin profile, general preferences, notification toggles, and theme to their default values in localStorage. Project files and simulated source datasets will not be modified."
        confirmLabel="Yes, Reset Preferences"
        cancelLabel="Cancel"
        tone="danger"
        onConfirm={handleConfirmReset}
        onCancel={() => setIsResetDialogOpen(false)}
      />
    </div>
  );
}
