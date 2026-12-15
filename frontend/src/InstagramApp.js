import { useCallback, useEffect, useRef } from 'react';
import './App.css';
import { fetchCreators, fetchSpotlight } from './api';
import { isAuthorizationPath, platformDestination } from './platformMode';
import { InstagramAuthorization } from './community/InstagramAuthorization';
import { Link, Navigation, parseRoute, useNavigationState, useTheme } from './community/navigation';
import { useRequest } from './community/browsing';
import { Icon } from './community/media';
import { AccountProvider } from './community/accounts';
import { CreatorProfile, Explore, GuestProfile, Home, PostViewer, Reels, Search, Status } from './community/views';

const destinations = [
  { label: 'Home', to: '/', icon: 'home' },
  { label: 'Search', to: '/search', icon: 'search' },
  { label: 'Explore', to: '/explore', icon: 'explore' },
  { label: 'Reels', to: '/reels', icon: 'reels' },
  { label: 'Profile', to: '/profile', icon: 'profile' },
];
const deferred = [
  { label: 'Messages', icon: 'message' }, { label: 'Notifications', icon: 'heart' },
  { label: 'Create', icon: 'create' }, { label: 'Saved', icon: 'bookmark' },
];

function Brand() {
  const logo = (process.env.PUBLIC_URL || '') + '/instagram.png';
  return <Link to="/" className="community-brand instagram-brand" aria-label="Instagram home">
    <img className="instagram-wordmark" src={logo} alt="Instagram" />
    <img className="instagram-mark" src={(process.env.PUBLIC_URL || '') + '/instagram.ico'} alt="" />
  </Link>;
}

function NavigationLinks({ pathname, mobile = false }) {
  return <nav className={mobile ? 'community-mobile-nav' : 'community-nav'} aria-label={mobile ? 'Mobile primary' : 'Primary'}>
    {destinations.map(({ label, to, icon }) => {
      const current = (to === '/reels' && pathname.startsWith('/reels/')) ||
        (to === '/profile' && pathname.startsWith('/creator/')) || pathname === to || (to === '/' && pathname === '/community');
      return <Link key={to} to={to} className="community-nav-link" aria-current={current ? 'page' : undefined} aria-label={label}>
        <Icon name={icon} /><span>{label}</span>
      </Link>;
    })}
    {!mobile && deferred.map(({ label, icon }) => <button key={label} type="button" disabled
      className="community-nav-link" aria-label={label + ' unavailable'} title={label + ' unavailable'}>
      <Icon name={icon} /><span>{label}</span><small>Unavailable</small>
    </button>)}
  </nav>;
}

function ThemeControl({ theme, toggleTheme, mobile = false }) {
  const label = theme === 'dark' ? 'Use light theme' : 'Use dark theme';
  return <button className={mobile ? 'community-icon-button' : 'community-nav-link'} type="button"
    aria-label={label} onClick={toggleTheme} title={label}>
    <Icon name={theme === 'dark' ? 'sun' : 'moon'} size={20} />{!mobile && <span>{label}</span>}
  </button>;
}

function Shell({ children, pathname, theme, toggleTheme, main, legacy }) {
  return <div className="community-app">
    <a className="community-skip" href="#main-content">Skip to content</a>
    <header className="community-mobile-header"><Brand />
      <div><span className="instagram-mobile-disclaimer">Fictional simulation</span>
        <ThemeControl theme={theme} toggleTheme={toggleTheme} mobile /></div>
    </header>
    <aside className="community-sidebar" aria-label="Instagram navigation">
      <Brand /><span className="community-sim-label">Fictional simulation</span>
      <NavigationLinks pathname={pathname} />
      <div className="community-sidebar-bottom">
        {legacy && <Link to="/dealsense" className="community-nav-link community-ai-link" aria-label="DealSense AI">
          <Icon name="spark" /><span>DealSense AI</span>
        </Link>}
        <details className="community-more">
          <summary className="community-nav-link" aria-label="More"><Icon name="more" /><span>More</span></summary>
          <div><ThemeControl theme={theme} toggleTheme={toggleTheme} /></div>
        </details>
      </div>
    </aside>
    <main ref={main} id="main-content" className="community-main" tabIndex={-1}>{children}</main>
    <NavigationLinks pathname={pathname} mobile />
  </div>;
}

export function InstagramSurface({ location, legacy = false }) {
  const { theme, toggleTheme } = useTheme();
  const { pathname } = location;
  const parsed = parseRoute(pathname);
  const authorization = !legacy && isAuthorizationPath(pathname);
  const external = !legacy && (parsed.name === 'platform' || parsed.name === 'ai');
  const underlying = parsed.name === 'post' && location.state?.under;
  const page = underlying ? parseRoute(underlying) : parsed;
  const main = useRef(null);
  const loadRoster = useCallback(async (signal) => (await fetchCreators('', signal)).filter((creator) => creator.is_active !== false), []);
  const loadSpotlight = useCallback(async (signal) => (await fetchSpotlight(signal)).filter((creator) => creator.is_active !== false), []);
  const roster = useRequest(loadRoster, 0, !external && ['home', 'explore', 'guest'].includes(page.name));
  const spotlight = useRequest(loadSpotlight, 0, !external && page.name === 'home');

  useEffect(() => {
    if (external) window.location.replace(platformDestination(pathname));
    else main.current?.focus({ preventScroll: true });
  }, [pathname, external]);
  if (external) return <p role="status">Opening DealSense AI…</p>;

  const socialPages = {
    home: <Home roster={roster} spotlight={spotlight} />,
    search: <Search />,
    explore: <Explore roster={roster} />,
    reels: <Reels slug={page.key} />,
    creator: <CreatorProfile handle={page.key} />,
    guest: <GuestProfile roster={roster} legacy={legacy} />,
    post: <PostViewer slug={page.key} overlay={false} />,
    missing: <Status title="Page not found" text="Use Instagram navigation to continue browsing." />,
  };
  return <>
    <Shell pathname={underlying || pathname} theme={theme} toggleTheme={toggleTheme} main={main} legacy={legacy}>
      {authorization ? <InstagramAuthorization /> : socialPages[page.name]}
    </Shell>
    {underlying && <PostViewer key={parsed.key} slug={parsed.key} overlay />}
  </>;
}

export default function InstagramApp() {
  const navigation = useNavigationState();
  return <Navigation.Provider value={navigation}><AccountProvider audience="social">
    <InstagramSurface location={navigation.location} />
  </AccountProvider></Navigation.Provider>;
}
