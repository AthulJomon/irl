import type { IrlApi, TokenGetter } from './client';
import { ApiError } from './errors';
import { tokenRejected } from './session';
import type { EventsQuery, LngLatPoint, VenueSearchResult } from './types';

type FetchLike = typeof fetch;

const pt = (p: LngLatPoint) => `${p.lng},${p.lat}`;

/** Builds the query string for GET /v1/events exactly as the contract writes it. */
export function eventsQueryString(q: EventsQuery): string {
  const parts: string[] = [`bbox=${q.bbox.map((n) => +n.toFixed(5)).join(',')}`];
  parts.push(`when=${q.when ?? 'tonight'}`);
  for (const c of q.category ?? []) parts.push(`category=${encodeURIComponent(c)}`);
  if (q.q && q.q.trim()) parts.push(`q=${encodeURIComponent(q.q.trim())}`);
  if (q.near) parts.push(`near=${pt(q.near)}`);
  if (q.limit) parts.push(`limit=${q.limit}`);
  return parts.join('&');
}

export function createHttpApi(baseUrl: string, getToken: TokenGetter, fetchImpl: FetchLike = fetch): IrlApi {
  const root = baseUrl.replace(/\/+$/, '') + '/v1';

  async function call<T>(method: string, path: string, body?: unknown, timeoutMs = 15000): Promise<T> {
    const token = getToken();
    try {
      return await send<T>(method, path, body, timeoutMs, token);
    } catch (e) {
      // The stored sign-in was turned down (it expired or was revoked). Browsing needs no sign-in,
      // so forget the token and ask again without it. A call that does need sign-in then fails
      // with 401 not_signed_in, which the screens already handle.
      if (token && e instanceof ApiError && e.status === 401 && e.code === 'invalid_token') {
        tokenRejected();
        return send<T>(method, path, body, timeoutMs, null);
      }
      throw e;
    }
  }

  async function send<T>(method: string, path: string, body: unknown, timeoutMs: number, token: string | null): Promise<T> {
    const headers: Record<string, string> = { Accept: 'application/json' };
    if (body !== undefined) headers['Content-Type'] = 'application/json';
    if (token) headers.Authorization = `Bearer ${token}`;

    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    let res: Response;
    try {
      res = await fetchImpl(root + path, {
        method,
        headers,
        body: body === undefined ? undefined : JSON.stringify(body),
        signal: controller.signal,
      });
    } catch (e) {
      throw new ApiError(0, 'network', 'Could not reach irl. Check your connection.');
    } finally {
      clearTimeout(timer);
    }
    const text = await res.text();
    const json = text ? safeJson(text) : null;
    if (!res.ok) {
      const code = (json && typeof json.error === 'string' && json.error) || `http_${res.status}`;
      const message = (json && typeof json.message === 'string' && json.message) || 'Something went wrong.';
      throw new ApiError(res.status, code, message);
    }
    return json as T;
  }

  return {
    requestOtp: async (phone) => {
      await call('POST', '/auth/otp/request', { phone });
    },
    verifyOtp: (phone, code) => call('POST', '/auth/otp/verify', { phone, code }),
    signInWithGoogle: (id_token) => call('POST', '/auth/google', { id_token }),
    getMe: () => call('GET', '/me'),

    listEvents: (q) => call('GET', `/events?${eventsQueryString(q)}`),
    getEvent: (id, near) => call('GET', `/events/${encodeURIComponent(id)}${near ? `?near=${pt(near)}` : ''}`),
    addSignal: (id, type) => call('PUT', `/events/${encodeURIComponent(id)}/signals/${type}`),
    removeSignal: (id, type) => call('DELETE', `/events/${encodeURIComponent(id)}/signals/${type}`),
    flagEvent: async (id, reason, note) => {
      await call('POST', `/events/${encodeURIComponent(id)}/flags`, note ? { reason, note } : { reason });
    },
    getSaved: () => call('GET', '/me/saved'),

    searchVenues: async (q, near) => {
      const res = await call<{ venues: VenueSearchResult[] } | VenueSearchResult[]>(
        'GET',
        `/venues/search?q=${encodeURIComponent(q)}${near ? `&near=${pt(near)}` : ''}`,
      );
      // The backend wraps results as { "venues": [...] }.
      return Array.isArray(res) ? res : res?.venues ?? [];
    },
    // The server gives up at 10 s; allow a little more for the network.
    previewDrop: (url) => call('POST', '/drops/preview', { url }, 12000),
    createDrop: (body) => call('POST', '/drops', body),

    health: async () => {
      try {
        await call('GET', '/health');
        return true;
      } catch {
        return false;
      }
    },
  };
}

function safeJson(text: string): any {
  try {
    return JSON.parse(text);
  } catch {
    return null;
  }
}
