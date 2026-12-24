import { act, fireEvent, screen, waitFor } from 'expo-router/testing-library';
import { Linking } from 'react-native';
import { FLAG_THANKS } from '@/components/FlagSheet';
import { directionsUrl } from '@/lib/directions';
import { crowdLabel, formatPrice } from '@/lib/format';
import { renderApp } from '../test-utils/renderApp';

jest.useFakeTimers();

async function settle() {
  await act(async () => {
    await jest.runOnlyPendingTimersAsync();
  });
}

describe('Screen 2: Event detail', () => {
  it('shows title, time, locality, venue, address and price from the API', async () => {
    await renderApp({ url: '/event/evt_indie_gig' });
    await settle();
    expect(await screen.findByTestId('detail-title')).toHaveTextContent('Indie gig: three local bands');
    expect(screen.getByTestId('detail-tag')).toHaveTextContent('Music · Buzzing');
    expect(screen.getByTestId('detail-venue')).toHaveTextContent('The Loft Stage, 12th Main Rd, HAL 2nd Stage, Indiranagar · Entry ₹300');
    expect(screen.getByTestId('tile-going')).toHaveTextContent(/212/);
    expect(screen.getByTestId('tile-crowd')).toHaveTextContent(/Packed/);
  });

  it('reads Free for price 0 and hides an unknown price', async () => {
    expect(formatPrice(0)).toBe('Free');
    expect(formatPrice(null)).toBeNull();
    await renderApp({ url: '/event/evt_board_games' }); // price null
    await settle();
    expect(await screen.findByTestId('detail-venue')).not.toHaveTextContent(/Entry|Free/);
  });

  it('hides distance without location and shows it with location', async () => {
    await renderApp({ url: '/event/evt_indie_gig' });
    await settle();
    await screen.findByTestId('detail-title');
    expect(screen.queryByTestId('tile-distance')).toBeNull();
  });

  it('shows distance when the user granted location', async () => {
    await renderApp({ url: '/event/evt_indie_gig', location: { status: 'granted', asked: true, position: { lng: 77.6, lat: 12.97 } } });
    await settle();
    expect(await screen.findByTestId('tile-distance')).toHaveTextContent(/km/);
  });

  it('lists the source trail and opens the original post', async () => {
    const open = jest.spyOn(Linking, 'openURL').mockResolvedValue(undefined);
    await renderApp({ url: '/event/evt_indie_gig' });
    await settle();
    expect(await screen.findByTestId('source-instagram')).toHaveTextContent(/3 Instagram posts from the venue and two bands/);
    expect(screen.getByTestId('source-x')).toBeTruthy();
    expect(screen.getByTestId('verification-row')).toHaveTextContent(/Venue confirmed date & time · updated 2 h ago/);
    await fireEvent.press(screen.getByTestId('source-instagram'));
    expect(open).toHaveBeenCalledWith('https://instagram.com/p/example-gig');
  });

  it('going and save toggle and stay in sync with the map card', async () => {
    const r = await renderApp({ signedIn: true });
    await settle();
    await fireEvent.press(await screen.findByTestId('card-details'));
    await settle();
    await fireEvent.press(await screen.findByTestId('detail-going'));
    await settle();
    expect(screen.getByTestId('detail-going')).toHaveTextContent('You’re going ✓');
    expect(screen.getByTestId('tile-going')).toHaveTextContent(/213/);
    await fireEvent.press(screen.getByTestId('detail-save'));
    await settle();
    expect(screen.getByTestId('detail-save')).toHaveProp('accessibilityState', { selected: true });
    await fireEvent.press(screen.getByTestId('back'));
    await settle();
    expect(r.getPathname()).toBe('/');
    expect(screen.getByTestId('card-going')).toHaveTextContent('You’re going ✓');
    expect(screen.getByTestId('card-going-count')).toHaveTextContent('213 going');
  });

  it('flag asks for a reason, thanks the user, and only allows one flag', async () => {
    await renderApp({ url: '/event/evt_open_mic', signedIn: true });
    await settle();
    await fireEvent.press(await screen.findByTestId('flag-link'));
    await settle();
    await fireEvent.press(screen.getByTestId('flag-not_happening'));
    await settle();
    expect(await screen.findByText(FLAG_THANKS)).toBeTruthy();
    expect(screen.queryByTestId('flag-link')).toBeNull();
    expect(screen.getByTestId('flag-done')).toBeTruthy();
  });

  it('flagging while signed out asks to sign in first', async () => {
    const r = await renderApp({ url: '/event/evt_open_mic' });
    await settle();
    await fireEvent.press(await screen.findByTestId('flag-link'));
    await settle();
    expect(r.getPathname()).toBe('/sign-in');
  });

  it('directions open the maps app at the venue coordinates', () => {
    expect(directionsUrl({ lng: 77.64, lat: 12.97 }, 'The Loft', 'android')).toBe('geo:12.97,77.64?q=12.97,77.64(The%20Loft)');
    expect(directionsUrl({ lng: 77.64, lat: 12.97 }, 'The Loft', 'ios')).toBe('http://maps.apple.com/?daddr=12.97,77.64&q=The%20Loft');
  });

  it('shows a plain message for events that are not on the map', async () => {
    await renderApp({ url: '/event/evt_pending_drop' });
    await settle();
    await waitFor(() => expect(screen.getByText('This event isn’t on the map any more.')).toBeTruthy());
  });

  it('derives Crowd from going count when the API sends none', () => {
    expect(crowdLabel(null, 200)).toBe('Packed');
    expect(crowdLabel(null, 50)).toBe('Busy');
    expect(crowdLabel(null, 5)).toBe('Easy');
    expect(crowdLabel('Quiet', 500)).toBe('Quiet');
  });
});
