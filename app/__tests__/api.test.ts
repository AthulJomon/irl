import { ApiError } from '@/api/errors';
import { createHttpApi, eventsQueryString } from '@/api/http';
import { createMockApi, MOCK_OTP_CODE } from '@/api/mock/server';
import { CITY_BBOX } from '@/lib/geo';
import { istDate } from '@/lib/time';

describe('HTTP client follows the API contract', () => {
  it('builds GET /v1/events query strings', () => {
    expect(
      eventsQueryString({ bbox: [77.5, 12.9, 77.7, 13.0], when: 'weekend', category: ['Music', 'Food'], q: ' gig ', near: { lng: 77.6, lat: 12.97 } }),
    ).toBe('bbox=77.5,12.9,77.7,13&when=weekend&category=Music&category=Food&q=gig&near=77.6,12.97');
    expect(eventsQueryString({ bbox: [1, 2, 3, 4] })).toBe('bbox=1,2,3,4&when=tonight');
  });

  it('sends the bearer token and maps error bodies', async () => {
    const fetchMock = jest.fn(async () => ({
      ok: false,
      status: 409,
      text: async () => JSON.stringify({ error: 'already_flagged', message: 'You already flagged this event.' }),
    })) as unknown as typeof fetch;
    const api = createHttpApi('https://api.example.test/', () => 'tok123', fetchMock);
    await expect(api.flagEvent('evt_1', 'unsafe')).rejects.toMatchObject({ status: 409, code: 'already_flagged' });
    const [url, init] = (fetchMock as jest.Mock).mock.calls[0];
    expect(url).toBe('https://api.example.test/v1/events/evt_1/flags');
    expect(init.method).toBe('POST');
    expect(init.headers.Authorization).toBe('Bearer tok123');
    expect(JSON.parse(init.body)).toEqual({ reason: 'unsafe' });
  });

  it('unwraps venue search results from { venues: [...] }', async () => {
    const venues = [{ name: 'Toit', address: null, locality: 'Indiranagar', location: { lng: 77.64, lat: 12.98 }, source: 'irl' }];
    const fetchMock = jest.fn(async () => ({ ok: true, status: 200, text: async () => JSON.stringify({ venues }) })) as unknown as typeof fetch;
    const api = createHttpApi('https://api.example.test', () => null, fetchMock);
    await expect(api.searchVenues('toit')).resolves.toEqual(venues);
  });

  it('uses PUT and DELETE for signals', async () => {
    const fetchMock = jest.fn(async () => ({ ok: true, status: 200, text: async () => '{"going_count":1,"me":{"going":true,"saved":false}}' })) as unknown as typeof fetch;
    const api = createHttpApi('https://api.example.test', () => null, fetchMock);
    await api.addSignal('e1', 'going');
    await api.removeSignal('e1', 'saved');
    const calls = (fetchMock as jest.Mock).mock.calls;
    expect(calls[0][0]).toBe('https://api.example.test/v1/events/e1/signals/going');
    expect(calls[0][1].method).toBe('PUT');
    expect(calls[0][1].headers.Authorization).toBeUndefined();
    expect(calls[1][1].method).toBe('DELETE');
  });
});

describe('mock API keeps the contract rules', () => {
  const now = () => istDate(2026, 11, 24, 18, 5); // Wed evening
  let token: string | null = null;
  const api = createMockApi(() => token, { latencyMs: 0, now });

  beforeEach(() => {
    token = null;
  });

  async function signIn() {
    const res = await api.verifyOtp('+919876543210', MOCK_OTP_CODE);
    token = res.token;
  }

  it('lists only live events in the window, sorted by rank', async () => {
    const { events } = await api.listEvents({ bbox: CITY_BBOX, when: 'tonight' });
    expect(events.length).toBeGreaterThan(0);
    expect(events.map((e) => e.id)).not.toContain('evt_pending_drop');
    expect(events.map((e) => e.id)).not.toContain('evt_flagged');
    expect(events.map((e) => e.id)).not.toContain('evt_run_club'); // Saturday
    const ranks = events.map((e) => e.rank);
    expect([...ranks].sort((a, b) => b - a)).toEqual(ranks);
    expect(events[0].me).toBeUndefined();
  });

  it('filters by category, text and box', async () => {
    const music = await api.listEvents({ bbox: CITY_BBOX, when: 'any', category: ['Music'] });
    expect(music.events.every((e) => e.category === 'Music')).toBe(true);
    const q = await api.listEvents({ bbox: CITY_BBOX, when: 'any', q: 'pottery' });
    expect(q.events.map((e) => e.id)).toEqual(['evt_pottery']);
    const empty = await api.listEvents({ bbox: [0, 0, 1, 1], when: 'any' });
    expect(empty.events).toEqual([]);
  });

  it('needs sign-in for signals and makes them idempotent', async () => {
    await expect(api.addSignal('evt_indie_gig', 'going')).rejects.toBeInstanceOf(ApiError);
    await signIn();
    const a = await api.addSignal('evt_indie_gig', 'going');
    const b = await api.addSignal('evt_indie_gig', 'going');
    expect(b.going_count).toBe(a.going_count);
    const c = await api.removeSignal('evt_indie_gig', 'going');
    expect(c.going_count).toBe(a.going_count - 1);
    expect(c.me.going).toBe(false);
  });

  it('allows one flag per user', async () => {
    await signIn();
    await api.flagEvent('evt_open_mic', 'not_happening');
    await expect(api.flagEvent('evt_open_mic', 'unsafe')).rejects.toMatchObject({ status: 409 });
  });

  it('returns 404 for pending events unless you dropped them', async () => {
    await expect(api.getEvent('evt_pending_drop')).rejects.toMatchObject({ status: 404 });
    await signIn();
    const { event_id, status } = await api.createDrop({
      title: 'Terrace jam',
      category: 'Music',
      starts_at: '2026-12-25T20:00:00+05:30',
      venue: { name: 'My terrace', location: { lng: 77.64, lat: 12.97 }, locality: 'Indiranagar' },
    });
    expect(status).toBe('pending');
    const mine = await api.getEvent(event_id);
    expect(mine.status).toBe('pending');
  });

  it('links a duplicate drop link to the existing event', async () => {
    await signIn();
    const p = await api.previewDrop('https://instagram.com/p/example-gig');
    expect(p.existing_event_id).toBe('evt_indie_gig');
    const again = await api.createDrop({
      title: 'Indie gig',
      category: 'Music',
      starts_at: '2026-12-24T20:30:00+05:30',
      venue_id: 'ven_loft',
      source_url: 'https://instagram.com/p/example-gig',
    });
    expect(again).toEqual({ event_id: 'evt_indie_gig', status: 'live' });
    await expect(api.previewDrop('https://example.com/fail')).rejects.toMatchObject({ status: 422, code: 'could_not_read' });
  });

  it('adds distance only when near is sent', async () => {
    const without = await api.getEvent('evt_indie_gig');
    expect(without.distance_km).toBeUndefined();
    const withNear = await api.getEvent('evt_indie_gig', { lng: 77.6, lat: 12.97 });
    expect(withNear.distance_km).toBeGreaterThan(0);
  });
});
