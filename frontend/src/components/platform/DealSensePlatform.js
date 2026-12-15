import { useContext, useEffect, useRef, useState } from 'react';
import { fetchCreators, resolveMediaUrl } from '../../api';
import { AccountPanel, ConnectedAccounts, useAccountResource, useAccounts } from '../../community/accounts';
import { useRequest } from '../../community/browsing';
import { Icon } from '../../community/media';
import { MonitoringPanel } from '../../community/monitoring';
import { Link, Navigation } from '../../community/navigation';
import { platformMode } from '../../platformMode';
import { AuthorizationStarter, CancelAuthorization, CreatorOnboarding, useCreatorOnboarding } from './CreatorOnboarding';
import DealSenseWorkspace from '../dealsense/DealSenseWorkspace';
import './platform.css';

const base = '/dealsense';
const creatorSections = [
  ['overview', 'Overview'], ['connected', 'Connected accounts'], ['permissions', 'Permissions and monitoring'],
  ['audience', 'Audience intelligence'], ['demand', 'Product demand'], ['opportunities', 'Opportunities'],
  ['collaborations', 'Collaborations'], ['earnings', 'Earnings'], ['settings', 'Settings'],
];
const enterpriseSections = [
  ['overview', 'Overview'], ['recommendations', 'Creator discovery'], ['trust', 'Trust Radar'],
  ['comparison', 'Creator comparison'], ['optimizer', 'Campaign optimizer'], ['performance', 'Performance intelligence'],
  ['campaigns', 'Campaigns'], ['collaborations', 'Collaborations'], ['payments', 'Payments'], ['settings', 'Settings'],
];
const workspaceSections = new Set(['recommendations', 'trust', 'comparison', 'optimizer', 'performance']);
const upcoming = {
  audience: 'Audience intelligence will use authorized activity once audience analysis is available.',
  demand: 'Product demand signals will appear after consent-based comment analysis is available.',
  opportunities: 'Creator opportunities will appear when campaign invitations are supported.',
  collaborations: 'Invitations, deliverables, and collaboration tracking are planned.',
  earnings: 'Earnings history will be available once campaign payments are supported.',
  campaigns: 'Campaign execution will be available in a future release. Use Campaign optimizer for planning.',
  payments: 'Payment processing and transaction history are planned.',
};
const loadDirectory = async (signal) => (await fetchCreators('', signal)).filter((creator) => creator.is_active !== false);

function Brand() {
  return <Link to={base} className="platform-brand"><span><Icon name="spark" size={18} /></span>DealSense AI</Link>;
}

function Header({ screen, theme, toggleTheme }) {
  const { sessions } = useAccounts();
  const role = sessions.core?.role;
  return <header className="platform-header">
    <div className="platform-header-inner">
      <Brand />
      <nav aria-label="Platform navigation">
        {screen === 'landing' && <>
          <a href="#features">Features</a>
          <a href="#workflow">How it works</a>
          <Link to={base + '/register/creator'}>For creators</Link>
          <Link to={base + '/register/enterprise'}>For brands</Link>
        </>}
        <button type="button" className="platform-theme" aria-label={theme === 'dark' ? 'Use light theme' : 'Use dark theme'} onClick={toggleTheme}>
          <Icon name={theme === 'dark' ? 'sun' : 'moon'} size={20} />
        </button>
        {role ? <AccountMenu account={sessions.core} key={sessions.core.id} />
          : <Link className="platform-button platform-small" to={base + '/login'}>Sign in</Link>}
      </nav>
    </div>
  </header>;
}

function AccountMenu({ account }) {
  const { signOut } = useAccounts();
  const { go } = useContext(Navigation);
  const { data } = useAccountResource(account.role === 'creator' && platformMode === 'core'
    ? '/api/onboarding/core' : null, 'core');
  const resolvedName = data?.linked_profile?.display_name || account.username;
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  async function logout(destination) {
    setPending(true);
    setError('');
    try {
      await signOut('core');
      go(destination, { replace: true });
    } catch (failure) {
      setError(failure.message);
    } finally {
      setPending(false);
    }
  }
  const dashboard = base + '/' + account.role;
  return <details className="platform-account-menu">
    <summary aria-label="DealSense account menu"><Icon name="profile" size={18} /> {resolvedName}</summary>
    <div className="platform-account-options">
      <p><strong>{resolvedName}</strong><br />@{account.username} · {account.role}</p>
      <Link to={dashboard}>Dashboard</Link>
      <Link to={dashboard + '/settings'}>Account settings</Link>
      {account.role === 'creator' && <Link to={dashboard + '/connected'}>Connected Instagram accounts</Link>}
      <button type="button" disabled={pending} onClick={() => logout(base + '/login')}>Switch account</button>
      <button type="button" disabled={pending} onClick={() => logout(base)}>Sign out</button>
      <Link to={base}>Back to homepage</Link>
      {error && <p role="alert">{error}</p>}
    </div>
  </details>;
}

function Landing() {
  return <>
    <section className="platform-hero">
      <div className="platform-hero-copy">
        <p className="platform-kicker">Audience-driven creator discovery</p>
        <h1>Find the right audience for every collaboration.</h1>
        <p>DealSense helps brands evaluate creator fit and gives creators control over how activity from their simulated Instagram profiles can be used.</p>
        <div className="platform-actions">
          <Link className="platform-button" to={base + '/register/creator'}>Join as a Creator</Link>
          <Link className="platform-button platform-secondary" to={base + '/register/enterprise'}>Join as a Brand</Link>
        </div>
      </div>
      <aside className="platform-preview" aria-label="Creator discovery examples">
        <div className="platform-preview-top"><Icon name="spark" size={18} /> Creator discovery</div>
        <div className="platform-preview-people">
          <div><img src={resolveMediaUrl('/static/media/avatars/creator_2_kiara_in_daylight.jpg')} alt="" /><span><strong>Kiara Sethi</strong><small>Clean skincare and beauty</small></span></div>
          <div><img src={resolveMediaUrl('/static/media/avatars/creator_1_mayaspoonful.jpg')} alt="" /><span><strong>Maya Narayanan</strong><small>Healthy food and nutrition</small></span></div>
        </div>
        <div className="platform-preview-note"><Icon name="link" size={18} /><span>Sample profiles from the Instagram simulation</span></div>
      </aside>
    </section>
    <section id="features" className="platform-section" aria-labelledby="platform-features">
      <h2 id="platform-features">Tools for creators and brands</h2>
      <div className="platform-grid">
        <article className="platform-card"><h3>Secure Instagram connection</h3><p>Verify profile ownership and choose whether DealSense can monitor new comments.</p></article>
        <article className="platform-card"><h3>Intelligent creator matching</h3><p>Compare candidates, inspect ranking reasons, and evaluate campaign options.</p></article>
        <article className="platform-card"><h3>Audience intelligence</h3><p>Explore the current profile and audience evidence. Ongoing audience analysis is planned.</p></article>
        <article className="platform-card"><h3>Product demand analysis</h3><p>Upcoming. Discover product requests and recurring needs in authorized comments.</p></article>
        <article className="platform-card"><h3>Brand collaboration management</h3><p>Upcoming. Track invitations, deliverables, and payments in one place.</p></article>
      </div>
    </section>
    <section id="workflow" className="platform-section" aria-labelledby="platform-workflow">
      <h2 id="platform-workflow">How it works</h2>
      <div className="platform-grid">
        <article className="platform-card"><Icon name="link" /><h3>Connect</h3><p>Confirm your existing Instagram profile and review the permissions requested by DealSense AI.</p></article>
        <article className="platform-card"><Icon name="profile" /><h3>Understand audience demand</h3><p>Review available authorized activity now. Comment-based demand insights are planned.</p></article>
        <article className="platform-card"><Icon name="check" /><h3>Discover relevant collaborations</h3><p>Use creator discovery and comparison today. Campaign execution is in development.</p></article>
      </div>
    </section>
  </>;
}

function AccountScreen({ screen, section }) {
  const { available, ready, sessions } = useAccounts();
  const { go } = useContext(Navigation);
  const role = sessions.core?.role;
  const registering = screen === 'register';
  useEffect(() => {
    if (ready && role) go(base + '/' + role + (platformMode === 'core' && role === 'creator' ? '/onboarding' : ''), { replace: true });
  }, [ready, role, go]);

  return <section className="platform-auth">
    <div className="platform-auth-intro">
      <p className="platform-kicker">DealSense AI</p>
      <h1>{registering ? 'Create your DealSense account' : 'Log in to DealSense'}</h1>
      <p>{registering ? 'Choose a creator or enterprise account to get started.' : 'Use your DealSense username and password.'}</p>
    </div>
    <div className="platform-card">
      {!ready || role ? <p role="status">Checking your session…</p> : !available
        ? <p role="status">Sign-in is unavailable. The local persistent account runtime must be enabled.</p>
        : <AccountPanel key={screen + (section || '')} platform="core" mode={screen} initialRole={section} />}
      <p>{registering ? <>Have an account? <Link to={base + '/login'}>Log in</Link></>
        : <>New to DealSense? <Link to={base + '/register'}>Create an account</Link></>}</p>
    </div>
  </section>;
}

function Settings({ account }) {
  const { signOut } = useAccounts();
  const { go } = useContext(Navigation);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  async function logout() {
    setPending(true);
    setError('');
    try {
      await signOut('core');
      go(base + '/login', { replace: true });
    } catch (failure) {
      setError(failure.message);
    } finally {
      setPending(false);
    }
  }
  return <section className="platform-card">
    <h2>DealSense account</h2>
    <p>Signed in as <strong>@{account.username}</strong> ({account.role}).</p>
    <button type="button" className="platform-button platform-secondary" onClick={logout} disabled={pending}>
      {pending ? 'Signing out…' : 'Sign out of DealSense'}
    </button>
    {error && <p role="alert">{error}</p>}
  </section>;
}

function CreatorConnection() {
  const { data, error: loadError } = useCreatorOnboarding();
  return <section className="platform-card">
    <h2>Instagram connection</h2>
    {loadError ? <p role="alert">{loadError}</p> : !data ? <p role="status">Checking your connection…</p> : <>
      <p>{data.linked_profile ? data.linked_profile.handle + ' · Verified' : 'No linked Instagram creator profile.'}</p>
      {!['active', 'scheduled'].includes(data.monitoring) && <AuthorizationStarter linkedProfile={data.linked_profile} />}
      {data.linked_profile && !data.commercial && ['active', 'scheduled'].includes(data.monitoring)
        && <Link to={base + '/creator/onboarding'}>Complete commercial profile</Link>}
      {data.linked_profile && <p><Link to="/profile">Review or revoke permissions in the Community</Link></p>}
    </>}
  </section>;
}

function CreatorOverview() {
  const { data, error } = useCreatorOnboarding();
  if (error) return <p role="alert">{error}</p>;
  if (!data) return <p role="status">Loading creator profile…</p>;
  if (!data.commercial) return <section className="platform-card"><h2>Finish your setup</h2>
    <Link to={base + '/creator/onboarding'}>Continue onboarding</Link></section>;
  return <section className="platform-card"><h2>Your creator profile</h2>
    <dl>
      <dt>Verified Instagram account</dt><dd>{data.linked_profile.handle}</dd>
      <dt>Creator-declared niche</dt><dd>{data.commercial.declared_niche}</dd>
      <dt>Expected compensation</dt>
      <dd>{new Intl.NumberFormat('en-IN', { style: 'currency', currency: data.commercial.currency })
        .format(data.commercial.expected_fee_minor / 100)}</dd>
    </dl>
  </section>;
}

function Workspace({ section, onOpenProfile, initialCreatorHandle }) {
  const roster = useRequest(loadDirectory);
  const { go } = useContext(Navigation);
  if (roster.pending) return <p role="status">Loading creator directory…</p>;
  if (roster.error) return <section className="platform-card"><p role="alert">The creator directory could not be loaded.</p>
    <button className="platform-button platform-secondary" type="button" onClick={roster.retry}>Try again</button></section>;
  return <DealSenseWorkspace embedded creators={roster.data} initialSubTab={section} initialCreatorHandle={initialCreatorHandle}
    onSubTabChange={(subTab) => go(base + '/enterprise/' + subTab)} onOpenProfile={onOpenProfile} />;
}

function Dashboard({ role, section = 'overview', onOpenProfile, initialCreatorHandle }) {
  const { available, ready, sessions } = useAccounts();
  const account = sessions.core;
  if (!ready) return <section className="platform-message"><h1>Checking your session</h1><p role="status">Restoring your DealSense session…</p></section>;
  if (!available || !account || account.role !== role) {
    return <section className="platform-message">
      <h1>{account ? 'This dashboard requires a different account' : 'Sign in to open your dashboard'}</h1>
      <p>{account ? `The ${role} dashboard requires an authenticated ${role} account.`
        : available ? 'Log in with your DealSense account to continue.' : 'The local persistent account runtime is unavailable.'}</p>
      <Link className="platform-button" to={account ? base + '/' + account.role : base + '/login'}>{account ? 'Open your dashboard' : 'Log in'}</Link>
    </section>;
  }

  const creator = role === 'creator';
  const sections = creator ? creatorSections : enterpriseSections;
  const title = creator && section === 'onboarding' ? 'Creator onboarding' : creator && section === 'cancel-authorization'
    ? 'Cancel authorization' : sections.find(([key]) => key === section)?.[1];
  const roleLabel = creator ? 'Creator dashboard' : 'Enterprise dashboard';
  return <div className="platform-dashboard">
    <aside className="platform-sidebar">
      <p className="platform-kicker">{roleLabel}</p>
      <nav aria-label={roleLabel}>{sections.map(([id, label]) => <Link key={id}
        to={base + '/' + role + (id === 'overview' ? '' : '/' + id)}
        aria-current={section === id ? 'page' : undefined}>{label}</Link>)}</nav>
    </aside>
    <div className="platform-dashboard-content">
      <header className="platform-dashboard-title">
        <div><p className="platform-kicker">{roleLabel}</p><h1>{title || 'Section not found'}</h1></div>
        <Link className="platform-account-link" to={base + '/' + role + '/settings'}><Icon name="profile" size={18} /> @{account.username}</Link>
      </header>
      {section === 'overview' && <>
        <section className="platform-card"><h2>Welcome, @{account.username}</h2>
          <p>{creator ? 'Manage your verified Community accounts and review access to creator activity.'
            : 'Evaluate creators and plan your next collaboration using the DealSense research workspace.'}</p>
          <Link className="platform-button" to={base + (creator ? '/creator/connected' : '/enterprise/recommendations')}>
            {creator ? 'Manage connected accounts' : 'Explore creator discovery'}
          </Link>
        </section>
        {creator && platformMode === 'core' && <CreatorOverview />}
        {creator && <MonitoringPanel platform="core" summary showUnavailable />}
      </>}
      {creator && section === 'connected' && (platformMode === 'core' ? <CreatorConnection /> : <ConnectedAccounts />)}
      {creator && section === 'onboarding' && platformMode === 'core' && <CreatorOnboarding />}
      {creator && section === 'cancel-authorization' && platformMode === 'core' && <CancelAuthorization />}
      {creator && section === 'permissions' && <MonitoringPanel platform="core" showUnavailable />}
      {!creator && workspaceSections.has(section) && <Workspace section={section} onOpenProfile={onOpenProfile} initialCreatorHandle={initialCreatorHandle} />}
      {section === 'settings' && <Settings account={account} />}
      {title && upcoming[section] && <section className="platform-card"><h2>Coming later</h2><p>{upcoming[section]}</p></section>}
      {!title && <p>Choose a section from the dashboard navigation.</p>}
    </div>
  </div>;
}

export default function DealSensePlatform({ screen, section, theme, toggleTheme, onOpenProfile, initialCreatorHandle }) {
  const main = useRef(null);
  const { sessions } = useAccounts();
  useEffect(() => { main.current?.focus({ preventScroll: true }); }, [screen, section]);
  return <div className="platform-app" data-theme={theme}>
    <a className="platform-skip" href="#platform-content">Skip to content</a>
    <Header screen={screen} theme={theme} toggleTheme={toggleTheme} />
    <main ref={main} id="platform-content" tabIndex={-1} className="platform-content">
      {screen === 'landing' && <Landing />}
      {['login', 'register'].includes(screen) && <AccountScreen screen={screen} section={section} />}
      {['creator', 'enterprise'].includes(screen) && <Dashboard key={sessions.core?.id || 'signed-out'} role={screen} section={section} onOpenProfile={onOpenProfile} initialCreatorHandle={initialCreatorHandle} />}
      {screen === 'missing' && <section className="platform-message"><h1>Page not found</h1><Link to={base}>DealSense home</Link></section>}
    </main>
    <footer className="platform-footer"><Brand /><p>DealSense AI and its Community are fictional simulations.</p><Link to="/community">Visit Instagram</Link></footer>
  </div>;
}
