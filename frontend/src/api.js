const configuredApiUrl = process.env.REACT_APP_API_URL || 'http://127.0.0.1:8000';

export const API_BASE_URL = configuredApiUrl.replace(/\/+$/, '');

export function apiUrl(path) {
  return `${API_BASE_URL}/${path.replace(/^\/+/, '')}`;
}

export function resolveMediaUrl(path) {
  if (typeof path !== 'string' || !path) {
    return '';
  }
  if (/^https?:\/\//i.test(path)) {
    return path;
  }
  return `${API_BASE_URL}/${path.replace(/^\/+/, '')}`;
}

async function requestJson(path, options) {
  const response = await fetch(apiUrl(path), options);
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = typeof data?.detail === 'string' ? data.detail : '';
    const error = new Error(detail || 'Request failed (' + response.status + ').');
    error.status = response.status;
    throw error;
  }
  return data;
}

function expectArray(data, resource) {
  if (!Array.isArray(data)) {
    throw new Error(`The ${resource} response is not a list.`);
  }
  return data.filter((item) => item && typeof item === 'object' && !Array.isArray(item));
}

function normalizeComment(comment) {
  return {
    ...comment,
    author_handle: typeof comment.author_handle === 'string' ? comment.author_handle : 'community',
    text: typeof comment.text === 'string' ? comment.text : '',
  };
}

function normalizeCreator(creator) {
  return {
    ...creator,
    handle: typeof creator.handle === 'string' ? creator.handle : '',
    display_name: typeof creator.display_name === 'string' ? creator.display_name : '',
    niche: typeof creator.niche === 'string' ? creator.niche : '',
    avatar_url: typeof creator.avatar_url === 'string' ? creator.avatar_url : '',
    bio: typeof creator.bio === 'string' ? creator.bio : '',
  };
}

function normalizeContent(content) {
  const creator = content.creator && typeof content.creator === 'object' && !Array.isArray(content.creator)
    ? normalizeCreator(content.creator)
    : {};
  return {
    ...content,
    content_slug: typeof content.content_slug === 'string' ? content.content_slug : '',
    media_type: typeof content.media_type === 'string' ? content.media_type : 'post',
    thumbnail_path: typeof content.thumbnail_path === 'string' ? content.thumbnail_path : '',
    video_path: typeof content.video_path === 'string' ? content.video_path : null,
    caption: typeof content.caption === 'string' ? content.caption : '',
    likes: Number(content.likes) || 0,
    comments_count: Number(content.comments_count) || 0,
    creator,
    comments: Array.isArray(content.comments)
      ? content.comments
        .filter((comment) => comment && typeof comment === 'object' && !Array.isArray(comment))
        .map(normalizeComment)
      : [],
  };
}

function expectSession(data) {
  if (
    !data
    || typeof data !== 'object'
    || typeof data.access_token !== 'string'
    || typeof data.username !== 'string'
  ) {
    throw new Error('The authentication response is invalid.');
  }
  return data;
}

export async function fetchReadOnlyMode() {
  const health = await requestJson('/health');
  return health?.database_mode === 'postgresql' && health.read_only === true;
}

export function fetchFeed() {
  return requestJson('/api/sim/feed?demo_only=false&limit=500')
    .then((data) => expectArray(data, 'feed').map(normalizeContent));
}

export async function fetchFeedPage({ offset = 0, throughId, niche = '', videos = false, limit = 12, signal } = {}) {
  const params = new URLSearchParams({ demo_only: 'false', limit: String(limit), offset: String(offset), include_window: 'true' });
  if (throughId != null) params.set('through_id', throughId);
  if (niche) params.set('niche', niche);
  if (videos) params.set('videos', 'true');
  const data = await requestJson('/api/sim/feed?' + params, { signal });
  return { ...data, items: expectArray(data?.items, 'feed').map(normalizeContent) };
}

export function fetchContent(slug, signal) {
  return requestJson('/api/sim/content/' + encodeURIComponent(slug), { signal }).then(normalizeContent);
}

export function fetchSpotlight(signal) {
  return requestJson('/api/sim/spotlight', signal ? { signal } : undefined)
    .then((data) => expectArray(data, 'spotlight').map(normalizeCreator));
}

export function fetchActiveCreatorCount() {
  return requestJson('/api/sim/stats').then((data) => {
    if (!Number.isInteger(data?.active_creators) || data.active_creators < 0) {
      throw new Error('The active creator count is unavailable.');
    }
    return data.active_creators;
  });
}

export function fetchCreators(search = '', signal) {
  const params = new URLSearchParams({ limit: '120' });
  if (typeof search === 'string' && search.trim()) {
    params.set('search', search.trim());
  }
  return requestJson('/api/sim/creators?' + params, signal ? { signal } : undefined)
    .then((data) => expectArray(data, 'creator').map(normalizeCreator));
}

export function fetchCreatorProfile(handle, signal) {
  if (typeof handle !== 'string' || !handle.trim()) {
    return Promise.reject(new Error('A creator handle is required.'));
  }
  return requestJson('/api/sim/creators/' + encodeURIComponent(handle), signal ? { signal } : undefined)
    .then((data) => {
      if (!data || typeof data !== 'object' || Array.isArray(data)) {
        throw new Error('The creator profile response is invalid.');
      }
      return {
        ...normalizeCreator(data),
        contents: Array.isArray(data.contents)
          ? data.contents
            .filter((content) => content && typeof content === 'object' && !Array.isArray(content))
            .map(normalizeContent)
          : [],
      };
    });
}

export function demoLogin(username, password) {
  return requestJson('/api/sim/auth/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password }),
  }).then(expectSession);
}

export function demoRegister(username, email, password) {
  return requestJson('/api/sim/auth/register', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, email: email || null, password }),
  }).then(expectSession);
}

// ---------------------------------------------------------------------------
// DealSense AI (Phase 7 Integration)
// ---------------------------------------------------------------------------

export function fetchAiHealth(warmup = false) {
  const qs = warmup ? '?warmup=true' : '';
  return requestJson(`/api/instagram/health${qs}`);
}

export function fetchAiCreators({
  candidateSource = 'instagram_backend',
  niche = '',
  isDemo = null,
  search = '',
  page = null,
  pageSize = null,
  limit = 120,
} = {}) {
  const params = new URLSearchParams();
  if (candidateSource) {
    params.set('candidate_source', candidateSource);
  }
  if (typeof niche === 'string' && niche.trim()) {
    params.set('niche', niche.trim());
  }
  if (typeof isDemo === 'boolean') {
    params.set('is_demo', String(isDemo));
  }
  if (typeof search === 'string' && search.trim()) {
    params.set('search', search.trim());
  }
  if (page != null) {
    params.set('page', String(page));
  }
  if (pageSize != null) {
    params.set('page_size', String(pageSize));
  }
  if (limit != null && page == null && pageSize == null) {
    params.set('limit', String(limit));
  }
  const query = params.toString();
  return requestJson(`/api/instagram/creators${query ? `?${query}` : ''}`);
}

export function fetchCreatorPool({
  candidateSource = 'combined',
  niche = '',
  isDemo = null,
  search = '',
  page = 1,
  pageSize = 20,
} = {}) {
  const params = new URLSearchParams({
    candidate_source: candidateSource || 'combined',
    page: String(page || 1),
    page_size: String(pageSize || 20),
  });
  if (typeof niche === 'string' && niche.trim()) {
    params.set('niche', niche.trim());
  }
  if (typeof isDemo === 'boolean') {
    params.set('is_demo', String(isDemo));
  }
  if (typeof search === 'string' && search.trim()) {
    params.set('search', search.trim());
  }
  return requestJson(`/api/instagram/creator-pool?${params.toString()}`);
}

export function analyzeProductBrief(product) {
  return requestJson('/api/instagram/analyze-product', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(product),
  });
}

export function fetchCreatorRecommendations(payload) {
  return requestJson('/api/instagram/recommend', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}

export function fetchCreatorTrustAnalysis(handleOrId, weights = null, candidateSource = 'combined') {
  if (typeof handleOrId !== 'string' || !handleOrId.trim()) {
    return Promise.reject(new Error('A creator handle or ID is required.'));
  }
  const body = {
    candidate_source: candidateSource || 'combined',
    ...(weights ? { weights } : {}),
  };
  return requestJson(`/api/instagram/creators/${encodeURIComponent(handleOrId.trim())}/analyze`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
}

export function fetchCreatorPerformanceIntelligence(handleOrId, payload = {}) {
  if (typeof handleOrId !== 'string' || !handleOrId.trim()) {
    return Promise.reject(new Error('A creator handle or ID is required.'));
  }
  return requestJson(
    `/api/instagram/creators/${encodeURIComponent(handleOrId.trim())}/performance-intelligence`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    },
  );
}

export function fetchPerformanceIntelligencePool(payload = {}) {
  return requestJson('/api/instagram/performance-intelligence', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}

export function compareCreators(payload) {
  return requestJson('/api/instagram/compare', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}

export function optimizeCampaign(payload) {
  return requestJson('/api/instagram/optimize-campaign', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}
