import React from 'react';
import { Button } from '@mui/material';
import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import { useSession } from '../context/SessionContext';

const roleNavigation = {
  enterprise: {
    label: 'Enterprise Console',
    links: [
      { path: '/enterprise', label: 'Dashboard', end: true },
      { path: '/enterprise/promotions', label: 'Products & promotions' },
      { path: '/enterprise/creators', label: 'Find creators' },
      { path: '/enterprise/campaigns', label: 'My campaigns' },
    ],
  },
  creator: {
    label: 'DealSense Creator Hub',
    links: [
      { path: '/creator', label: 'Profile', end: true },
      { path: '/creator/content', label: 'Content' },
      { path: '/creator/demand', label: 'Audience demand' },
      { path: '/creator/offers', label: 'Promotion offers' },
    ],
  },
  admin: {
    label: 'Admin Matchmaker',
    links: [
      { path: '/admin', label: 'Overview', end: true },
      { path: '/admin/workbench', label: 'Match workbench' },
      { path: '/admin/evaluation', label: 'Evaluation' },
    ],
  },
};

export default function RoleLayout({ role }) {
  const { session, signOut } = useSession();
  const navigate = useNavigate();
  const navigation = roleNavigation[role];
  const roleName = role === 'admin' ? 'Admin' : role === 'creator' ? 'Creator' : 'Enterprise';

  return (
    <div className="role-layout">
      <aside className="role-sidebar">
        <div className="brand-lockup">
          <span className="brand-mark">DS</span>
          <span>{navigation.label}</span>
        </div>
        <div className="sidebar-caption">Workspace</div>
        <nav className="sidebar-nav" aria-label={`${roleName} navigation`}>
          {navigation.links.map((item) => (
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
        <div className="sidebar-footer">Creator-product matching, backed by audience evidence.</div>
      </aside>
      <div className="role-main">
        <header className="role-header">
          <div>
            <span className="role-header-label">Signed in as {roleName}</span>
            <strong className="role-header-title">{session?.entityName || navigation.label}</strong>
          </div>
          <div className="role-header-actions">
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
        <main className="workspace-content">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
