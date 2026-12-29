// Thin client for the LENTA Media Server REST API (same origin, cookie session).

export class ApiError extends Error {
  constructor(status, message, reason = '') { super(message); this.status = status; this.reason = reason; }
}

async function request(method, path, body) {
  const opts = { method, credentials: 'same-origin', headers: {} };
  if (body instanceof Blob) {                  // a file sent as it is (subtitle upload)
    opts.headers['Content-Type'] = 'application/octet-stream';
    opts.body = body;
  } else if (body !== undefined) {
    opts.headers['Content-Type'] = 'application/json';
    opts.body = JSON.stringify(body);
  }
  let res;
  try {
    res = await fetch(path, opts);
  } catch {
    throw new ApiError(0, "Can't reach the LENTA server. Check that it is running and you are on the same network.");
  }
  const text = await res.text();
  let data = null;
  try { data = text ? JSON.parse(text) : null; } catch { data = text; }
  if (!res.ok) {
    let msg = (data && data.detail) || `Request failed (${res.status})`;
    if (Array.isArray(msg)) msg = msg.map(d => d.msg).join('; ');
    if (res.status === 401 && !path.startsWith('/api/auth/login')) window.dispatchEvent(new CustomEvent('lenta:signedout'));
    throw new ApiError(res.status, msg, res.headers.get('X-LENTA-Reason') || '');     // why, in one word, for whoever is told (1.37.0)
  }
  return data;
}

export const api = {
  get: (p) => request('GET', p),
  post: (p, b = {}) => request('POST', p, b),
  put: (p, b = {}) => request('PUT', p, b),
  patch: (p, b = {}) => request('PATCH', p, b),
  del: (p) => request('DELETE', p),
  send: (p, blob) => request('POST', p, blob),
};
