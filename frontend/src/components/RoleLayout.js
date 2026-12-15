import React from 'react';
import { Button, Popover } from '@mui/material';
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import { useSession } from '../context/SessionContext';

const roleNavigation = {
  enterprise: {
    label: 'Enterprise Console',
    links: [
      { path: '/enterprise', label: 'Intelligence dashboard', end: true },
      { path: '/enterprise/analytics', label: 'Enterprise Analytics' },
      { path: '/enterprise/demand', label: 'Audience Demand' },
      { path: '/enterprise/studio', label: 'AI Match Studio' },
      { path: '/enterprise/promotions', label: 'Products & promotions' },
      { path: '/enterprise/creators', label: 'Find creators' },
      { path: '/enterprise/campaigns', label: 'Campaign Manager' },
      { path: '/enterprise/compare', label: 'Product comparison' },
      { path: '/enterprise/reports', label: 'Analytics reports' },
    ],
  },
  creator: {
    label: 'DealSense Creator Hub',
    links: [
      { path: '/creator', label: 'Creator intelligence', end: true },
      { path: '/creator/content', label: 'Content analytics' },
      { path: '/creator/demand', label: 'Audience demand' },
      { path: '/creator/collaborations', label: 'Collaborations' },
      { path: '/creator/offers', label: 'Promotion offers' },
    ],
  },
  admin: {
    label: 'Admin Matchmaker',
    links: [
      { path: '/admin', label: 'Command center', end: true },
      { path: '/admin/workbench', label: 'Match workbench' },
      { path: '/admin/evaluation', label: 'Evaluation' },
    ],
  },
};

export default function RoleLayout({ role }) {
  const { session, signOut } = useSession();
  const [collapsed, collapse] = React.useState(false);
  const [panel, open] = React.useState(null);
  const [events, setEvents] = React.useState([]);
  const [query, search] = React.useState('');
  const { pathname } = useLocation();
  React.useEffect(() => {
    const record = e => setEvents(prev => [e.detail.message, ...prev].slice(0, 8));
    window.addEventListener('dealsense:toast', record);
    return () => window.removeEventListener('dealsense:toast', record);
  }, []);
  const navigate = useNavigate();
  const navigation = roleNavigation[role];
  const roleName = role === 'admin' ? 'Admin' : role === 'creator' ? 'Creator' : 'Enterprise';

  return (
    <div className={collapsed ? "role-layout folded" : "role-layout"}>
      <aside className="role-sidebar" inert={collapsed || undefined}>
        <div className="brand-lockup">
          <span className="brand-mark">DS</span>
          <span>{navigation.label}</span>
        </div>
        <input className="ds-search" type="search" placeholder="Search pages" aria-label="Search workspace pages" value={query} onChange={e=>search(e.target.value)}/>
        <div className="sidebar-caption">Workspace</div>
        <nav className="sidebar-nav" aria-label={`${roleName} navigation`}>
          {navigation.links.filter(x=>x.label.toLowerCase().includes(query.toLowerCase())).map((item) => (
            <NavLink
              key={item.path}
              to={item.path}
              end={item.end}
              className={({ isActive }) => `sidebar-link${isActive ? ' active' : ''}`}
            >
              {item.label}
            </NavLink>
          ))}
        </nav>
        <a className="sidebar-link" href="/ai">AI &amp; account connections ↗</a>
        <div className="sidebar-footer">Creator-product matching, backed by audience evidence.</div>
      </aside>
      <div className="role-main">
        <header className="role-header">
          <Button aria-label="Toggle navigation" aria-expanded={!collapsed} onClick={()=>collapse(!collapsed)}>☰</Button>
          <div>
            <span className="role-header-label">Signed in as {roleName}</span>
            <span className="role-header-label"> / {navigation.links.find(x=>x.path===pathname)?.label}</span>
            <strong className="role-header-title">{session?.entityName || navigation.label}</strong>
          </div>
          <div className="role-header-actions">
            {['Alerts', 'Profile'].map(name=><Button key={name} onClick={e=>open({name, anchor:e.currentTarget})}>{name}{name==='Alerts' && events.length ? ' ('+events.length+')' : ''}</Button>)}
            <Popover open={!!panel} anchorEl={panel?.anchor} onClose={()=>open(null)} anchorOrigin={{vertical:'bottom',horizontal:'right'}}>
              <div className="premium-panel">{panel?.name==='Alerts' ?
                <><strong>Workspace notifications</strong>{events.length ? events.map((v,i)=><p key={i}>{v}</p>) : <p>No alerts this session.</p>}</> :
                <><strong>{session?.entityName}</strong><p>{roleName}</p><a href="/ai">Account connections ↗</a></>}</div>
            </Popover>
            <Button
              size="small"
              onClick={() => {
                signOut();
                navigate('/login', { replace: true });
              }}
            >
              Switch role
            </Button>
          </div>
        </header>
        <main key={pathname} className="workspace-content">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
