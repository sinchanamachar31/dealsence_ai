import { accountRequest } from '../community/accounts';

let renewal;
function renewCore() {
  if (!renewal) {
    const refresh = async () => {
      const base = '/api/accounts/core/';
      try { return await accountRequest(base+'session'); }
      catch (error) { if(error.status!==401) throw error; }
      const {csrf} = await accountRequest(base+'csrf',{method:'POST'});
      return accountRequest(base+'refresh',{method:'POST',csrf});
    };
    renewal = (navigator.locks ? navigator.locks.request('dealsense-refresh-core',refresh) : refresh())
      .finally(()=>{renewal=null;});
  }
  return renewal;
}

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

  if (path.startsWith('/api/enterprise/')) {
    options = {...options, credentials:'include'};
    if (options.method && options.method !== 'GET') {
      const session = await accountRequest('/api/accounts/core/session').catch(error=>{
        if(error.status!==401) throw error;
        return renewCore();
      });
      headers.set('X-CSRF-Token', session.csrf);
      headers.set('X-DealSense-Intent', 'account-action');
    }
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

  if (response.status===401 && path.startsWith('/api/enterprise/') && !options.method && !options.renewed) {
    const session = await renewCore().catch(()=>null);
    if(session) return apiRequest(path,{...options,renewed:true});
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
    if (!options.quiet) notifyToast(message);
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
