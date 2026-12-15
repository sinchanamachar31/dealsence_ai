import { useEffect } from 'react';
import { Navigation, parseRoute, profilePath, useNavigationState, useTheme } from './community/navigation';
import { AccountProvider } from './community/accounts';
import DealSensePlatform from './components/platform/DealSensePlatform';
import { isAuthorizationPath, platformDestination } from './platformMode';

export default function DealSenseApp() {
  const navigation = useNavigationState();
  const { pathname } = navigation.location;
  const { theme, toggleTheme } = useTheme();
  const clean = pathname.replace(/\/+$/, '') || '/';
  const parsed = parseRoute(clean);
  const external = isAuthorizationPath(clean)
    ? platformDestination('/authorize')
    : ['guest', 'home', 'search', 'explore', 'reels', 'creator', 'post'].includes(parsed.name) && clean !== '/'
      ? platformDestination(clean) : null;
  const route = clean === '/' ? { screen: 'landing' }
    : parsed.name === 'ai' ? { screen: 'enterprise', section: parsed.subTab || 'recommendations', key: parsed.key }
    : parsed.name === 'platform' ? parsed : { screen: 'missing' };

  useEffect(() => {
    if (external) window.location.replace(external);
  }, [external]);
  if (external) return <p role="status">Opening Instagram…</p>;

  function openProfile(creator) {
    const handle = typeof creator === 'string' ? creator : creator?.handle;
    if (handle) window.location.assign(platformDestination(profilePath(handle)));
  }
  return <Navigation.Provider value={navigation}><AccountProvider audience="core">
    <DealSensePlatform screen={route.screen} section={route.section} theme={theme} toggleTheme={toggleTheme}
      initialCreatorHandle={route.key} onOpenProfile={openProfile} />
  </AccountProvider></Navigation.Provider>;
}
