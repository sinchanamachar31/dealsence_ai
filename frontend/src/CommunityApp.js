import { useCallback, useEffect, useRef } from 'react';
import './App.css';
import { fetchCreators, fetchSpotlight } from './api';
import DealSenseWorkspace from './components/dealsense/DealSenseWorkspace';
import { Link, Navigation, parseRoute, profilePath, useNavigationState, useTheme } from './community/navigation';
import { useRequest } from './community/browsing';
import { Icon } from './community/media';
import { AccountPanel, AccountProvider } from './community/accounts';
import { MonitoringPanel } from './community/monitoring';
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

function Brand({ compact = false, socialName = 'DealSense Community' }) {
  return <Link to="/" className={'community-brand' + (compact ? ' compact' : '')} aria-label="DealSense Community home">
    <span className="community-mark" aria-hidden="true"><svg viewBox="0 0 28 28" width="28" height="28" fill="none">
      <path d="M5.5 7.5h9a6.5 6.5 0 0 1 0 13h-9V7.5Z" stroke="currentColor" strokeWidth="1.75" />
      <path d="M9.5 11h5a3 3 0 0 1 0 6h-5v-6Z" fill="currentColor" />
      <circle cx="22" cy="6" r="2" fill="#f39371" />
    </svg></span>
    <span className="community-brand-text"><strong>{socialName}</strong><small>{compact ? 'Simulation' : 'Simulated Instagram'}</small></span>
  </Link>;
}

function NavigationLinks({ pathname, mobile = false }) {
  return <nav className={mobile ? 'community-mobile-nav' : 'community-nav'} aria-label={mobile ? 'Mobile primary' : 'Primary'}>
    {destinations.map(({ label, to, icon }) => {
      const current = (to === '/reels' && pathname.startsWith('/reels/')) ||
        (to === '/profile' && pathname.startsWith('/creator/')) || pathname === to;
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

function Shell({ children, pathname, theme, toggleTheme, main, dealSenseUrl, socialName }) {
  return <div className="community-app">
    <a className="community-skip" href="#main-content">Skip to content</a>
    <header className="community-mobile-header"><Brand compact socialName={socialName} />
      <div>{dealSenseUrl ? <a href={dealSenseUrl} aria-label="DealSense AI" className="community-icon-button"><Icon name="spark" /></a>
        : <Link to="/ai" aria-label="DealSense AI" className="community-icon-button"><Icon name="spark" /></Link>}
        <a href="/studio">Studio</a>
        <ThemeControl theme={theme} toggleTheme={toggleTheme} mobile /></div>
    </header>
    <aside className="community-sidebar" aria-label="Community navigation">
      <Brand socialName={socialName} /><span className="community-sim-label">Simulation</span>
      <NavigationLinks pathname={pathname} />
      <a className="community-nav-link" href="/studio" aria-label="Match Studio"><Icon name="spark" /><span>Match Studio</span></a>
      <div className="community-sidebar-bottom">
        {dealSenseUrl ? <a href={dealSenseUrl} className="community-nav-link community-ai-link" aria-label="DealSense AI">
          <Icon name="spark" /><span>DealSense AI</span>
        </a> : <Link to="/ai" className="community-nav-link community-ai-link" aria-label="DealSense AI">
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

function App({ mode = 'community', dealSenseUrl, socialName }) {
  const navigation = useNavigationState();
  const { location, go } = navigation;
  const { theme, toggleTheme } = useTheme();
  const loadRoster = useCallback(async (signal) => fetchCreators('', signal), []);
  const loadSpotlight = useCallback(async (signal) => (await fetchSpotlight(signal)).filter((creator) => creator.is_active !== false), []);
  const roster = useRequest(loadRoster);
  const spotlight = useRequest(loadSpotlight);
  const route = parseRoute(location.pathname);
  const underlying = route.name === 'post' && location.state?.under;
  const page = underlying ? parseRoute(underlying) : route;
  const path = underlying || location.pathname;
  const main = useRef(null);
  useEffect(() => {
    main.current?.focus({ preventScroll: true });
  }, [path]);
  const socialPages = {
    home: <Home roster={roster} spotlight={spotlight} />,
    search: <Search />,
    explore: <Explore roster={roster} />,
    reels: <Reels slug={page.key} />,
    creator: <CreatorProfile handle={page.key} />,
    guest: <GuestProfile roster={roster} />,
    post: <PostViewer slug={page.key} overlay={false} />,
    missing: <Status title="Page not found" text="Use the navigation to continue browsing." />,
  };
  if (mode === 'dealsense') {
    return <Navigation.Provider value={navigation}><AccountProvider>
      <div className="community-workspace">
        <header className="community-workspace-header"><Brand socialName="DealSense AI" /><span>DealSense AI</span></header>
        <main ref={main} tabIndex={-1} className="community-workspace-main">
          {new URLSearchParams(window.location.search).get('connected') === '1'
            && <p role="status" className="community-account-panel">Instagram account connected successfully.</p>}
          <AccountPanel platform="core" />
          <MonitoringPanel platform="core" />
          {roster.pending ? <Status title="Loading the creator directory…" />
            : <DealSenseWorkspace creators={roster.data || []} initialSubTab={page.subTab}
              initialCreatorHandle={page.key || ''} onOpenProfile={(creator) => {
                const handle = typeof creator === 'string' ? creator : creator?.handle;
                if (handle) go(profilePath(handle));
              }} />}
        </main>
      </div>
    </AccountProvider></Navigation.Provider>;
  }

  if (dealSenseUrl && page.name === 'ai') {
    window.location.assign(dealSenseUrl);
    return <Status title="Opening DealSense AI…" />;
  }

  return <Navigation.Provider value={navigation}><AccountProvider>
    {page.name === 'ai' ? <div className="community-workspace">
      <header className="community-workspace-header"><Brand /><a href="/studio">Match Studio</a><Link to="/">Back to community</Link></header>
      <main ref={main} tabIndex={-1} className="community-workspace-main">
        <AccountPanel platform="core" />
        <MonitoringPanel platform="core" />
        {roster.pending ? <Status title="Loading the creator directory…" />
          : <DealSenseWorkspace creators={roster.data || []} initialSubTab={page.subTab}
            initialCreatorHandle={page.key || ''} onOpenProfile={(creator) => {
              const handle = typeof creator === 'string' ? creator : creator?.handle;
              if (handle) go(profilePath(handle));
            }} />}
      </main>
    </div> : <Shell pathname={path} theme={theme} toggleTheme={toggleTheme} main={main}
      dealSenseUrl={dealSenseUrl} socialName={socialName}>{socialPages[page.name]}</Shell>}
    {underlying && <PostViewer key={route.key} slug={route.key} overlay />}
  </AccountProvider></Navigation.Provider>;
}

export default App;
