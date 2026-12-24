/**
 * Helpers for the app end-to-end tests: a real HTTP client for the app, the seed data, and the
 * sign-in code the dev server writes to its log.
 *
 * React Native's Jest setup replaces fetch with a stub, so the app's HTTP client is given a small
 * fetch that calls curl instead. Everything else is the app's real code.
 */
import { execFileSync } from 'child_process';
import * as fs from 'fs';
import * as path from 'path';
import { getApiToken } from '@/api';
import { createHttpApi } from '@/api/http';

export const API_URL = process.env.IRL_API_URL ?? 'http://127.0.0.1:8765';
const ROOT = path.resolve(__dirname, '../..');
const SEED_FILE = path.join(__dirname, '.seed.json');

export interface Seed {
  events: Record<string, string>;
  venues: Record<string, string>;
  token: string;
  dropper_token: string;
  phone_local: string;
}

/** Empty the test database and load the Bengaluru fixtures again (tests/fixtures). */
export function reseed(): Seed {
  const python = process.env.IRL_PYTHON ?? 'python3';
  execFileSync(python, [path.join(ROOT, 'tests/scripts/seed_live.py'), '--out', SEED_FILE], {
    cwd: path.join(ROOT, 'backend'),
    stdio: 'pipe',
  });
  return JSON.parse(fs.readFileSync(SEED_FILE, 'utf8'));
}

type FetchInit = { method?: string; headers?: Record<string, string>; body?: string; signal?: AbortSignal };

/**
 * A fetch for the app's HTTP client, made with curl in a child process.
 *
 * Inside the React Native Jest environment, sockets opened from the test process were sometimes
 * not serviced for many seconds while screens rendered, which made the tests flaky. Running each
 * request through curl sidesteps that; a request to the local test server takes a few ms.
 */
export function nodeFetch(url: string, init: FetchInit = {}): Promise<any> {
  const args = ['-s', '-S', '-X', init.method ?? 'GET', '-w', '\n%{http_code}', '--max-time', '15'];
  for (const [k, v] of Object.entries(init.headers ?? {})) args.push('-H', `${k}: ${v}`);
  if (init.body !== undefined) args.push('--data-binary', '@-');
  args.push(url);
  try {
    const out = execFileSync('curl', args, { input: init.body ?? '', encoding: 'utf8' });
    const cut = out.lastIndexOf('\n');
    const text = out.slice(0, cut);
    const status = Number(out.slice(cut + 1));
    if (process.env.E2E_DEBUG) process.stdout.write(`${init.method ?? 'GET'} ${url} -> ${status}\n`);
    return Promise.resolve({
      ok: status >= 200 && status < 300,
      status,
      text: async () => text,
      json: async () => JSON.parse(text),
    });
  } catch (e) {
    return Promise.reject(e);
  }
}

/** The app's own HTTP API client, pointed at the live backend. */
export function liveApi() {
  return createHttpApi(API_URL, getApiToken, nodeFetch as unknown as typeof fetch);
}

/** Calls the backend directly, to check what the app did. */
export async function backend(method: string, p: string, token?: string, body?: unknown) {
  const headers: Record<string, string> = { Accept: 'application/json' };
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  const res = await nodeFetch(API_URL + p, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
  const text = await res.text();
  return { status: res.status as number, body: text ? JSON.parse(text) : null };
}

/** The newest sign-in code the dev server "sent" to this phone (ENV=dev logs it). */
export function lastCodeFor(phoneLocal: string): string | null {
  const log = fs.readFileSync(process.env.IRL_API_LOG ?? '/tmp/irl-e2e-api.log', 'utf8');
  const matches = [...log.matchAll(new RegExp(`\\+91${phoneLocal}: (\\d{6}) is your irl\\. sign-in code`, 'g'))];
  return matches.length ? matches[matches.length - 1][1] : null;
}

/** Retry an async check until it passes (the app sends its requests in the background). */
export async function eventually(check: () => Promise<void>, timeoutMs = 25000): Promise<void> {
  const until = Date.now() + timeoutMs;
  for (;;) {
    try {
      await check();
      return;
    } catch (e) {
      if (Date.now() > until) throw e;
      await new Promise((r) => setTimeout(r, 200));
    }
  }
}
