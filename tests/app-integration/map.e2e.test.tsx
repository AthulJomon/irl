/**
 * Screen 1 against the real backend: browse and filter, go, and open details
 * (spec T6; Screen 1 AC1, AC4 to AC7, AC9, AC10).
 */
import { fireEvent, screen, waitFor } from 'expo-router/testing-library';
import { backend, eventually, lastCodeFor, reseed, type Seed } from './liveApi';
import { renderLive } from './renderLive';

let seed: Seed;
beforeEach(() => {
  seed = reseed();
});

const selected = expect.objectContaining({ selected: true });
const T = { timeout: 25000 };

describe('Map on the real backend', () => {
  it('opens on Tonight and All, showing live events only', async () => {
    await renderLive();
    const e = seed.events;
    expect(await screen.findByTestId(`pin-${e.indie_gig}`, {}, T)).toBeTruthy();
    expect(screen.getByTestId('when-tonight')).toHaveProp('accessibilityState', selected);
    expect(screen.getByTestId('chip-All')).toHaveProp('accessibilityState', selected);
    expect(screen.getByTestId(`pin-${e.night_run}`)).toBeTruthy();
    expect(screen.getByTestId(`pin-${e.food_walk}`)).toBeTruthy();
    for (const hidden of ['pending_drop', 'ended_brunch', 'flagged_party', 'sketch_walk']) {
      expect(screen.queryByTestId(`pin-${e[hidden]}`)).toBeNull();
    }
  });

  it('pins show the going count from the backend, and the top event is selected', async () => {
    await renderLive();
    expect(await screen.findByTestId(`pin-${seed.events.indie_gig}`, {}, T)).toHaveTextContent('212');
    expect(screen.getByTestId('card-title')).toHaveTextContent('Indie gig: three local bands');
    expect(screen.getByTestId('card-going-count')).toHaveTextContent('212 going');
  });

  it('a category chip refreshes the pins', async () => {
    await renderLive();
    await screen.findByTestId(`pin-${seed.events.indie_gig}`, {}, T);
    await fireEvent.press(screen.getByTestId('chip-Food'));
    await waitFor(() => expect(screen.queryByTestId(`pin-${seed.events.indie_gig}`)).toBeNull(), T);
    expect(screen.getByTestId(`pin-${seed.events.food_walk}`)).toBeTruthy();
  });

  it('Anytime shows the event 8 days out', async () => {
    await renderLive();
    await screen.findByTestId(`pin-${seed.events.indie_gig}`, {}, T);
    expect(screen.queryByTestId(`pin-${seed.events.sketch_walk}`)).toBeNull();
    await fireEvent.press(screen.getByTestId('when-any'));
    expect(await screen.findByTestId(`pin-${seed.events.sketch_walk}`, {}, T)).toBeTruthy();
  });

  it('search filters on title and venue', async () => {
    await renderLive();
    await screen.findByTestId(`pin-${seed.events.indie_gig}`, {}, T);
    await fireEvent.changeText(screen.getByTestId('search'), 'Cubbon');
    await waitFor(() => expect(screen.queryByTestId(`pin-${seed.events.indie_gig}`)).toBeNull(), T);
    expect(screen.getByTestId(`pin-${seed.events.night_run}`)).toBeTruthy();
  });

  it('shows the empty message when nothing matches', async () => {
    await renderLive();
    await screen.findByTestId(`pin-${seed.events.indie_gig}`, {}, T);
    await fireEvent.changeText(screen.getByTestId('search'), 'zzzz nothing like this');
    expect(
      await screen.findByText('Nothing on for this filter yet. Try another time, or drop one yourself.', {}, T),
    ).toBeTruthy();
  });

  it('a signed-out “I’m going” signs in with a phone code, then counts the person', async () => {
    const r = await renderLive();
    expect(await screen.findByTestId('card-going-count', {}, T)).toHaveTextContent('212 going');
    await fireEvent.press(screen.getByTestId('card-going'));
    await waitFor(() => expect(r.getPathname()).toBe('/sign-in'), T);
    await fireEvent.changeText(screen.getByTestId('signin-phone'), seed.phone_local);
    await fireEvent.press(screen.getByTestId('signin-send'));
    const codeBox = await screen.findByTestId('signin-code', {}, T);
    let code: string | null = null;
    await waitFor(() => expect((code = lastCodeFor(seed.phone_local))).toBeTruthy(), T);
    await fireEvent.changeText(codeBox, code!);
    await fireEvent.press(screen.getByTestId('signin-verify'));
    await waitFor(() => expect(r.getPathname()).toBe('/'), T);
    await waitFor(() => expect(screen.getByTestId('card-going')).toHaveTextContent('You’re going ✓'), T);
    expect(screen.getByTestId('card-going-count')).toHaveTextContent('213 going');
    const fromServer = await backend('GET', `/v1/events/${seed.events.indie_gig}`);
    expect(fromServer.body.going_count).toBe(213);
  });

  it('going and undo reach the backend', async () => {
    await renderLive({ token: seed.token });
    await screen.findByTestId('card-going', {}, T);
    await fireEvent.press(screen.getByTestId('card-going'));
    await waitFor(() => expect(screen.getByTestId('card-going-count')).toHaveTextContent('213 going'), T);
    await eventually(async () => {
      expect((await backend('GET', `/v1/events/${seed.events.indie_gig}`)).body.going_count).toBe(213);
    });
    await fireEvent.press(screen.getByTestId('card-going'));
    await waitFor(() => expect(screen.getByTestId('card-going')).toHaveTextContent('I’m going'), T);
    await eventually(async () => {
      expect((await backend('GET', `/v1/events/${seed.events.indie_gig}`)).body.going_count).toBe(212);
    });
  });

  it('Details opens the event, and the drop button opens screen 3', async () => {
    const r = await renderLive();
    await fireEvent.press(await screen.findByTestId('card-details', {}, T));
    await waitFor(() => expect(r.getPathname()).toBe(`/event/${seed.events.indie_gig}`), T);
    expect(await screen.findByTestId('detail-title', {}, T)).toHaveTextContent('Indie gig: three local bands');
    await fireEvent.press(screen.getByTestId('back'));
    await waitFor(() => expect(r.getPathname()).toBe('/'), T);
    await fireEvent.press(screen.getByTestId('drop-button'));
    await waitFor(() => expect(r.getPathname()).toBe('/drop'), T);
  });
});

describe('Signed-in sessions that went stale', () => {
  // Known bug, written as a failing test (it.failing passes while the bug is there, and fails
  // once it is fixed, so the marker can be removed). Tokens last 30 days. After that the backend
  // answers every map request with 401, even though browsing needs no sign-in (Screen 1 AC10,
  // Q12), and the app keeps sending the old token, so the map stays empty.
  it.failing('an expired sign-in still lets the person browse the map', async () => {
    await renderLive({ token: 'eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJ4In0.expired-or-revoked' });
    expect(await screen.findByTestId(`pin-${seed.events.indie_gig}`, {}, T)).toBeTruthy();
  });
});
