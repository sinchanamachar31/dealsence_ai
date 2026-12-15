// Combined compatibility harness for the existing integrated workspace checks.
import { useCallback } from 'react';
import { fetchCreators } from './api';
import { InstagramSurface } from './InstagramApp';
import DealSensePlatform from './components/platform/DealSensePlatform';
import DealSenseWorkspace from './components/dealsense/DealSenseWorkspace';
import { Link, Navigation, parseRoute, profilePath, useNavigationState, useTheme } from './community/navigation';
import { useRequest } from './community/browsing';
import { AccountPanel, AccountProvider } from './community/accounts';
import { MonitoringPanel } from './community/monitoring';
import { Status } from './community/views';

export default function App() {
  const navigation = useNavigationState();
  const { location, go } = navigation;
  const { theme, toggleTheme } = useTheme();
  const route = parseRoute(location.pathname);
  const loadRoster = useCallback(async (signal) => (await fetchCreators('', signal)).filter((creator) => creator.is_active !== false), []);
  const roster = useRequest(loadRoster, 0, route.name === 'ai');
  function openProfile(creator) {
    const handle = typeof creator === 'string' ? creator : creator?.handle;
    if (handle) go(profilePath(handle));
  }
  return <Navigation.Provider value={navigation}><AccountProvider>
    {route.name === 'platform' ? <DealSensePlatform screen={route.screen} section={route.section}
      theme={theme} toggleTheme={toggleTheme} onOpenProfile={openProfile} />
      : route.name === 'ai' ? <main className="community-workspace-main">
        <Link to="/community">Back to Instagram</Link>
        <AccountPanel platform="core" />
        <MonitoringPanel platform="core" />
        {roster.pending ? <Status title="Loading the creator directory…" />
          : <DealSenseWorkspace creators={roster.data || []} initialSubTab={route.subTab}
            initialCreatorHandle={route.key || ''} onOpenProfile={openProfile} />}
      </main> : <InstagramSurface location={location} legacy />}
  </AccountProvider></Navigation.Provider>;
}
