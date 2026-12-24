import { render } from '@testing-library/react-native';
import { act, fireEvent, screen } from 'expo-router/testing-library';
import type { EventListItem } from '@/api/types';
import { EventCard } from '@/components/EventCard';
import { visibleSaved } from '@/lib/saved';
import { toE164 } from '@/lib/phone';
import { renderApp } from '../test-utils/renderApp';

jest.useFakeTimers();

async function settle() {
  await act(async () => {
    await jest.runOnlyPendingTimersAsync();
  });
}

const item = (over: Partial<EventListItem>): EventListItem => ({
  id: 'e',
  title: 'T',
  category: 'Music',
  vibe: 'Chill',
  starts_at: '2026-12-24T20:00:00+05:30',
  ends_at: null,
  location: { lng: 77.6, lat: 12.97 },
  locality: 'Indiranagar',
  going_count: 10,
  trust_score: 0.8,
  rank: 0.8,
  source_summary: 'Found on Instagram · matched 3 posts',
  ...over,
});

describe('Saved tab (A7)', () => {
  it('lists saved events soonest first and drops ended ones', () => {
    const now = new Date('2026-12-24T19:00:00+05:30');
    const out = visibleSaved(
      [
        item({ id: 'later', starts_at: '2026-12-26T10:00:00+05:30' }),
        item({ id: 'ended', starts_at: '2026-12-24T10:00:00+05:30' }),
        item({ id: 'soon', starts_at: '2026-12-24T21:00:00+05:30' }),
      ],
      now,
    );
    expect(out.map((e) => e.id)).toEqual(['soon', 'later']);
  });

  it('shows events saved from the detail screen', async () => {
    const r = await renderApp({ url: '/event/evt_pottery', signedIn: true });
    await settle();
    await fireEvent.press(await screen.findByTestId('detail-save'));
    await settle();
    await fireEvent.press(screen.getByTestId('back'));
    await settle();
    await fireEvent.press(screen.getByTestId('tab-saved'));
    await settle();
    expect(r.getPathname()).toBe('/saved');
    expect(await screen.findByTestId('saved-evt_pottery')).toHaveTextContent(/Pottery & chai workshop/);
  });

  it('bottom nav shows only Map and Saved', async () => {
    await renderApp();
    await settle();
    expect(screen.getByTestId('tab-index')).toBeTruthy();
    expect(screen.getByTestId('tab-saved')).toBeTruthy();
    expect(screen.queryByText('Feed')).toBeNull();
    expect(screen.queryByText('Plans')).toBeNull();
  });
});

describe('EventCard', () => {
  it('shows category, vibe, source summary and toggles the going label', async () => {
    const onToggle = jest.fn();
    const { rerender } = await render(<EventCard event={item({})} onToggleGoing={onToggle} onDetails={jest.fn()} />);
    expect(screen.getByText('Music · Chill')).toBeTruthy();
    expect(screen.getByText('Found on Instagram · matched 3 posts')).toBeTruthy();
    expect(screen.getByTestId('card-going')).toHaveTextContent('I’m going');
    await fireEvent.press(screen.getByTestId('card-going'));
    expect(onToggle).toHaveBeenCalled();
    await rerender(<EventCard event={item({ me: { going: true, saved: false }, going_count: 11 })} onToggleGoing={onToggle} onDetails={jest.fn()} />);
    expect(screen.getByTestId('card-going')).toHaveTextContent('You’re going ✓');
    expect(screen.getByTestId('card-going-count')).toHaveTextContent('11 going');
  });
});

describe('phone numbers', () => {
  it('normalises Indian mobile numbers', () => {
    expect(toE164('98765 43210')).toBe('+919876543210');
    expect(toE164('+91 98765-43210')).toBe('+919876543210');
    expect(toE164('09876543210')).toBe('+919876543210');
    expect(toE164('12345')).toBeNull();
    expect(toE164('1234567890')).toBeNull();
  });
});
