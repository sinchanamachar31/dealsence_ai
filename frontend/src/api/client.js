const configuredApiUrl = process.env.REACT_APP_API_URL || 'http://127.0.0.1:8000';
export const API_BASE_URL = configuredApiUrl.replace(/\/+$/, '');

export function resolveMediaUrl(path) {
  if (typeof path !== 'string' || !path) {
    return '';
  }
  if (/^https?:\/\//i.test(path)) {
    return path;
  }
  return `${API_BASE_URL}/${path.replace(/^\/+/, '')}`;
}

export class ApiError extends Error {
  constructor(message, status = 0) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

export function notifyToast(message, severity = 'error') {
  if (typeof window !== 'undefined') {
    window.dispatchEvent(
      new CustomEvent('dealsense:toast', { detail: { message, severity } }),
    );
  }
}

function formatDetail(detail) {
  if (typeof detail === 'string') {
    return detail;
  }
  if (Array.isArray(detail)) {
    return detail.map((item) => item?.msg || 'Invalid value').join('; ');
  }
  return '';
}

export async function apiRequest(path, options = {}) {
  const headers = new Headers(options.headers || {});
  const hasBody = options.body !== undefined && options.body !== null;
  if (hasBody && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }

  let response;
  try {
    response = await fetch(`${API_BASE_URL}/${path.replace(/^\/+/, '')}`, {
      ...options,
      headers,
    });
  } catch (error) {
    const apiError = new ApiError(error?.message || 'The API could not be reached.');
    notifyToast(apiError.message);
    throw apiError;
  }

  let payload = null;
  try {
    payload = await response.json();
  } catch (error) {
    if (response.ok) {
      payload = null;
    }
  }

  if (!response.ok) {
    const message = formatDetail(payload?.detail)
      || payload?.message
      || `Request failed (${response.status}).`;
    const apiError = new ApiError(message, response.status);
    notifyToast(message);
    throw apiError;
  }

  return payload;
}

export const apiGet = (path, options = {}) => apiRequest(path, options);

export const apiPost = (path, body, options = {}) => apiRequest(path, {
  ...options,
  method: 'POST',
  body: JSON.stringify(body),
});
