import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import App from './App';
import { mergePages } from './community/browsing';

const kiara = { id: 2, handle: '@kiara.in.daylight', display_name: 'Kiara Sethi', niche: 'Clean Skincare & Beauty',
  is_active: true, is_demo_creator: true, spotlight_order: 1, follower_count: 42000, bio: 'Original creator biography.' };
const aarav = { id: 12, handle: '@aarav.kitchennotes', display_name: 'Aarav Sharma', niche: 'Healthy Food & Nutrition', is_active: true };
const archived = { id: 99, handle: '@archived.fixture', display_name: 'Archived fixture', is_active: false };
const comment = { id: 98, author_handle: '@reader.é', text: 'Kept exactly — original 🚴\nSecond line.', created_at: '2026-09-20T10:00:00+00:00' };
const first = { id: 10, content_slug: 'original-photo', thumbnail_path: '/static/photo.jpg', creator: kiara,
  media_type: 'post', caption: 'Original caption #skincare', likes: 8, views: 20, comments_count: 1, comments: [comment] };
const second = { ...first, id: 11, content_slug: 'second-photo', caption: 'Second post', comments_count: 0, comments: [] };
const reel = { ...first, id: 12, content_slug: 'original-reel', caption: 'Original reel', media_type: 'reel', video_path: '/static/reel.mp4' };
const response = (data, status = 200) => Promise.resolve({ ok: status < 400, status, json: async () => data });

beforeEach(() => {
  window.history.replaceState(null, '', '/');
  localStorage.clear();
  document.documentElement.dataset.theme = 'light';
  jest.spyOn(window, 'scrollTo').mockImplementation(() => {});
  global.fetch = jest.fn((input) => {
    const url = new URL(input);
    const q = url.searchParams;
    if (url.pathname === '/api/sim/spotlight') return response([kiara]);
    if (url.pathname === '/api/sim/feed') {
      const items = q.has('videos') ? [reel] : q.get('offset') === '0' ? [first] : [first, second];
      return response({ items, through_id: 14, next_offset: q.get('offset') === '0' ? 1 : 3,
        has_more: !q.has('videos') && q.get('offset') === '0' });
    }
    if (url.pathname.startsWith('/api/sim/creators/')) {
      const key = decodeURIComponent(url.pathname.split('/').pop());
      return ['kiara.in.daylight', 'meera.glowlab'].includes(key)
        ? response({ ...kiara, contents: [first, reel] }) : response({ detail: 'Creator not found' }, 404);
    }
    if (url.pathname === '/api/sim/creators') {
      const qtext = q.get('search');
      return response(qtext ? [kiara, aarav, archived].filter((creator) => [creator.handle, creator.display_name, creator.niche]
        .some((value) => value?.toLowerCase().includes(qtext.toLowerCase()))) : [kiara, aarav, archived]);
    }
    if (url.pathname === '/api/sim/content/original-photo') return response(first);
    if (url.pathname === '/api/sim/content/original-reel') return response(reel);
    return response({ detail: 'Not found' }, 404);
  });
});

afterEach(() => jest.restoreAllMocks());

const navigate = (label) => fireEvent.click(within(screen.getByRole('navigation', { name: 'Primary' })).getByRole('link', { name: label }));

test('loads the spotlight and suggestions from the API and adds no duplicate posts on paging', async () => {
  render(<App />);
  expect(await screen.findByRole('link', { name: /Kiara Sethi @kiara/ })).toBeInTheDocument();
  expect(await screen.findByRole('link', { name: 'View Aarav Sharma' })).toBeInTheDocument();
  expect(screen.queryByText('Archived fixture')).not.toBeInTheDocument();
  fireEvent.click(await screen.findByRole('button', { name: 'Load more posts' }));
  expect(await screen.findByText('Second post')).toBeInTheDocument();
  expect(screen.getAllByRole('article')).toHaveLength(2);
  expect(global.fetch.mock.calls.some(([url]) => url.includes('offset=1') && url.includes('through_id=14'))).toBe(true);
  expect(mergePages([first], [first, first, second])).toEqual([first, second]);
});

test('switches and persists the theme', async () => {
  render(<App />);
  fireEvent.click(screen.getByText('More', { selector: 'summary span' }));
  fireEvent.click(screen.getAllByRole('button', { name: 'Use dark theme' }).at(-1));
  expect(document.documentElement.dataset.theme).toBe('dark');
  expect(localStorage.getItem('dealsense-theme')).toBe('dark');
  await screen.findByText('8 likes');
});

test('historical aliases resolve to the canonical active profile', async () => {
  window.history.replaceState(null, '', '/creator/meera.glowlab');
  render(<App />);
  expect(await screen.findByText(kiara.bio)).toBeInTheDocument();
  expect(window.location.pathname).toBe('/creator/kiara.in.daylight');
  expect(screen.getByRole('button', { name: 'Follow' })).toBeDisabled();
  expect(screen.queryByText(/following$/)).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Reels' }));
  expect(screen.getAllByRole('link', { name: /Open video/ })).toHaveLength(1);
});

test('archived direct profiles render a not-found state', async () => {
  window.history.replaceState(null, '', '/creator/archived.fixture');
  render(<App />);
  expect(await screen.findByText('Creator not found')).toBeInTheDocument();
});

test('searches creators and opens the canonical profile from an alias result', async () => {
  render(<App />);
  navigate('Search');
  const input = screen.getByRole('searchbox', { name: 'Find creators' });
  fireEvent.change(input, { target: { value: 'meera.glowlab' } });
  fireEvent.click(await screen.findByRole('link', { name: /Kiara Sethi/ }));
  expect(await screen.findByRole('heading', { name: kiara.handle })).toBeInTheDocument();
  expect(window.location.pathname).toBe('/creator/kiara.in.daylight');
});

test('filters Explore with the supported creator niche parameter', async () => {
  render(<App />);
  navigate('Explore');
  const select = screen.getByRole('combobox', { name: 'Category' });
  await waitFor(() => expect(within(select).getByRole('option', { name: kiara.niche })).toBeInTheDocument());
  fireEvent.change(select, { target: { value: kiara.niche } });
  await waitFor(() => expect(global.fetch.mock.calls.some(([url]) =>
    new URL(url).searchParams.get('niche') === kiara.niche)).toBe(true));
});

test('interleaves Explore niches and keeps independent paging cursors without duplicates', async () => {
  window.history.replaceState(null, '', '/explore');
  const existingFetch = global.fetch;
  const food = { ...first, id: 22, creator: aarav, thumbnail_path: '/static/food.jpg', content_slug: 'food-photo', caption: 'Food photo' };
  const nextFood = { ...food, id: 23, thumbnail_path: '/static/next-food.jpg', content_slug: 'next-food', caption: 'Next food' };
  global.fetch = jest.fn((input, init) => {
    const { pathname, searchParams } = new URL(input);
    if (pathname !== '/api/sim/feed') return existingFetch(input, init);
    const niche = searchParams.get('niche');
    const secondPage = searchParams.get('offset') !== '0';
    const skincare = niche === kiara.niche;
    return response({
      items: skincare ? (secondPage ? [first, second] : [first, reel])
        : (secondPage ? [food, nextFood] : [food]),
      next_offset: skincare ? 2 : 1,
      through_id: skincare ? 14 : 31,
      has_more: !secondPage,
    });
  });
  render(<App />);
  const grid = document.querySelector('[aria-label="Explore posts"]');
  await waitFor(() => expect(within(grid).getAllByRole('link')).toHaveLength(3));
  expect(within(grid).getAllByRole('link').map((entry) => entry.dataset.niche))
    .toEqual([kiara.niche, aarav.niche, kiara.niche]);
  fireEvent.click(await screen.findByRole('button', { name: 'Load more posts' }));
  await waitFor(() => expect(within(grid).getAllByRole('link')).toHaveLength(5));
  expect(within(grid).getAllByRole('link').map((entry) => entry.dataset.contentId))
    .toEqual(['10', '22', '12', '23', '11']);
  const params = global.fetch.mock.calls.map(([url]) => new URL(url).searchParams);
  expect(params.some((q) => q.get('niche') === kiara.niche && q.get('offset') === '2' && q.get('through_id') === '14')).toBe(true);
  expect(params.some((q) => q.get('niche') === aarav.niche && q.get('offset') === '1' && q.get('through_id') === '31')).toBe(true);
});

test('hands off one stable creator context to Performance and Trust Radar', async () => {
  window.history.replaceState(null, '', '/creator/kiara.in.daylight');
  render(<App />);
  const entry = await screen.findByRole('link', { name: 'Business intelligence' });
  expect(screen.queryByRole('link', { name: /Trust Radar|Performance Intel/ })).not.toBeInTheDocument();
  fireEvent.click(entry);
  const workspace = await screen.findByRole('region', { name: 'DealSense AI workspace' });
  expect(within(workspace).getByRole('tab', { name: /Performance Intelligence/ })).toHaveAttribute('aria-selected', 'true');
  expect(within(workspace).getByLabelText('Creator Handle or ID *')).toHaveValue('ig_sim_2');
  fireEvent.click(within(workspace).getByRole('tab', { name: /Trust Radar/ }));
  expect(within(workspace).getByLabelText(/Creator Handle or ID/)).toHaveValue('ig_sim_2');
  await waitFor(() => expect(global.fetch.mock.calls.some(([url, options]) =>
    url.includes('/api/instagram/creators/ig_sim_2/analyze') && options.method === 'POST')).toBe(true));
});

test('opens a post modal, preserves comment text and ID, and excludes write controls', async () => {
  render(<App />);
  expect(await screen.findByRole('button', { name: 'Likes unavailable' })).toBeDisabled();
  const origin = screen.getByRole('link', { name: 'View comments (1)' });
  origin.focus();
  fireEvent.click(origin);
  const dialog = await screen.findByRole('dialog', { name: 'Post' });
  expect(await within(dialog).findByText(comment.author_handle)).toBeInTheDocument();
  expect(dialog.querySelector('[data-comment-id="98"] p').textContent).toBe(comment.text);
  expect(window.location.pathname).toBe('/post/original-photo');
  expect(global.fetch.mock.calls.every(([, options]) => !options?.method || options.method === 'GET')).toBe(true);
  fireEvent.click(within(dialog).getByRole('button', { name: 'Close post' }));
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  await waitFor(() => expect(origin).toHaveFocus());
});

test('a direct post uses missing-media fallback without hiding its caption', async () => {
  window.history.replaceState(null, '', '/post/original-photo');
  render(<App />);
  const image = await screen.findByRole('img', { name: first.caption });
  fireEvent.error(image);
  expect(await screen.findByRole('img', { name: 'Image unavailable' })).toBeInTheDocument();
  expect(screen.getByText('#skincare')).toBeInTheDocument();
});

test('reels have a real source and allow mute and playback state', async () => {
  window.history.replaceState(null, '', '/reels');
  render(<App />);
  const control = await screen.findByRole('button', { name: 'Play video' });
  const video = document.querySelector('video');
  expect(video.getAttribute('src')).toContain('/static/reel.mp4');
  const play = jest.spyOn(video, 'play').mockResolvedValue();
  await act(async () => { fireEvent.click(control); });
  expect(play).toHaveBeenCalledTimes(1);
  fireEvent.play(video);
  expect(screen.getByRole('button', { name: 'Pause video' })).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Unmute video' }));
  expect(screen.getByRole('button', { name: 'Mute video' })).toBeInTheDocument();
  expect(screen.getByRole('button', { name: /8 likes. Liking unavailable/ })).toBeDisabled();
  expect(screen.getByRole('button', { name: 'Saving unavailable' })).toBeDisabled();
  expect(screen.getByRole('link', { name: 'Open comments (1)' })).toHaveAttribute('href', '/post/original-reel');
  expect(screen.getByRole('button', { name: 'Previous reel' })).toBeDisabled();
});
