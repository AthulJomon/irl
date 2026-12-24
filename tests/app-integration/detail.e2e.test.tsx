/**
 * Screen 2 against the real backend: open detail, go, save and flag
 * (spec T6; Screen 2 AC1, AC3, AC4, AC6, AC7; Saved tab A7).
 */
import { fireEvent, screen, waitFor } from 'expo-router/testing-library';
import { Linking } from 'react-native';
import { FLAG_THANKS } from '@/components/FlagSheet';
import { backend, eventually, reseed, type Seed } from './liveApi';
import { renderLive } from './renderLive';

let seed: Seed;
beforeEach(() => {
  seed = reseed();
});

const T = { timeout: 25000 };

describe('Event detail on the real backend', () => {
  it('shows what the backend has for the event', async () => {
    await renderLive({ url: `/event/${seed.events.indie_gig}` });
    expect(await screen.findByTestId('detail-title', {}, T)).toHaveTextContent('Indie gig: three local bands');
    expect(screen.getByTestId('detail-tag')).toHaveTextContent('Music · Buzzing');
    expect(screen.getByTestId('detail-venue')).toHaveTextContent(/Toit-ish Taproom.*298 100 Feet Road.*₹300/);
    expect(screen.getByTestId('tile-going')).toHaveTextContent(/212/);
    expect(screen.queryByTestId('tile-distance')).toBeNull(); // no location shared
  });

  it('a free event reads Free, and an unknown price is hidden', async () => {
    await renderLive({ url: `/event/${seed.events.night_run}` });
    expect(await screen.findByTestId('detail-venue', {}, T)).toHaveTextContent(/Free/);
  });

  it('an unknown price is hidden', async () => {
    await renderLive({ url: `/event/${seed.events.food_walk}` });
    expect(await screen.findByTestId('detail-venue', {}, T)).not.toHaveTextContent(/Entry|Free/);
  });

  it('the source trail is grouped by platform and opens the original post', async () => {
    const open = jest.spyOn(Linking, 'openURL').mockResolvedValue(undefined);
    await renderLive({ url: `/event/${seed.events.indie_gig}` });
    expect(await screen.findByTestId('source-instagram', {}, T)).toBeTruthy();
    expect(screen.getByTestId('source-x')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('source-instagram'));
    expect(open).toHaveBeenCalledWith('https://instagram.com/p/fixture-indie-gig');
  });

  it('going and save on detail stay in sync with the map card and reach the backend', async () => {
    const r = await renderLive({ token: seed.token });
    await fireEvent.press(await screen.findByTestId('card-details', {}, T));
    await fireEvent.press(await screen.findByTestId('detail-going', {}, T));
    await waitFor(() => expect(screen.getByTestId('detail-going')).toHaveTextContent('You’re going ✓'), T);
    await fireEvent.press(screen.getByTestId('detail-save'));
    await waitFor(
      () => expect(screen.getByTestId('detail-save')).toHaveProp('accessibilityState', expect.objectContaining({ selected: true })),
      T,
    );
    await fireEvent.press(screen.getByTestId('back'));
    await waitFor(() => expect(r.getPathname()).toBe('/'), T);
    expect(screen.getByTestId('card-going')).toHaveTextContent('You’re going ✓');
    await eventually(async () => {
      const saved = await backend('GET', '/v1/me/saved', seed.token);
      expect(saved.body.events.map((e: any) => e.id)).toEqual([seed.events.indie_gig]);
    });
    await fireEvent.press(screen.getByTestId('tab-saved'));
    expect(await screen.findByTestId(`saved-${seed.events.indie_gig}`, {}, T)).toHaveTextContent(/Indie gig/);
  });

  it('flag asks for a reason, thanks the user, and the backend refuses a second flag', async () => {
    await renderLive({ url: `/event/${seed.events.board_games}`, token: seed.token });
    await fireEvent.press(await screen.findByTestId('flag-link', {}, T));
    await fireEvent.press(await screen.findByTestId('flag-not_happening', {}, T));
    expect(await screen.findByTestId('flag-done', {}, T)).toHaveTextContent(new RegExp(FLAG_THANKS));
    expect(screen.queryByTestId('flag-link')).toBeNull();
    const again = await backend('POST', `/v1/events/${seed.events.board_games}/flags`, seed.token, { reason: 'unsafe' });
    expect(again.status).toBe(409);
  });

  it('a pending event someone else dropped is not shown', async () => {
    await renderLive({ url: `/event/${seed.events.pending_drop}` });
    expect(await screen.findByText('This event isn’t on the map any more.', {}, T)).toBeTruthy();
  });
});
