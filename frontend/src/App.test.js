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

test('shows the ordered database spotlight, opens a profile, and displays the active count', async () => {
  const creators = [
    [2, 'Kiara Sethi', '@kiara.in.daylight'],
    [4, 'Vihaan Kapoor', '@vihaan.oneport'],
    [1, 'Maya Narayanan', '@mayaspoonful'],
    [5, 'Ishani Hegde', '@ishani.keeps'],
    [3, 'Reyansh Malhotra', '@rey.roomtorep'],
  ].map(([id, display_name, handle], index) => ({
    id, display_name, handle, is_demo_creator: true, is_active: true, spotlight_order: index + 1,
  }));
  const bio = 'Skincare by the window. I show what spreads, what rinses clean and what the label actually says.';
  const background = { id: 12, display_name: 'Aarav Sharma', handle: '@aarav.kitchennotes' };
  global.fetch.mockImplementation(async (url) => {
    if (url === apiUrl('/api/sim/spotlight')) return response(creators);
    if (url === apiUrl('/api/sim/stats')) return response({ active_creators: 37 });
    if (url === apiUrl('/api/sim/creators/2')) return response({ ...creators[0], bio, contents: [] });
    if (url.startsWith(apiUrl('/api/sim/creators?'))) return response([...creators, background]);
    return response([]);
  });
  render(<App />);
  const spotlight = screen.getByRole('region', { name: 'Spotlight creators' });
  await within(spotlight).findByRole('button', { name: /Kiara Sethi/ });
  expect(within(spotlight).getAllByRole('button').slice(1).map((button) => button.querySelector('strong').textContent))
    .toEqual(creators.map((creator) => creator.display_name));
  fireEvent.click(within(spotlight).getByRole('button', { name: /Kiara Sethi/ }));
  expect(await screen.findByRole('heading', { name: '@kiara.in.daylight' })).toBeInTheDocument();
  expect(await screen.findByText(bio)).toBeInTheDocument();
  fireEvent.click(await screen.findByRole('button', { name: 'Explore 37 Creators' }));
  expect(await screen.findByText('@aarav.kitchennotes')).toBeInTheDocument();
});

test('distinguishes spotlight error and empty responses and can retry', async () => {
  let attempts = 0;
  global.fetch.mockImplementation(async (url) => {
    if (url !== apiUrl('/api/sim/spotlight')) return response([]);
    attempts += 1;
    return attempts === 1 ? response({}, 503) : response([]);
  });
  render(<App />);
  const spotlight = screen.getByRole('region', { name: 'Spotlight creators' });
  expect(await within(spotlight).findByRole('alert')).toHaveTextContent('Spotlight creators could not be loaded.');
  fireEvent.click(within(spotlight).getByRole('button', { name: 'Retry spotlight' }));
  expect(await within(spotlight).findByText('No spotlight creators are available.')).toBeInTheDocument();
  expect(within(spotlight).queryByText('Loading spotlight creators...')).not.toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Explore Creators' })).toBeInTheDocument();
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

test('disables demo sign-in, feed and theater likes, and profile follows in PostgreSQL read-only mode', async () => {
  window.localStorage.setItem('authToken', 'stale-demo-session');
  const creator = { id: 2, handle: '@kiara.in.daylight', display_name: 'Kiara Sethi', bio: 'Skincare' };
  const post = { creator, content_slug: 'test-photo', caption: 'Photo caption', likes: 5 };
  global.fetch.mockImplementation(async (url) => {
    if (url === apiUrl('/health')) return response({ database_mode: 'postgresql', read_only: true });
    if (url === feedUrl) return response([post]);
    if (url === apiUrl('/api/sim/creators/2')) return response({ ...creator, contents: [post] });
    if (url === apiUrl('/api/sim/creators/%40kiara.in.daylight')) return response({ ...creator, contents: [post] });
    return response([]);
  });
  render(<App />);
  expect(await screen.findByText(/Read-only mode/)).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: /sign-in|login|sign out/i })).not.toBeInTheDocument();
  const feed = screen.getByRole('region', { name: 'Home feed' });
  const like = await within(feed).findByRole('button', { name: 'Like post' });
  expect(like).toBeDisabled();
  fireEvent.click(like);
  expect(within(feed).getByText('5 likes')).toBeInTheDocument();
  fireEvent.click(within(feed).getByRole('button', { name: '0 comments' }));
  const theater = screen.getByRole('dialog');
  expect(within(theater).getByRole('button', { name: 'Like post' })).toBeDisabled();
  fireEvent.click(within(theater).getByRole('button', { name: 'Close post' }));
  fireEvent.click(within(feed).getByRole('button', { name: "Open @kiara.in.daylight's profile" }));
  expect(await screen.findByRole('button', { name: 'Follow' })).toBeDisabled();
  expect(global.fetch.mock.calls.some(([, options]) => options?.method === 'POST')).toBe(false);
});
