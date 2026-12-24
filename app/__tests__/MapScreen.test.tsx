import { act, fireEvent, screen, waitFor } from 'expo-router/testing-library';
import { MOCK_OTP_CODE } from '@/api/mock/server';
import { EMPTY_TEXT } from '@/components/EventCard';
import { categoryColors } from '@/lib/theme';
import { renderApp } from '../test-utils/renderApp';

jest.useFakeTimers();

async function settle() {
  await act(async () => {
    await jest.runOnlyPendingTimersAsync();
  });
}

describe('Screen 1: Map', () => {
  it('opens on Tonight and All, with the top-ranked event selected', async () => {
    await renderApp();
    await settle();
    expect(screen.getByTestId('when-tonight')).toHaveProp('accessibilityState', expect.objectContaining({ selected: true }));
    expect(screen.getByTestId('chip-All')).toHaveProp('accessibilityState', expect.objectContaining({ selected: true }));
    // Indie gig has the highest rank tonight in the fixtures.
    expect(await screen.findByTestId('card-title')).toHaveTextContent('Indie gig: three local bands');
    expect(screen.getByTestId('pin-evt_indie_gig')).toHaveProp('accessibilityState', { selected: true });
  });

  it('pins use the category colour and show the going count', async () => {
    await renderApp();
    await settle();
    const pin = await screen.findByTestId('pin-evt_food_walk');
    expect(pin).toHaveTextContent('46');
    expect(pin).toHaveStyle({ backgroundColor: categoryColors.Food });
  });

  it('never shows pending or flagged events', async () => {
    await renderApp();
    await settle();
    await screen.findByTestId('pin-evt_indie_gig');
    expect(screen.queryByTestId('pin-evt_pending_drop')).toBeNull();
    expect(screen.queryByTestId('pin-evt_flagged')).toBeNull();
  });

  it('changing the category refreshes pins without a full reload', async () => {
    await renderApp();
    await settle();
    await screen.findByTestId('pin-evt_indie_gig');
    await fireEvent.press(screen.getByTestId('chip-Food'));
    await settle();
    await waitFor(() => expect(screen.queryByTestId('pin-evt_indie_gig')).toBeNull());
    expect(screen.getByTestId('pin-evt_food_walk')).toBeTruthy();
    expect(screen.getByTestId('card-title')).toHaveTextContent('Late-night street food walk');
  });

  it('tapping a pin selects it and updates the card', async () => {
    await renderApp();
    await settle();
    await fireEvent.press(await screen.findByTestId('pin-evt_board_games'));
    expect(screen.getByTestId('card-title')).toHaveTextContent('Board games & filter coffee');
    expect(screen.getByTestId('pin-evt_board_games')).toHaveProp('accessibilityState', { selected: true });
  });

  it('shows the empty message when nothing matches', async () => {
    await renderApp();
    await settle();
    await screen.findByTestId('pin-evt_indie_gig');
    await fireEvent.changeText(screen.getByTestId('search'), 'zzzz nothing');
    await settle();
    await settle();
    expect(await screen.findByText(EMPTY_TEXT)).toBeTruthy();
  });

  it('“I’m going” asks a signed-out user to sign in, then completes the action', async () => {
    const r = await renderApp();
    await settle();
    expect(await screen.findByTestId('card-going-count')).toHaveTextContent('212 going');
    await fireEvent.press(screen.getByTestId('card-going'));
    await settle();
    expect(r.getPathname()).toBe('/sign-in');
    await fireEvent.changeText(screen.getByTestId('signin-phone'), '9876543210');
    await fireEvent.press(screen.getByTestId('signin-send'));
    await settle();
    await fireEvent.changeText(await screen.findByTestId('signin-code'), MOCK_OTP_CODE);
    await fireEvent.press(screen.getByTestId('signin-verify'));
    await settle();
    await settle();
    expect(r.getPathname()).toBe('/');
    await waitFor(() => expect(screen.getByTestId('card-going')).toHaveTextContent('You’re going ✓'));
    expect(screen.getByTestId('card-going-count')).toHaveTextContent('213 going');
  });

  it('tapping again undoes going', async () => {
    await renderApp({ signedIn: true });
    await settle();
    await screen.findByTestId('card-going');
    await fireEvent.press(screen.getByTestId('card-going'));
    await settle();
    expect(screen.getByTestId('card-going')).toHaveTextContent('You’re going ✓');
    expect(screen.getByTestId('card-going-count')).toHaveTextContent('213 going');
    await fireEvent.press(screen.getByTestId('card-going'));
    await settle();
    expect(screen.getByTestId('card-going')).toHaveTextContent('I’m going');
    expect(screen.getByTestId('card-going-count')).toHaveTextContent('212 going');
  });

  it('Details opens screen 2 and the drop button opens screen 3', async () => {
    const r = await renderApp();
    await settle();
    await fireEvent.press(await screen.findByTestId('card-details'));
    await settle();
    expect(r.getPathname()).toBe('/event/evt_indie_gig');
    await fireEvent.press(await screen.findByTestId('back'));
    await settle();
    expect(r.getPathname()).toBe('/');
    await fireEvent.press(screen.getByTestId('drop-button'));
    await settle();
    expect(r.getPathname()).toBe('/drop');
  });

  it('keeps filters and selection after visiting an event', async () => {
    const r = await renderApp();
    await settle();
    await fireEvent.press(await screen.findByTestId('chip-Meetups'));
    await settle();
    await fireEvent.press(await screen.findByTestId('card-details'));
    await settle();
    expect(r.getPathname()).toBe('/event/evt_board_games');
    await fireEvent.press(await screen.findByTestId('back'));
    await settle();
    expect(screen.getByTestId('chip-Meetups')).toHaveProp('accessibilityState', expect.objectContaining({ selected: true }));
    expect(screen.getByTestId('card-title')).toHaveTextContent('Board games & filter coffee');
  });

  it('asks about location with a plain reason before using it', async () => {
    await renderApp({ location: { status: 'unknown', asked: false, position: null } });
    await settle();
    expect(screen.getByTestId('location-prompt')).toHaveTextContent(/never stored or shown to anyone/);
    await fireEvent.press(screen.getByTestId('location-later'));
    await settle();
    expect(screen.queryByTestId('location-prompt')).toBeNull();
  });

  it('every control has an accessible label', async () => {
    await renderApp();
    await settle();
    await screen.findByTestId('card-going');
    for (const id of ['profile-button', 'search', 'drop-button', 'card-going', 'card-details', 'chip-Music', 'when-weekend', 'pin-evt_indie_gig']) {
      expect(screen.getByTestId(id).props.accessibilityLabel).toBeTruthy();
    }
  });
});
