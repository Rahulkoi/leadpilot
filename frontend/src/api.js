const API_BASE = import.meta.env.VITE_API_URL || '/api';

function formatErrorPayload(error) {
  const d = error.detail;
  if (typeof d === 'string') return d;
  if (Array.isArray(d)) {
    return d.map((x) => (typeof x.msg === 'string' ? x.msg : JSON.stringify(x))).join('; ');
  }
  if (d && typeof d === 'object') return JSON.stringify(d);
  return 'Request failed';
}

// Hydrate tokens SYNCHRONOUSLY at module load (before any component effect runs),
// so a page refresh never fires an unauthenticated request and bounces to login.
function hydrateFromStorage() {
  try {
    const raw = sessionStorage.getItem('leadpilot_auth') || localStorage.getItem('leadpilot_auth');
    if (raw) {
      const d = JSON.parse(raw);
      return { access: d.access_token || null, refresh: d.refresh_token || null };
    }
  } catch (e) { /* ignore */ }
  return { access: null, refresh: null };
}
const _initial = hydrateFromStorage();

let accessToken = _initial.access;
let refreshToken = _initial.refresh;
let onAuthError = null;
// Single-flight: when many calls 401 at once, share ONE refresh attempt.
let refreshPromise = null;

export function setTokens(access, refresh) {
  accessToken = access;
  refreshToken = refresh;
}

export function getTokens() {
  return { accessToken, refreshToken };
}

export function clearTokens() {
  accessToken = null;
  refreshToken = null;
  refreshPromise = null;
}

export function setOnAuthError(fn) {
  onAuthError = fn;
}

// Auth endpoints must never trigger the refresh→retry loop.
function isAuthPath(path) {
  return path.startsWith('/auth/');
}

async function doRefresh() {
  if (!refreshToken) return false;
  try {
    const res = await fetch(`${API_BASE}/auth/refresh`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: refreshToken }),
    });
    if (res.ok) {
      const data = await res.json();
      accessToken = data.access_token;
      if (data.refresh_token) refreshToken = data.refresh_token;
      return true;
    }
  } catch (e) {
    // network error — treat as refresh failure
  }
  return false;
}

// Returns a shared promise so concurrent 401s only refresh once.
function refreshAccessToken() {
  if (!refreshPromise) {
    refreshPromise = doRefresh().finally(() => { refreshPromise = null; });
  }
  return refreshPromise;
}

export async function api(path, options = {}) {
  const headers = {
    'Content-Type': 'application/json',
    ...options.headers,
  };
  if (accessToken) {
    headers['Authorization'] = `Bearer ${accessToken}`;
  }

  let res = await fetch(`${API_BASE}${path}`, { ...options, headers });

  // On 401 for a protected call, try ONE shared refresh, then retry once.
  if (res.status === 401 && refreshToken && !isAuthPath(path)) {
    const refreshed = await refreshAccessToken();
    if (refreshed) {
      headers['Authorization'] = `Bearer ${accessToken}`;
      res = await fetch(`${API_BASE}${path}`, { ...options, headers });
    } else {
      clearTokens();
      if (onAuthError) onAuthError();
      throw new Error('Your session expired — please sign in again.');
    }
  }

  if (!res.ok) {
    const error = await res.json().catch(() => ({ detail: 'Request failed' }));
    // A 401 on an auth path (e.g. bad refresh token / wrong password) → clean logout.
    if (res.status === 401 && !isAuthPath(path)) {
      clearTokens();
      if (onAuthError) onAuthError();
    }
    throw new Error(formatErrorPayload(error));
  }

  return res.json();
}
