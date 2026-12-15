import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import '@testing-library/jest-dom';
import App from '../../App';
import DealSenseApp from '../../DealSenseApp';
import InstagramApp from '../../InstagramApp';

const creator = { id: 'core-creator', username: 'studio.creator', role: 'creator', csrf: 'core-csrf' };
const enterprise = { id: 'core-enterprise', username: 'studio.brand', role: 'enterprise', csrf: 'enterprise-csrf' };
const social = { id: 'social-owner', username: 'rey.roomtorep', role: 'creator', csrf: 'social-csrf' };

function setup(path, sessions = {}, extras = {}, Entry = App) {
  window.history.replaceState(null, '', path);
  window.scrollTo = jest.fn();
  const fetch = jest.spyOn(global, 'fetch').mockImplementation(async (url, options = {}) => {
    const route = new URL(url).pathname;
    let status = 200;
    let body = [];
    if (route.endsWith('/available')) body = { available: true };
    else if (route.endsWith('/session')) {
      body = sessions[route.split('/')[3]];
      if (!body) status = 401;
    } else if (route.endsWith('/csrf')) status = 401;
    else if (route.endsWith('/register') || route.endsWith('/login')) body = extras.auth;
    else if (route in extras) body = extras[route];
    return { ok: status < 400, status, json: async () => body };
  });
  render(<Entry />);
  return fetch;
}

afterEach(() => jest.restoreAllMocks());

test('the Community and public DealSense pages are separate entry points', async () => {
  setup('/community');
  expect(await screen.findByRole('heading', { name: 'Home' })).toBeInTheDocument();
  fireEvent.click(screen.getAllByRole('link', { name: 'DealSense AI' })[0]);
  expect(await screen.findByRole('heading', { name: /Find the right audience/ })).toBeInTheDocument();
  expect(window.location.pathname).toBe('/dealsense');
});

test('the Instagram entry uses its own branding without a DealSense workspace link', async () => {
  const fetch = setup('/', {}, {}, InstagramApp);
  expect(await screen.findByRole('heading', { name: 'Home' })).toBeInTheDocument();
  expect(screen.getAllByRole('link', { name: 'Instagram home' }).length).toBeGreaterThan(0);
  expect(screen.queryByRole('link', { name: 'DealSense AI' })).not.toBeInTheDocument();
  expect(fetch.mock.calls.some(([url]) => url.includes('/accounts/core/'))).toBe(false);
});

test('the DealSense root mounts only the business landing and restores only the core session', async () => {
  const fetch = setup('/', {}, {}, DealSenseApp);
  expect(await screen.findByRole('heading', { name: /Find the right audience/ })).toBeInTheDocument();
  expect(screen.getByRole('link', { name: 'Join as a Brand' })).toBeInTheDocument();
  expect(screen.getByRole('link', { name: 'Join as a Creator' })).toBeInTheDocument();
  expect(screen.queryByRole('navigation', { name: 'Instagram navigation' })).not.toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Approve permissions' })).not.toBeInTheDocument();
  expect(fetch.mock.calls.some(([url]) => url.includes('/api/sim/') || url.includes('/accounts/social/'))).toBe(false);
});

test.each([
  [undefined, 'Sign in to open your dashboard'],
  [creator, 'This dashboard requires a different account'],
])('the enterprise dashboard checks the restored core role', async (core, heading) => {
  setup('/dealsense/enterprise/trust', { core, social });
  expect(await screen.findByRole('heading', { name: heading })).toBeInTheDocument();
  expect(screen.queryByRole('navigation', { name: 'Enterprise dashboard' })).not.toBeInTheDocument();
});

test('registration submits the requested role and opens the dashboard authorized by the server', async () => {
  const fetch = setup('/dealsense/register/enterprise', {}, { auth: enterprise });
  const form = await screen.findByRole('region', { name: 'DealSense account' });
  expect(within(form).getByLabelText('Account type')).toHaveValue('enterprise');
  fireEvent.change(within(form).getByLabelText('Username'), { target: { value: 'studio.brand' } });
  fireEvent.change(within(form).getByLabelText('Password'), { target: { value: 'synthetic-test-value' } });
  fireEvent.click(within(form).getByRole('button', { name: 'Register' }));
  expect(await screen.findByRole('navigation', { name: 'Enterprise dashboard' })).toBeInTheDocument();
  expect(window.location.pathname).toBe('/dealsense/enterprise');
  for (const name of ['Creator discovery', 'Trust Radar', 'Creator comparison', 'Campaign optimizer', 'Performance intelligence']) {
    expect(screen.getByRole('link', { name })).toBeInTheDocument();
  }
  expect(fetch.mock.calls.find(([url]) => url.endsWith('/core/register'))?.[1]).toMatchObject({
    method: 'POST', credentials: 'include', body: expect.stringContaining('"role":"enterprise"'),
  });
});

test('link verification stays in the authenticated social account and uses its own CSRF token', async () => {
  const fetch = setup('/dealsense/creator/connected', { core: creator, social }, {
    '/api/accounts/social/profiles/owned': [{ id: 3, handle: '@rey.roomtorep' }],
    '/api/accounts/link/start': { challenge: 'test-challenge', expires_in: 300 },
    '/api/accounts/link/confirm': { monitoring: false },
  });
  fireEvent.change(await screen.findByLabelText('DealSense password'), { target: { value: 'synthetic-test-value' } });
  fireEvent.click(screen.getByRole('button', { name: 'Start creator link' }));
  fireEvent.click(await screen.findByRole('link', { name: /Review the link in your Community/ }));
  expect(window.location.pathname).toBe('/profile');
  fireEvent.click(await screen.findByRole('button', { name: 'Approve link as social creator' }));
  expect(await screen.findByText(/Creator profile linked/)).toBeInTheDocument();
  const started = fetch.mock.calls.find(([url]) => url.endsWith('/link/start'));
  const confirmed = fetch.mock.calls.find(([url]) => url.endsWith('/link/confirm'));
  expect(started[1].headers['X-CSRF-Token']).toBe('core-csrf');
  expect(confirmed[1].headers['X-CSRF-Token']).toBe('social-csrf');
  expect(fetch.mock.calls.some(([url]) => url.includes('/requests'))).toBe(false);
});

test('social permission decisions show the requester and require historical confirmation', async () => {
  const timestamp = 1950000000;
  const route = '/api/monitoring/social/links/link-1/requests/request-1/decision';
  const fetch = setup('/profile', { social }, { '/api/monitoring/social': [{
    id: 'link-1', handle: '@rey.roomtorep', requester_username: 'studio.creator', grants: [],
    requests: [{ id: 'request-1', status: 'pending', expires_at: timestamp, created_at: timestamp,
      history_days: 7, purpose: 'comment_observation', scopes: ['profile.read', 'content.read', 'comments.read'] }],
  }] });
  const approve = await screen.findByRole('button', { name: 'Approve monitoring' });
  expect(screen.getByText('@studio.creator')).toBeInTheDocument();
  expect(approve).toBeDisabled();
  fireEvent.click(screen.getByLabelText(/Allow access to comments/));
  fireEvent.click(approve);
  await waitFor(() => expect(fetch.mock.calls.some(([url, options]) =>
    url.endsWith(route) && options.method === 'POST' && JSON.parse(options.body).history_days === 7)).toBe(true));
});
