import { platformDestination } from '../platformMode';
import { createContext, useContext, useEffect, useRef, useState } from 'react';

export const Navigation = createContext(null);
export const profilePath = (handle) => '/creator/' + encodeURIComponent(String(handle).replace(/^@/, ''));
export const postPath = (slug) => '/post/' + encodeURIComponent(slug);

function locationSnapshot() {
  return { pathname: window.location.pathname, state: window.history.state };
}

export function useNavigationState() {
  const [location, setLocation] = useState(locationSnapshot);
  const trigger = useRef(null);
  const previousOverlay = useRef(null);
  useEffect(() => {
    const source = previousOverlay.current;
    previousOverlay.current = location.state?.under || null;
    if (source !== location.pathname || !trigger.current) return undefined;
    const frame = window.requestAnimationFrame(() => {
      if (trigger.current?.isConnected) trigger.current.focus({ preventScroll: true });
    });
    return () => window.cancelAnimationFrame(frame);
  }, [location]);
  useEffect(() => {
    const onPop = () => setLocation(locationSnapshot());
    window.addEventListener('popstate', onPop);
    return () => window.removeEventListener('popstate', onPop);
  }, []);
  function go(path, { replace = false, overlay = false, origin = null } = {}) {
    if (location.pathname === path && !replace) return;
    if (overlay && origin) trigger.current = origin;
    const state = overlay ? { under: location.state?.under || location.pathname } : null;
    window.history[replace ? 'replaceState' : 'pushState'](state, '', path);
    setLocation(locationSnapshot());
    if (!overlay && !replace) window.scrollTo(0, 0);
  }
  return { location, go };
}

export function Link({ to, overlay = false, onClick, children, ...props }) {
  const { go } = useContext(Navigation);
  const destination = platformDestination(to);
  return <a href={destination} {...props} onClick={(event) => {
    onClick?.(event);
    if (destination === to && !event.defaultPrevented && event.button === 0 && !event.metaKey &&
        !event.ctrlKey && !event.shiftKey && !event.altKey) {
      event.preventDefault();
      go(to, { overlay, origin: event.currentTarget });
    }
  }}>{children}</a>;
}

export function parseRoute(pathname) {
  const clean = pathname.replace(/\/+$/, '') || '/';
  const pages = { '/': 'home', '/community': 'home', '/search': 'search', '/explore': 'explore', '/reels': 'reels', '/profile': 'guest', '/login': 'guest', '/ai': 'ai' };
  if (Object.prototype.hasOwnProperty.call(pages, clean)) return { name: pages[clean] };
  if (clean === '/dealsense' || clean.startsWith('/dealsense/')) {
    const [screen = 'landing', section, extra] = clean.split('/').slice(2);
    if (!extra && (
      (['landing', 'login'].includes(screen) && !section) ||
      (screen === 'register' && (!section || ['creator', 'enterprise'].includes(section))) ||
      ['creator', 'enterprise'].includes(screen)
    )) return { name: 'platform', screen, section };
    return { name: 'platform', screen: 'missing' };
  }
  const workspace = clean.match(/^\/ai\/(trust|performance)\/([^/]+)$/);
  if (workspace) {
    try { return { name: 'ai', subTab: workspace[1], key: decodeURIComponent(workspace[2]) }; }
    catch { return { name: 'missing' }; }
  }
  const parts = clean.match(/^\/(creator|post|reels)\/([^/]+)$/);
  if (!parts) return { name: 'missing' };
  try {
    return { name: parts[1], key: decodeURIComponent(parts[2]) };
  } catch {
    return { name: 'missing' };
  }
}

export function useTheme() {
  const [theme, setTheme] = useState(() => document.documentElement.dataset.theme || 'light');
  function toggleTheme() {
    const next = theme === 'dark' ? 'light' : 'dark';
    document.documentElement.dataset.theme = next;
    setTheme(next);
    try { localStorage.setItem('dealsense-theme', next); } catch { /* blocked storage */ }
  }
  return { theme, toggleTheme };
}
