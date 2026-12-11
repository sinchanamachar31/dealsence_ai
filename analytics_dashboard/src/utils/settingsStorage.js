export const SETTINGS_STORAGE_KEY = 'dealsense_analytics_settings_v1';
export const REPORT_HISTORY_STORAGE_KEY = 'dealsense_analytics_report_history_v1';
export const ADMIN_ALERTS_STORAGE_KEY = 'dealsense_analytics_admin_alerts_state_v1';
export const ASSISTANT_HISTORY_STORAGE_KEY =
  'dealsense_analytics_assistant_history_v1';

export const AVATAR_GRADIENTS = [
  { id: 'navy-blue', label: 'Navy Blue', gradient: 'linear-gradient(135deg, #0f294a 0%, #2563eb 100%)' },
  { id: 'royal-indigo', label: 'Indigo', gradient: 'linear-gradient(135deg, #1e3a8a 0%, #4f46e5 100%)' },
  { id: 'ocean-teal', label: 'Ocean Teal', gradient: 'linear-gradient(135deg, #0f172a 0%, #0284c7 100%)' },
  { id: 'emerald-slate', label: 'Emerald', gradient: 'linear-gradient(135deg, #064e3b 0%, #059669 100%)' },
];

export const DEFAULT_SETTINGS = {
  profile: {
    name: 'Alex Morgan',
    email: 'alex.morgan@dealsense.example',
    role: 'Platform Admin',
    avatarTheme: 'navy-blue',
  },
  general: {
    defaultDateRange: '30d',
    defaultLandingPage: 'overview',
    layoutDensity: 'comfortable',
  },
  notifications: {
    campaignActivity: true,
    newSellerRegistration: true,
    newCreatorRegistration: true,
    matchingActivity: true,
    reportGeneration: false,
  },
  appearance: {
    theme: 'light',
  },
};

export function cloneDefaultSettings() {
  return JSON.parse(JSON.stringify(DEFAULT_SETTINGS));
}

export function loadSettings(storage = getBrowserStorage()) {
  const defaults = cloneDefaultSettings();
  if (!storage) {
    return defaults;
  }

  try {
    const raw = storage.getItem(SETTINGS_STORAGE_KEY);
    if (!raw) {
      return defaults;
    }
    const parsed = JSON.parse(raw);
    return {
      profile: { ...defaults.profile, ...(parsed.profile || {}) },
      general: { ...defaults.general, ...(parsed.general || {}) },
      notifications: {
        ...defaults.notifications,
        ...(parsed.notifications || {}),
      },
      appearance: { ...defaults.appearance, ...(parsed.appearance || {}) },
    };
  } catch {
    return defaults;
  }
}

export function saveSettings(settings, storage = getBrowserStorage()) {
  if (!storage) {
    return false;
  }

  try {
    storage.setItem(SETTINGS_STORAGE_KEY, JSON.stringify(settings));
    return true;
  } catch {
    return false;
  }
}

export function resetSettingsStorage(storage = getBrowserStorage()) {
  const defaults = cloneDefaultSettings();
  if (storage) {
    try {
      storage.removeItem(SETTINGS_STORAGE_KEY);
      storage.removeItem(REPORT_HISTORY_STORAGE_KEY);
      storage.removeItem(ADMIN_ALERTS_STORAGE_KEY);
      storage.removeItem(ASSISTANT_HISTORY_STORAGE_KEY);
      storage.setItem(SETTINGS_STORAGE_KEY, JSON.stringify(defaults));
    } catch {
      // Ignore storage errors in restricted environments
    }
  }
  return defaults;
}

export function loadReportHistory(
  fallbackHistory = [],
  storage = getBrowserStorage()
) {
  if (!storage) {
    return fallbackHistory;
  }

  try {
    const raw = storage.getItem(REPORT_HISTORY_STORAGE_KEY);
    if (!raw) {
      return fallbackHistory;
    }
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : fallbackHistory;
  } catch {
    return fallbackHistory;
  }
}

export function saveReportHistory(history, storage = getBrowserStorage()) {
  if (!storage) {
    return false;
  }

  try {
    storage.setItem(REPORT_HISTORY_STORAGE_KEY, JSON.stringify(history));
    return true;
  } catch {
    return false;
  }
}

export function applyDocumentPreferences(settings) {
  if (typeof document === 'undefined') {
    return;
  }
  const theme = settings?.appearance?.theme === 'dark' ? 'dark' : 'light';
  const density =
    settings?.general?.layoutDensity === 'compact' ? 'compact' : 'comfortable';

  document.documentElement.setAttribute('data-theme', theme);
  document.documentElement.setAttribute('data-density', density);
}

export function getInitials(name) {
  const parts = String(name || '')
    .trim()
    .split(/\s+/)
    .filter(Boolean);
  if (parts.length === 0) {
    return 'AD';
  }
  if (parts.length === 1) {
    return parts[0].slice(0, 2).toUpperCase();
  }
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
}

export function getAvatarGradient(avatarThemeId) {
  const found = AVATAR_GRADIENTS.find((item) => item.id === avatarThemeId);
  return found ? found.gradient : AVATAR_GRADIENTS[0].gradient;
}

function getBrowserStorage() {
  try {
    return typeof window !== 'undefined' ? window.localStorage : null;
  } catch {
    return null;
  }
}
