/**
 * Works out which API the app talks to: the in-app stand-in (mock) or the real irl. backend.
 *
 * Pure and dependency free, so it is easy to test. `config.ts` feeds it the EXPO_PUBLIC_*
 * values and the Expo dev server's address.
 *
 * Rules:
 * - The stand-in is the default. Only EXPO_PUBLIC_USE_MOCK_API=false switches to the real backend.
 * - EXPO_PUBLIC_API_URL is the backend's base address. Spaces, trailing slashes and a trailing
 *   `/v1` are dropped, because the client adds `/v1` itself.
 * - With no address, the real backend is looked for at http://localhost:8000.
 * - In development, `localhost` on a phone means the phone itself. When the Expo dev server runs on
 *   a LAN address (for example 192.168.1.10:8081), `localhost` and `127.0.0.1` are swapped for that
 *   address so a phone on the same Wi-Fi reaches the backend on the computer.
 * - An address that isn't http(s) can't work, so the app stays on the stand-in and says why in
 *   `warning`, rather than failing every request.
 */

export type ApiMode = 'mock' | 'real';

export interface ApiEnv {
  /** EXPO_PUBLIC_USE_MOCK_API */
  useMock?: string;
  /** EXPO_PUBLIC_API_URL */
  apiUrl?: string;
}

export interface ApiSettings {
  mode: ApiMode;
  useMockApi: boolean;
  /** Base address without `/v1`. Set in both modes, used only in real mode. */
  apiUrl: string;
  /** Why the app fell back to the stand-in, when it did. */
  warning: string | null;
}

export const DEFAULT_API_URL = 'http://localhost:8000';

const URL_PATTERN = /^(https?:\/\/)([^/:?#\s]+)(:\d+)?(\/[^\s]*)?$/i;
const LOOPBACK_HOSTS = new Set(['localhost', '127.0.0.1']);
const IPV4 = /^\d{1,3}(\.\d{1,3}){3}$/;

/** Drops spaces, trailing slashes and a trailing `/v1`. */
export function normalizeApiUrl(raw: string): string {
  let url = raw.trim();
  url = url.replace(/\/+$/, '');
  url = url.replace(/\/v1$/i, '');
  return url.replace(/\/+$/, '');
}

/** The host part of Expo's `hostUri` (e.g. "192.168.1.10:8081"), when it is a LAN IPv4 address. */
export function devServerIp(hostUri?: string | null): string | null {
  if (!hostUri) return null;
  const host = hostUri.trim().split('/')[0].split(':')[0];
  if (!IPV4.test(host) || LOOPBACK_HOSTS.has(host)) return null;
  return host;
}

export function resolveApiSettings(env: ApiEnv, hostUri?: string | null): ApiSettings {
  const useMock = (env.useMock ?? 'true').trim().toLowerCase() !== 'false';
  let apiUrl = normalizeApiUrl(env.apiUrl ?? '') || DEFAULT_API_URL;

  const match = URL_PATTERN.exec(apiUrl);
  if (match) {
    const [, scheme, host, port = '', path = ''] = match;
    const lanIp = devServerIp(hostUri);
    if (lanIp && LOOPBACK_HOSTS.has(host.toLowerCase())) {
      apiUrl = `${scheme}${lanIp}${port}${path}`;
    }
  }

  if (useMock) {
    return { mode: 'mock', useMockApi: true, apiUrl, warning: null };
  }
  if (!match) {
    return {
      mode: 'mock',
      useMockApi: true,
      apiUrl,
      warning:
        `EXPO_PUBLIC_API_URL "${apiUrl}" isn't an http:// or https:// address, ` +
        'so the app is using the stand-in API. See docs/SETUP.md.',
    };
  }
  return { mode: 'real', useMockApi: false, apiUrl, warning: null };
}
