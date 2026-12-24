/**
 * Helpers for the app end-to-end tests: a real HTTP client for the app, the seed data, and the
 * sign-in code the dev server writes to its log.
 *
 * React Native's Jest setup replaces fetch with a stub, so the app's HTTP client is given a small
 * fetch built on Node's own http module instead. Everything else is the app's real code.
 */
import { execFileSync } from 'child_process';
import * as fs from 'fs';
import * as http from 'http';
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

export function nodeFetch(url: string, init: FetchInit = {}): Promise<any> {
  return new Promise((resolve, reject) => {
    if (process.env.E2E_DEBUG) process.stdout.write(`${Date.now() % 100000} >> ${init.method ?? "GET"} ${url} ${JSON.stringify(init.headers)} body=${init.body === undefined ? "none" : JSON.stringify(init.body)}\n`);
    const req = http.request(url, { method: init.method ?? 'GET', headers: init.headers, agent: false }, (res) => {
      const chunks: Buffer[] = [];
      res.on('data', (c) => chunks.push(c));
      res.on('end', () => {
        const text = Buffer.concat(chunks).toString('utf8');
        const status = res.statusCode ?? 0;
        if (process.env.E2E_DEBUG) process.stdout.write(`${Date.now() % 100000} << ${status} ${url}\n`);
        resolve({ ok: status >= 200 && status < 300, status, text: async () => text, json: async () => JSON.parse(text) });
      });
    });
    if (process.env.E2E_DEBUG) {
      const t0 = Date.now();
      req.on('socket', (sock) => {
        process.stdout.write(`   socket +${Date.now() - t0}\n`);
        sock.on('connect', () => process.stdout.write(`   connect +${Date.now() - t0}\n`));
      });
      req.on('response', () => process.stdout.write(`   response +${Date.now() - t0}\n`));
    }
    req.on('error', reject);
    init.signal?.addEventListener('abort', () => req.destroy(new Error('aborted')));
    if (init.body) req.write(init.body);
    req.end();
  });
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
