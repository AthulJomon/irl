import type { Category, EventDetail, Platform, Venue } from '../types';
import { istDate, istParts, toIstIso } from '@/lib/time';

/**
 * Sample Bengaluru events for the mock API, based on the events in the Main
 * design. Times are built relative to "now" so Tonight always has events.
 */
export interface MockEvent extends Omit<EventDetail, 'me' | 'distance_km'> {
  dropped_by?: string;
  source_urls: string[];
}

type Seed = {
  id: string;
  title: string;
  category: Category;
  vibe: string;
  /** Days from today and the IST hour:minute. */
  day: number | 'sat' | 'sun';
  time: [number, number];
  lng: number;
  lat: number;
  locality: string;
  going: number;
  trust: number;
  summary: string;
  price: number | null;
  crowd: string;
  venue: Omit<Venue, 'locality'>;
  sources: { platform: Platform; count: number; summary: string; url: string; hoursAgo: number }[];
  verifiedBy?: 'host' | 'venue';
  status?: EventDetail['status'];
};

const SEEDS: Seed[] = [
  {
    id: 'evt_indie_gig',
    title: 'Indie gig: three local bands',
    category: 'Music',
    vibe: 'Buzzing',
    day: 0,
    time: [20, 30],
    lng: 77.6408,
    lat: 12.9784,
    locality: 'Indiranagar',
    going: 212,
    trust: 0.86,
    summary: 'Found on Instagram · matched 3 posts',
    price: 300,
    crowd: 'Packed',
    venue: { id: 'ven_loft', name: 'The Loft Stage', address: '12th Main Rd, HAL 2nd Stage, Indiranagar', verified_host: true },
    sources: [
      { platform: 'instagram', count: 3, summary: '3 Instagram posts from the venue and two bands', url: 'https://instagram.com/p/example-gig', hoursAgo: 3 },
      { platform: 'x', count: 1, summary: '1 thread with the lineup and timing', url: 'https://x.com/example/status/1', hoursAgo: 5 },
    ],
    verifiedBy: 'venue',
  },
  {
    id: 'evt_open_mic',
    title: 'Comedy & poetry open mic',
    category: 'Art',
    vibe: 'Loud',
    day: 0,
    time: [21, 0],
    lng: 77.6033,
    lat: 12.9756,
    locality: 'Church Street',
    going: 64,
    trust: 0.78,
    summary: 'Found on X · venue confirmed',
    price: 0,
    crowd: 'Busy',
    venue: { id: 'ven_attic', name: 'The Attic Room', address: 'Church Street, Shanthala Nagar', verified_host: true },
    sources: [{ platform: 'x', count: 2, summary: '2 posts from the host with the sign-up link', url: 'https://x.com/example/status/2', hoursAgo: 6 }],
    verifiedBy: 'venue',
  },
  {
    id: 'evt_food_walk',
    title: 'Late-night street food walk',
    category: 'Food',
    vibe: 'Buzzing',
    day: 0,
    time: [19, 0],
    lng: 77.5738,
    lat: 12.9416,
    locality: 'Basavanagudi',
    going: 46,
    trust: 0.81,
    summary: 'Instagram reel · host verified',
    price: 450,
    crowd: 'Busy',
    venue: { id: 'ven_vv', name: 'VV Puram Food Street', address: 'VV Puram, Basavanagudi', verified_host: false },
    sources: [{ platform: 'instagram', count: 1, summary: '1 reel from the walk host', url: 'https://instagram.com/reel/example-walk', hoursAgo: 20 }],
    verifiedBy: 'host',
  },
  {
    id: 'evt_board_games',
    title: 'Board games & filter coffee',
    category: 'Meetups',
    vibe: 'Chill',
    day: 0,
    time: [19, 30],
    lng: 77.6271,
    lat: 12.9352,
    locality: 'Koramangala',
    going: 31,
    trust: 0.72,
    summary: 'Community post · 4 confirmations',
    price: null,
    crowd: 'Easy',
    venue: { id: 'ven_dice', name: 'Dice & Decoction Café', address: '5th Block, Koramangala', verified_host: false },
    sources: [
      { platform: 'reddit', count: 1, summary: '1 r/bangalore post from the organiser', url: 'https://reddit.com/r/bangalore/comments/example', hoursAgo: 30 },
      { platform: 'user', count: 4, summary: '4 people confirmed it is on', url: '', hoursAgo: 2 },
    ],
  },
  {
    id: 'evt_run_club',
    title: 'Sunrise run club',
    category: 'Outdoors',
    vibe: 'Chill',
    day: 'sat',
    time: [6, 0],
    lng: 77.5929,
    lat: 12.9763,
    locality: 'Cubbon Park',
    going: 84,
    trust: 0.9,
    summary: 'Found on Instagram · recurring weekly',
    price: 0,
    crowd: 'Busy',
    venue: { id: 'ven_cubbon', name: 'Cubbon Park bandstand', address: 'Kasturba Rd, Cubbon Park', verified_host: true },
    sources: [{ platform: 'instagram', count: 6, summary: '6 weekly posts from the club', url: 'https://instagram.com/p/example-run', hoursAgo: 26 }],
    verifiedBy: 'host',
  },
  {
    id: 'evt_pottery',
    title: 'Pottery & chai workshop',
    category: 'Art',
    vibe: 'Cozy',
    day: 'sun',
    time: [11, 0],
    lng: 77.5713,
    lat: 13.0035,
    locality: 'Malleshwaram',
    going: 18,
    trust: 0.74,
    summary: 'Community post · host verified',
    price: 1200,
    crowd: 'Easy',
    venue: { id: 'ven_clay', name: 'Clay Corner Studio', address: '8th Cross, Malleshwaram', verified_host: true },
    sources: [{ platform: 'meetup', count: 1, summary: '1 Meetup listing with the booking page', url: 'https://meetup.com/example-pottery', hoursAgo: 48 }],
    verifiedBy: 'host',
  },
  {
    id: 'evt_cycling',
    title: 'Lakeside cycling loop',
    category: 'Outdoors',
    vibe: 'Chill',
    day: 'sun',
    time: [6, 30],
    lng: 77.6501,
    lat: 12.9116,
    locality: 'HSR Layout',
    going: 27,
    trust: 0.7,
    summary: 'Community post · 2 confirmations',
    price: 0,
    crowd: 'Easy',
    venue: { id: 'ven_agara', name: 'Agara Lake gate', address: 'Agara Lake, HSR Layout', verified_host: false },
    sources: [{ platform: 'user', count: 2, summary: '2 people confirmed the route', url: '', hoursAgo: 10 }],
  },
  {
    id: 'evt_flea',
    title: 'Sunday flea market',
    category: 'Food',
    vibe: 'Buzzing',
    day: 'sun',
    time: [10, 0],
    lng: 77.628,
    lat: 12.936,
    locality: 'Koramangala',
    going: 140,
    trust: 0.83,
    summary: 'Listing site · matched 2 posts',
    price: 0,
    crowd: 'Packed',
    venue: { id: 'ven_forum', name: 'Forum Grounds', address: 'Hosur Rd, Koramangala', verified_host: true },
    sources: [{ platform: 'listing', count: 2, summary: '2 event listings', url: 'https://example.com/flea', hoursAgo: 12 }],
  },
  {
    id: 'evt_jazz_next_week',
    title: 'Jazz night at the rooftop',
    category: 'Music',
    vibe: 'Cozy',
    day: 9,
    time: [20, 0],
    lng: 77.611,
    lat: 12.972,
    locality: 'Church Street',
    going: 55,
    trust: 0.8,
    summary: 'Found on Instagram · venue confirmed',
    price: 500,
    crowd: 'Busy',
    venue: { id: 'ven_roof', name: 'Skyline Rooftop', address: 'Residency Rd', verified_host: true },
    sources: [{ platform: 'instagram', count: 2, summary: '2 Instagram posts from the venue', url: 'https://instagram.com/p/example-jazz', hoursAgo: 40 }],
    verifiedBy: 'venue',
  },
  // Never shown on the map: pending and flagged events.
  {
    id: 'evt_pending_drop',
    title: 'Terrace jam session',
    category: 'Music',
    vibe: 'Chill',
    day: 0,
    time: [21, 30],
    lng: 77.64,
    lat: 12.971,
    locality: 'Indiranagar',
    going: 3,
    trust: 0.3,
    summary: 'Dropped by a user · waiting for confirmations',
    price: null,
    crowd: 'Easy',
    venue: { id: 'ven_terrace', name: 'A terrace on 100 Feet Rd', address: '100 Feet Rd, Indiranagar', verified_host: false },
    sources: [{ platform: 'user', count: 1, summary: 'Dropped by a user', url: '', hoursAgo: 1 }],
    status: 'pending',
  },
  {
    id: 'evt_flagged',
    title: 'Mystery warehouse party',
    category: 'Music',
    vibe: 'Loud',
    day: 0,
    time: [23, 0],
    lng: 77.62,
    lat: 12.95,
    locality: 'Koramangala',
    going: 9,
    trust: 0.2,
    summary: 'Flagged by several people',
    price: null,
    crowd: 'Easy',
    venue: { id: 'ven_wh', name: 'Unknown warehouse', address: null, verified_host: false },
    sources: [],
    status: 'flagged',
  },
];

function dayFor(seed: Seed['day'], now: Date): { y: number; m: number; d: number } {
  const p = istParts(now);
  if (typeof seed === 'number') return { y: p.year, m: p.month, d: p.day + seed };
  const target = seed === 'sat' ? 6 : 0;
  const add = (target - p.weekday + 7) % 7;
  return { y: p.year, m: p.month, d: p.day + add };
}

export function buildFixtures(now: Date = new Date()): MockEvent[] {
  return SEEDS.map((s) => {
    const { y, m, d } = dayFor(s.day, now);
    let start = istDate(y, m, d, s.time[0], s.time[1]);
    // Keep "tonight" events in the future so they always show.
    if (s.day === 0 && start <= now) start = new Date(now.getTime() + 60 * 60_000);
    const hoursAgo = (h: number) => toIstIso(new Date(now.getTime() - h * 3600_000));
    return {
      id: s.id,
      title: s.title,
      category: s.category,
      vibe: s.vibe,
      starts_at: toIstIso(start),
      ends_at: null,
      location: { lng: s.lng, lat: s.lat },
      locality: s.locality,
      going_count: s.going,
      trust_score: s.trust,
      rank: s.trust,
      source_summary: s.summary,
      price_inr: s.price,
      crowd: s.crowd,
      status: s.status ?? 'live',
      venue: { ...s.venue, locality: s.locality },
      sources: s.sources.map((x) => ({
        platform: x.platform,
        count: x.count,
        summary: x.summary,
        urls: x.url ? [x.url] : [],
        last_seen_at: hoursAgo(x.hoursAgo),
      })),
      verification: s.verifiedBy ? { by: s.verifiedBy, at: hoursAgo(2) } : null,
      source_urls: s.sources.map((x) => x.url).filter(Boolean),
    };
  });
}

export const MOCK_VENUES = [
  { venue_id: 'ven_toit', name: 'Toit Brewpub', address: '298, 100 Feet Rd, Indiranagar', locality: 'Indiranagar', location: { lng: 77.6408, lat: 12.9791 } },
  { venue_id: 'ven_loft', name: 'The Loft Stage', address: '12th Main Rd, HAL 2nd Stage, Indiranagar', locality: 'Indiranagar', location: { lng: 77.6408, lat: 12.9784 } },
  { venue_id: 'ven_dice', name: 'Dice & Decoction Café', address: '5th Block, Koramangala', locality: 'Koramangala', location: { lng: 77.6271, lat: 12.9352 } },
  { venue_id: 'ven_forum', name: 'Forum Grounds', address: 'Hosur Rd, Koramangala', locality: 'Koramangala', location: { lng: 77.628, lat: 12.936 } },
  { venue_id: 'ven_agara', name: 'Agara Lake gate', address: 'Agara Lake, HSR Layout', locality: 'HSR Layout', location: { lng: 77.6501, lat: 12.9116 } },
  { venue_id: 'ven_attic', name: 'The Attic Room', address: 'Church Street, Shanthala Nagar', locality: 'Church Street', location: { lng: 77.6033, lat: 12.9756 } },
  { venue_id: 'ven_clay', name: 'Clay Corner Studio', address: '8th Cross, Malleshwaram', locality: 'Malleshwaram', location: { lng: 77.5713, lat: 13.0035 } },
];
