import { act, fireEvent, screen } from 'expo-router/testing-library';
import { DROP_NOTE, DROP_SUCCESS_BODY, DROP_SUCCESS_TITLE, dropFormProblems } from '@/lib/drop';
import { dayOptions, istDate } from '@/lib/time';
import { renderApp } from '../test-utils/renderApp';

jest.useFakeTimers();

async function settle() {
  await act(async () => {
    await jest.runOnlyPendingTimersAsync();
  });
}

const disabled = (id: string) => screen.getByTestId(id).props.accessibilityState?.disabled;

describe('Screen 3: Drop an event', () => {
  it('needs sign-in', async () => {
    await renderApp({ url: '/drop' });
    await settle();
    expect(screen.getByTestId('drop-signin')).toBeTruthy();
    expect(screen.queryByTestId('drop-submit')).toBeNull();
  });

  it('manual mode keeps the button disabled until name, day, time, category and place are set', async () => {
    await renderApp({ url: '/drop', signedIn: true });
    await settle();
    expect(screen.getByText(DROP_NOTE)).toBeTruthy();
    await fireEvent.press(screen.getByTestId('mode-manual'));
    expect(disabled('drop-submit')).toBe(true);

    await fireEvent.changeText(screen.getByTestId('drop-name'), 'Terrace jam session');
    await fireEvent.press(screen.getByTestId(`day-${dayOptions()[1].key}`));
    await fireEvent.changeText(screen.getByTestId('drop-time'), '7:00 PM');
    await fireEvent.press(screen.getByTestId('cat-Music'));
    expect(disabled('drop-submit')).toBe(true); // no place yet

    await fireEvent.press(screen.getByTestId('drop-place'));
    await fireEvent.press(screen.getByTestId('area-Koramangala'));
    expect(screen.getByTestId('drop-place')).toHaveTextContent(/Koramangala/);
    expect(disabled('drop-submit')).toBe(false);

    await fireEvent.press(screen.getByTestId('drop-submit'));
    await settle();
    expect(await screen.findByText(DROP_SUCCESS_TITLE)).toBeTruthy();
    expect(screen.getByText(DROP_SUCCESS_BODY)).toBeTruthy();
  });

  it('venue search shows known venues and sets the place', async () => {
    await renderApp({ url: '/drop', signedIn: true });
    await settle();
    await fireEvent.press(screen.getByTestId('mode-manual'));
    await fireEvent.press(screen.getByTestId('drop-place'));
    await fireEvent.changeText(screen.getByTestId('venue-search'), 'toit');
    await settle();
    await settle();
    await fireEvent.press(await screen.findByTestId('venue-ven_toit'));
    expect(screen.getByTestId('drop-place')).toHaveTextContent(/Toit Brewpub.*Indiranagar/);
  });

  it('a pasted link fills in a preview and editable fields', async () => {
    await renderApp({ url: '/drop', signedIn: true });
    await settle();
    await fireEvent.changeText(screen.getByTestId('drop-link'), 'https://instagram.com/p/new-flea-market');
    await settle();
    await settle();
    expect(await screen.findByTestId('drop-preview')).toHaveTextContent(/Sunday flea market/);
    expect(screen.getByTestId('drop-preview')).toHaveTextContent(/Category guess: Food/);
    expect(screen.getByTestId('drop-name').props.value).toBe('Sunday flea market');
    expect(disabled('drop-submit')).toBe(false);
    await fireEvent.changeText(screen.getByTestId('drop-name'), 'Flea market and food stalls');
    expect(screen.getByTestId('drop-name').props.value).toBe('Flea market and food stalls');
    await fireEvent.press(screen.getByTestId('drop-submit'));
    await settle();
    expect(await screen.findByText(DROP_SUCCESS_TITLE)).toBeTruthy();
  });

  it('a link we cannot read switches to filling it in by hand', async () => {
    await renderApp({ url: '/drop', signedIn: true });
    await settle();
    await fireEvent.changeText(screen.getByTestId('drop-link'), 'https://example.com/fail');
    await settle();
    await settle();
    expect(await screen.findByTestId('drop-link-error')).toHaveTextContent(/couldn’t read that link/);
    expect(screen.getByTestId('mode-manual')).toHaveProp('accessibilityState', expect.objectContaining({ selected: true }));
    expect(screen.getByTestId('drop-name')).toBeTruthy();
  });

  it('a link that is already on the map points to that event instead of a duplicate', async () => {
    await renderApp({ url: '/drop', signedIn: true });
    await settle();
    await fireEvent.changeText(screen.getByTestId('drop-link'), 'https://instagram.com/p/example-gig');
    await settle();
    await settle();
    expect(await screen.findByTestId('drop-existing')).toHaveTextContent(/Already on the map/);
    expect(disabled('drop-submit')).toBe(true);
  });

  it('refuses past start times and days more than 60 days ahead', () => {
    const now = istDate(2026, 11, 24, 18, 0);
    const days = dayOptions(now);
    const base = { title: 'X', category: 'Music' as const, place: { name: 'a', locality: 'b', location: { lng: 1, lat: 1 } } };
    expect(dropFormProblems({ ...base, dayKey: days[0].key, time: '5:00 PM' }, now)).toEqual(['time']);
    expect(dropFormProblems({ ...base, dayKey: days[0].key, time: '9:00 PM' }, now)).toEqual([]);
    expect(dropFormProblems({ ...base, dayKey: '2027-6-1', time: '9:00 PM' }, now)).toEqual(['day']);
  });
});
