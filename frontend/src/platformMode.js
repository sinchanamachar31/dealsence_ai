const configured = process.env.REACT_APP_PLATFORM;
const localPort = typeof window === 'undefined' ? '' : window.location.port;
export const platformMode = localPort === '3001' ? 'core' : localPort === '3000' ? 'social'
  : configured === 'core' || configured === 'social' ? configured
  : process.env.NODE_ENV === 'test' ? 'combined' : 'social';

export function isAuthorizationPath(path) {
  return ['/authorize', '/instagram/authorize', '/dealsense/authorize'].includes(path.replace(/\/+$/, ''));
}
const origins = {
  social: process.env.REACT_APP_SOCIAL_ORIGIN || 'http://localhost:3000',
  core: process.env.REACT_APP_CORE_ORIGIN || 'http://localhost:3001',
};

export function platformDestination(path) {
  if (platformMode === 'combined') return path;
  if (isAuthorizationPath(path)) return platformMode === 'social' ? '/authorize' : origins.social + '/authorize';
  const target = /^\/(dealsense|ai)(\/|$)/.test(path) ? 'core' : 'social';
  return platformMode === target ? path : origins[target] + path;
}

export function followPlatformUrl(raw, target, paths) {
  const url = new URL(raw);
  if (url.origin !== origins[target] || !paths.includes(url.pathname) || url.search || url.hash) {
    throw new Error('The platform returned an invalid destination.');
  }
  window.location.assign(url.href);
}
