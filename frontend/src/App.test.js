import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import App from './App';
import { apiUrl } from './api';

const feedUrl = apiUrl('/api/sim/feed?demo_only=false&limit=500');
const loginUrl = apiUrl('/api/sim/auth/login');

function response(data, status = 200) {
  return { ok: status < 400, status, json: async () => data };
}

beforeEach(() => {
  window.localStorage.clear();
  global.fetch = jest.fn().mockResolvedValue(response([]));
});

afterEach(() => {
  jest.restoreAllMocks();
});

test('requests the simulated feed and renders its empty state', async () => {
  render(<App />);

  const feed = screen.getByRole('region', { name: 'Home feed' });
  expect(within(feed).getByRole('heading', { name: 'Home Feed' })).toBeInTheDocument();
  expect(await within(feed).findByRole('heading', { name: 'No posts yet' })).toBeInTheDocument();
  expect(global.fetch).toHaveBeenCalledWith(feedUrl, undefined);
});

test('reports a failed feed request', async () => {
  global.fetch.mockImplementation(async (url) =>
    url === feedUrl ? response({ detail: 'Database unavailable' }, 503) : response([]),
  );
  render(<App />);

  const feed = screen.getByRole('region', { name: 'Home feed' });
  expect(await within(feed).findByText(/the feed could not be loaded/i)).toBeInTheDocument();
  expect(within(feed).queryByRole('heading', { name: 'No posts yet' })).not.toBeInTheDocument();
});

test('submits the demo login from navigation and saves the session', async () => {
  global.fetch.mockImplementation(async (url) => response(url === loginUrl
    ? { access_token: 'test-session', username: 'test.viewer', display_name: 'Test Viewer' }
    : []));
  render(<App />);
  await screen.findByRole('heading', { name: 'No posts yet' });

  fireEvent.click(screen.getByRole('button', { name: 'Demo User Login' }));
  const dialog = screen.getByRole('dialog');
  expect(within(dialog).getByRole('heading', { name: 'Welcome back' })).toBeInTheDocument();
  fireEvent.change(within(dialog).getByLabelText('Username'), { target: { value: 'test.viewer' } });
  fireEvent.change(within(dialog).getByLabelText('Password'), { target: { value: 'example-demo-password' } });
  fireEvent.click(within(dialog).getByRole('button', { name: 'Log in' }));

  expect(await screen.findByText('Hi, Test Viewer')).toBeInTheDocument();
  expect(global.fetch).toHaveBeenCalledWith(loginUrl, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username: 'test.viewer', password: 'example-demo-password' }),
  });
  expect(window.localStorage.getItem('authToken')).toBe('test-session');
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
});
