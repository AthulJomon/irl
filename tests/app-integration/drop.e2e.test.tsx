/**
 * Screen 3 against the real backend: drop by hand and by link (spec T6; Screen 3 AC1, AC3,
 * AC6, AC7, AC8).
 *
 * The test backend has no link reader configured (Pipeline task P3), so every new link takes the
 * "fill it in by hand" path, which is what the app must do when a link can't be read.
 */
import { fireEvent, screen, waitFor } from 'expo-router/testing-library';
import { dayOptions } from '@/lib/time';
import { API_URL, backend, nodeFetch, reseed, type Seed } from './liveApi';
import { renderLive } from './renderLive';

let seed: Seed;
beforeEach(() => {
  seed = reseed();
});

const T = { timeout: 25000 };
const disabled = (id: string) => screen.getByTestId(id).props.accessibilityState?.disabled;

const CITY = '/v1/events?bbox=77.3,12.7,77.9,13.25&when=any';

async function pendingTitles(): Promise<string[]> {
  const res = await nodeFetch(`${API_URL}/v1/admin/events?status=pending`, {
    headers: { 'X-Admin-Key': process.env.ADMIN_API_KEY ?? '' },
  });
  return JSON.parse(await res.text()).events.map((e: any) => e.title);
}

describe('Drop an event on the real backend', () => {
  it('needs sign-in', async () => {
    await renderLive({ url: '/drop' });
    expect(await screen.findByTestId('drop-signin', {}, T)).toBeTruthy();
  });

  it('by hand: the event is created as pending and stays off the map', async () => {
    await renderLive({ url: '/drop', token: seed.token });
    await fireEvent.press(await screen.findByTestId('mode-manual', {}, T));
    expect(disabled('drop-submit')).toBe(true);
    await fireEvent.changeText(screen.getByTestId('drop-name'), 'Terrace jam session');
    await fireEvent.press(screen.getByTestId(`day-${dayOptions()[1].key}`));
    await fireEvent.changeText(screen.getByTestId('drop-time'), '7:00 PM');
    await fireEvent.press(screen.getByTestId('cat-Music'));
    expect(disabled('drop-submit')).toBe(true);
    await fireEvent.press(screen.getByTestId('drop-place'));
    await fireEvent.changeText(await screen.findByTestId('venue-search', {}, T), 'toit');
    await fireEvent.press(await screen.findByTestId(`venue-${seed.venues.toit}`, {}, T));
    expect(disabled('drop-submit')).toBe(false);
    await fireEvent.press(screen.getByTestId('drop-submit'));
    expect(await screen.findByText('It’s on the map (pending)', {}, T)).toBeTruthy();
    expect(
      screen.getByText('Nearby people will be asked to confirm it. You earn a Scout point when it goes live.'),
    ).toBeTruthy();
    expect(await pendingTitles()).toContain('Terrace jam session');
    const onMap = (await backend('GET', CITY)).body.events.map((e: any) => e.title);
    expect(onMap).not.toContain('Terrace jam session');
  });

  it('a link the backend cannot read switches to filling it in by hand', async () => {
    await renderLive({ url: '/drop', token: seed.token });
    await fireEvent.changeText(await screen.findByTestId('drop-link', {}, T), 'https://example.com/events/new-thing');
    expect(await screen.findByTestId('drop-link-error', {}, T)).toHaveTextContent(/couldn’t read that link/);
    expect(screen.getByTestId('mode-manual')).toHaveProp('accessibilityState', expect.objectContaining({ selected: true }));
  });

  it('a link already on the map points to that event instead of a duplicate', async () => {
    await renderLive({ url: '/drop', token: seed.token });
    await fireEvent.changeText(
      await screen.findByTestId('drop-link', {}, T),
      'https://www.instagram.com/p/fixture-indie-gig/?utm_source=ig_web_copy_link',
    );
    expect(await screen.findByTestId('drop-existing', {}, T)).toHaveTextContent(/Already on the map/);
    await waitFor(() => expect(disabled('drop-submit')).toBe(true), T);
  });
});
