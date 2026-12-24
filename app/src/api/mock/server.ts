import type { IrlApi, TokenGetter } from '../client';
import { ApiError } from '../errors';
import type {
  DropDraft,
  EventDetail,
  EventListItem,
  MeState,
  SignalType,
  User,
} from '../types';
import { buildFixtures, MOCK_VENUES, type MockEvent } from './fixtures';
import { distanceKm, inBBox, nearestLocality } from '@/lib/geo';
import { toIstIso, windowFor } from '@/lib/time';

/** Any phone works; this code always verifies in the mock. */
export const MOCK_OTP_CODE = '123456';

export interface MockOptions {
  /** Fake network delay in ms (default 250; tests pass 0). */
  latencyMs?: number;
  now?: () => Date;
}

/**
 * In-memory implementation of the irl. API contract, so the app can be built
 * and tested before the backend exists. It follows the contract's rules:
 * only live events are listed, signals are idempotent, a second flag is 409,
 * pending events 404 unless you dropped them, and so on.
 */
export function createMockApi(getToken: TokenGetter, opts: MockOptions = {}): IrlApi {
  const latency = opts.latencyMs ?? 250;
  const now = opts.now ?? (() => new Date());
  const events: MockEvent[] = buildFixtures(now());
  const users = new Map<string, User>(); // token -> user
  const signals = new Map<string, Set<SignalType>>(); // `${userId}:${eventId}`
  const flags = new Set<string>();
  const otpSends = new Map<string, number[]>();
  let seq = 1;

  const wait = () => (latency ? new Promise((r) => setTimeout(r, latency)) : Promise.resolve());

  function currentUser(required: true): User;
  function currentUser(required?: false): User | null;
  function currentUser(required = false): User | null {
    const token = getToken();
    const u = token ? users.get(token) ?? null : null;
    // A token from an earlier app session: accept it and make a user for it.
    if (token && !u) {
      const fresh: User = { id: `usr_${token.slice(-6)}`, display_name: null, scout_points: 0 };
      users.set(token, fresh);
      return fresh;
    }
    if (required && !u) throw new ApiError(401, 'not_signed_in', 'Sign in to do that.');
    return u;
  }

  function meFor(user: User | null, id: string): MeState | undefined {
    if (!user) return undefined;
    const s = signals.get(`${user.id}:${id}`) ?? new Set();
    return {
      going: s.has('going'),
      saved: s.has('saved'),
      confirmed: s.has('confirm'),
      flagged: flags.has(`${user.id}:${id}`),
    };
  }

  function listItem(e: MockEvent, user: User | null): EventListItem {
    const item: EventListItem = {
      id: e.id,
      title: e.title,
      category: e.category,
      vibe: e.vibe,
      starts_at: e.starts_at,
      ends_at: e.ends_at,
      location: e.location,
      locality: e.locality,
      going_count: e.going_count,
      trust_score: e.trust_score,
      rank: e.rank,
      source_summary: e.source_summary,
    };
    const me = meFor(user, e.id);
    if (me) item.me = { going: me.going, saved: me.saved };
    return item;
  }

  function find(id: string): MockEvent {
    const e = events.find((x) => x.id === id);
    if (!e) throw new ApiError(404, 'not_found', 'That event is not on the map.');
    return e;
  }

  function endOf(e: MockEvent): number {
    return e.ends_at ? new Date(e.ends_at).getTime() : new Date(e.starts_at).getTime() + 4 * 3600_000;
  }

  const api: IrlApi = {
    async requestOtp(phone) {
      await wait();
      if (!/^\+91\d{10}$/.test(phone)) throw new ApiError(400, 'bad_phone', 'Enter a 10-digit Indian mobile number.');
      const t = now().getTime();
      const recent = (otpSends.get(phone) ?? []).filter((x) => t - x < 10 * 60_000);
      if (recent.length >= 3) throw new ApiError(429, 'rate_limited', 'Too many codes. Try again in a few minutes.');
      otpSends.set(phone, [...recent, t]);
    },
    async verifyOtp(phone, code) {
      await wait();
      if (code !== MOCK_OTP_CODE) throw new ApiError(400, 'bad_code', 'That code is not right.');
      const token = `mock_${seq++}_${phone.slice(-4)}`;
      const user: User = { id: `usr_${phone.slice(-6)}`, display_name: null, scout_points: 0 };
      users.set(token, user);
      return { token, user };
    },
    async signInWithGoogle(idToken) {
      await wait();
      if (!idToken) throw new ApiError(400, 'bad_token', 'Google sign-in failed.');
      const token = `mock_${seq++}_g`;
      const user: User = { id: `usr_google_${seq}`, display_name: 'Google user', scout_points: 0 };
      users.set(token, user);
      return { token, user };
    },
    async getMe() {
      await wait();
      return currentUser(true);
    },

    async listEvents(q) {
      await wait();
      const user = currentUser();
      const when = q.when ?? 'tonight';
      const win = windowFor(when, now());
      const cats = q.category && q.category.length ? new Set(q.category) : null;
      const text = q.q?.trim().toLowerCase();
      const list = events
        .filter((e) => e.status === 'live')
        .filter((e) => inBBox(e.location, q.bbox))
        .filter((e) => new Date(e.starts_at).getTime() < win.to.getTime() && endOf(e) > win.from.getTime())
        .filter((e) => !cats || cats.has(e.category))
        .filter((e) => !text || e.title.toLowerCase().includes(text) || e.venue.name.toLowerCase().includes(text))
        .sort((a, b) => b.rank - a.rank)
        .slice(0, Math.min(q.limit ?? 200, 500))
        .map((e) => listItem(e, user));
      return { events: list, window: { from: toIstIso(win.from), to: toIstIso(win.to) } };
    },

    async getEvent(id, near) {
      await wait();
      const user = currentUser();
      const e = find(id);
      if ((e.status === 'pending' || e.status === 'flagged') && (!user || e.dropped_by !== user.id)) {
        throw new ApiError(404, 'not_found', 'That event is not on the map.');
      }
      const { source_urls: _u, dropped_by: _d, ...rest } = e;
      const detail: EventDetail = { ...rest, ...listItem(e, user) };
      const me = meFor(user, id);
      if (me) detail.me = me;
      if (near) detail.distance_km = Math.round(distanceKm(near, e.location) * 10) / 10;
      return detail;
    },

    async addSignal(id, type) {
      await wait();
      const user = currentUser(true);
      const e = find(id);
      const key = `${user.id}:${id}`;
      const set = signals.get(key) ?? new Set<SignalType>();
      if (type === 'confirm') {
        if (e.status !== 'pending') throw new ApiError(409, 'not_pending', 'Only pending events can be confirmed.');
        if (e.dropped_by === user.id) throw new ApiError(409, 'own_drop', 'You dropped this one.');
      }
      if (!set.has(type)) {
        set.add(type);
        if (type === 'going') e.going_count += 1;
      }
      signals.set(key, set);
      return { going_count: e.going_count, me: meFor(user, id)! };
    },

    async removeSignal(id, type) {
      await wait();
      const user = currentUser(true);
      const e = find(id);
      const set = signals.get(`${user.id}:${id}`);
      if (set?.has(type)) {
        set.delete(type);
        if (type === 'going') e.going_count = Math.max(0, e.going_count - 1);
      }
      return { going_count: e.going_count, me: meFor(user, id)! };
    },

    async flagEvent(id, reason, note) {
      await wait();
      const user = currentUser(true);
      find(id);
      if (note && note.length > 280) throw new ApiError(400, 'note_too_long', 'Keep the note under 280 characters.');
      if (!['not_happening', 'wrong_details', 'not_an_event', 'unsafe'].includes(reason)) {
        throw new ApiError(400, 'bad_reason', 'Pick a reason.');
      }
      const key = `${user.id}:${id}`;
      if (flags.has(key)) throw new ApiError(409, 'already_flagged', 'You already flagged this event.');
      flags.add(key);
    },

    async getSaved() {
      await wait();
      const user = currentUser(true);
      const t = now().getTime();
      const list = events
        .filter((e) => signals.get(`${user.id}:${e.id}`)?.has('saved'))
        .filter((e) => e.status === 'live' && endOf(e) > t)
        .sort((a, b) => a.starts_at.localeCompare(b.starts_at))
        .map((e) => listItem(e, user));
      return { events: list };
    },

    async searchVenues(q, near) {
      await wait();
      const text = q.trim().toLowerCase();
      if (!text) return [];
      const known = MOCK_VENUES.filter((v) => v.name.toLowerCase().includes(text) || v.locality.toLowerCase().includes(text)).map(
        (v) => ({ ...v, source: 'irl' as const }),
      );
      // Pretend geocoder result so "not a known venue" can be tried too.
      const centre = near ?? { lng: 77.6, lat: 12.97 };
      const geo = {
        name: q.trim(),
        address: `${q.trim()}, Bengaluru`,
        locality: nearestLocality(centre),
        location: centre,
        source: 'geocoder' as const,
      };
      return [...known, geo].slice(0, 10);
    },

    async previewDrop(url) {
      await wait();
      currentUser(true);
      const existing = events.find((e) => e.source_urls.includes(url));
      if (existing) {
        return {
          draft: draftFrom(existing),
          confidence: 0.95,
          existing_event_id: existing.id,
        };
      }
      // Links containing "fail" act like a post we couldn't read.
      if (/fail|could-not-read/i.test(url) || !/^https?:\/\//i.test(url)) {
        throw new ApiError(422, 'could_not_read', "We couldn't read that link.");
      }
      const start = new Date(now().getTime() + 3 * 24 * 3600_000);
      start.setUTCMinutes(0, 0, 0);
      return {
        draft: {
          title: 'Sunday flea market',
          category: 'Food',
          starts_at: toIstIso(start),
          ends_at: toIstIso(new Date(start.getTime() + 6 * 3600_000)),
          venue_name: 'Forum Grounds',
          locality: 'Koramangala',
          location: { lng: 77.628, lat: 12.936 },
          price_inr: 0,
        },
        confidence: 0.82,
        existing_event_id: null,
      };
    },

    async createDrop(body) {
      await wait();
      const user = currentUser(true);
      if (!body.title?.trim() || !body.category || !body.starts_at || (!body.venue_id && !body.venue)) {
        throw new ApiError(400, 'missing_fields', 'Add a name, day, time, category and place.');
      }
      if (body.source_url) {
        const existing = events.find((e) => e.source_urls.includes(body.source_url!));
        if (existing) return { event_id: existing.id, status: existing.status };
      }
      const known = body.venue_id ? MOCK_VENUES.find((v) => v.venue_id === body.venue_id) : null;
      const venue = known
        ? { id: known.venue_id, name: known.name, address: known.address, locality: known.locality, verified_host: false }
        : { id: `ven_new_${seq}`, name: body.venue!.name, address: null, locality: body.venue!.locality, verified_host: false };
      const location = known ? known.location : body.venue!.location;
      const id = `evt_drop_${seq++}`;
      events.push({
        id,
        title: body.title.trim(),
        category: body.category,
        vibe: null,
        starts_at: body.starts_at,
        ends_at: body.ends_at ?? null,
        location,
        locality: venue.locality,
        going_count: 0,
        trust_score: 0,
        rank: 0,
        source_summary: 'Dropped by a user · waiting for confirmations',
        price_inr: body.price_inr ?? null,
        crowd: null,
        status: 'pending',
        venue,
        sources: [{ platform: 'user', count: 1, summary: 'Dropped by a user', urls: body.source_url ? [body.source_url] : [], last_seen_at: toIstIso(now()) }],
        verification: null,
        dropped_by: user.id,
        source_urls: body.source_url ? [body.source_url] : [],
      });
      return { event_id: id, status: 'pending' };
    },

    async health() {
      return true;
    },
  };
  return api;
}

function draftFrom(e: MockEvent): DropDraft {
  return {
    title: e.title,
    category: e.category,
    starts_at: e.starts_at,
    ends_at: e.ends_at,
    venue_name: e.venue.name,
    locality: e.locality,
    location: e.location,
    price_inr: e.price_inr,
  };
}
