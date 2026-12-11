import { useEffect, useState } from 'react';
import { NAV_ITEMS } from './data/mockOverviewData';
import {
  applyDocumentPreferences,
  loadSettings,
  resetSettingsStorage,
  saveSettings,
} from './utils/settingsStorage';
import DashboardLayout from './components/layout/DashboardLayout';
import OverviewPage from './pages/OverviewPage';
import SellerAnalyticsPage from './pages/SellerAnalyticsPage';
import CreatorAnalyticsPage from './pages/CreatorAnalyticsPage';
import CampaignInsightsPage from './pages/CampaignInsightsPage';
import CampaignRoiPage from './pages/CampaignRoiPage';
import MatchingInsightsPage from './pages/MatchingInsightsPage';
import AssistantPage from './pages/AssistantPage';
import SmartAlertsPage from './pages/SmartAlertsPage';
import PlatformHealthPage from './pages/PlatformHealthPage';
import FraudIntelligencePage from './pages/FraudIntelligencePage';
import ReportsPage from './pages/ReportsPage';
import SettingsPage from './pages/SettingsPage';

export default function App() {
  const [settings, setSettings] = useState(() => {
    const initial = loadSettings();
    applyDocumentPreferences(initial);
    return initial;
  });

  const [activeSection, setActiveSection] = useState(() => {
    const landing = settings.general?.defaultLandingPage;
    const isValid = NAV_ITEMS.some((item) => item.id === landing);
    return isValid ? landing : 'overview';
  });

  const [searchQuery, setSearchQuery] = useState('');

  useEffect(() => {
    applyDocumentPreferences(settings);
    saveSettings(settings);
  }, [settings]);

  const handleUpdateSettings = (nextSettings) => {
    setSettings(nextSettings);
  };

  const handleResetDemoData = () => {
    const defaults = resetSettingsStorage();
    setSettings(defaults);
  };

  const activeNavItem =
    NAV_ITEMS.find((item) => item.id === activeSection) || NAV_ITEMS[0];
  const defaultDateRange = settings.general?.defaultDateRange || '30d';

  const renderSection = () => {
    switch (activeSection) {
      case 'overview':
        return (
          <OverviewPage
            searchQuery={searchQuery}
            defaultDateRange={defaultDateRange}
          />
        );
      case 'seller-analytics':
        return <SellerAnalyticsPage defaultDateRange={defaultDateRange} />;
      case 'creator-analytics':
        return <CreatorAnalyticsPage defaultDateRange={defaultDateRange} />;
      case 'campaign-insights':
        return <CampaignInsightsPage defaultDateRange={defaultDateRange} />;
      case 'campaign-roi':
        return <CampaignRoiPage defaultDateRange={defaultDateRange} />;
      case 'matching-insights':
        return <MatchingInsightsPage defaultDateRange={defaultDateRange} />;
      case 'ai-assistant':
        return <AssistantPage />;
      case 'smart-alerts':
        return <SmartAlertsPage />;
      case 'platform-health':
        return <PlatformHealthPage />;
      case 'fraud-intelligence':
        return <FraudIntelligencePage defaultDateRange={defaultDateRange} />;
      case 'reports':
        return <ReportsPage defaultDateRange={defaultDateRange} />;
      case 'settings':
        return (
          <SettingsPage
            settings={settings}
            onUpdateSettings={handleUpdateSettings}
            onResetDemoData={handleResetDemoData}
          />
        );
      default:
        return (
          <OverviewPage
            searchQuery={searchQuery}
            defaultDateRange={defaultDateRange}
          />
        );
    }
  };

  return (
    <DashboardLayout
      activeSection={activeSection}
      onSelectSection={setActiveSection}
      pageTitle={activeNavItem.label}
      searchQuery={searchQuery}
      onSearchChange={setSearchQuery}
      showSearch={activeSection === 'overview'}
      adminProfile={settings.profile}
      notificationPrefs={settings.notifications}
      onProfileClick={() => setActiveSection('settings')}
    >
      {renderSection()}
    </DashboardLayout>
  );
}
