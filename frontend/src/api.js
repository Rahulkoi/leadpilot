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

let accessToken = null;
let refreshToken = null;
let onAuthError = null;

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
}

export function setOnAuthError(fn) {
  onAuthError = fn;
}

async function refreshAccessToken() {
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
      return true;
    }
  } catch (e) {
    console.error('Token refresh failed:', e);
  }
  return false;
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

  // Try refresh on 401
  if (res.status === 401 && refreshToken) {
    const refreshed = await refreshAccessToken();
    if (refreshed) {
      headers['Authorization'] = `Bearer ${accessToken}`;
      res = await fetch(`${API_BASE}${path}`, { ...options, headers });
    } else {
      clearTokens();
      if (onAuthError) onAuthError();
      throw new Error('Session expired');
    }
  }

  if (!res.ok) {
    const error = await res.json().catch(() => ({ detail: 'Request failed' }));
    throw new Error(formatErrorPayload(error));
  }

  return res.json();
}
