/**
 * Types for the irl. API (v1), written by hand from the "API contract" section
 * of the irl. MVP spec. When the Backend agent publishes /v1/openapi.json,
 * regenerate or check these against it (see app/README.md).
 */

export const CATEGORIES = ['Music', 'Food', 'Outdoors', 'Art', 'Meetups'] as const;
export type Category = (typeof CATEGORIES)[number];

export type When = 'tonight' | 'weekend' | 'any';

/** WGS84 point. */
export interface LngLatPoint {
  lng: number;
  lat: number;
}

/** minLng, minLat, maxLng, maxLat */
export type BBox = [number, number, number, number];

export interface MeState {
  going: boolean;
  saved: boolean;
  confirmed?: boolean;
  flagged?: boolean;
}

export type EventStatus = 'pending' | 'live' | 'ended' | 'flagged';

/** One item of GET /v1/events. */
export interface EventListItem {
  id: string;
  title: string;
  category: Category;
  vibe: string | null;
  starts_at: string;
  ends_at: string | null;
  location: LngLatPoint;
  locality: string;
  going_count: number;
  trust_score: number;
  rank: number;
  source_summary: string;
  /** Present only on signed-in calls. */
  me?: MeState;
}

export interface EventListResponse {
  events: EventListItem[];
  window: { from: string; to: string };
}

export interface EventsQuery {
  bbox: BBox;
  when?: When;
  category?: Category[];
  q?: string;
  near?: LngLatPoint;
  limit?: number;
}

export type Platform = 'instagram' | 'x' | 'reddit' | 'meetup' | 'listing' | 'telegram' | 'whatsapp' | 'user';

export interface SourceGroup {
  platform: Platform;
  count: number;
  summary: string;
  urls: string[];
  last_seen_at: string;
}

export interface Venue {
  id: string;
  name: string;
  address: string | null;
  locality: string;
  verified_host: boolean;
}

/** GET /v1/events/{id}: the list item plus these fields. */
export interface EventDetail extends EventListItem {
  /** 0 = free, null = unknown. */
  price_inr: number | null;
  crowd: string | null;
  /** Only when `near` was sent. */
  distance_km?: number;
  status: EventStatus;
  venue: Venue;
  sources: SourceGroup[];
  verification: { by: 'host' | 'venue'; at: string } | null;
  me?: MeState;
}

export type SignalType = 'going' | 'saved' | 'confirm';

export interface SignalResponse {
  going_count: number;
  me: MeState;
}

export type FlagReason = 'not_happening' | 'wrong_details' | 'not_an_event' | 'unsafe';

export interface User {
  id: string;
  display_name: string | null;
  scout_points: number;
}

export interface AuthResponse {
  token: string;
  user: User;
}

export interface VenueSearchResult {
  venue_id?: string;
  name: string;
  address: string | null;
  locality: string;
  location: LngLatPoint;
  source: 'irl' | 'geocoder';
}

export interface DropDraft {
  title: string | null;
  category: Category | null;
  starts_at: string | null;
  ends_at: string | null;
  venue_name: string | null;
  locality: string | null;
  location: LngLatPoint | null;
  price_inr: number | null;
}

export interface DropPreviewResponse {
  draft: DropDraft;
  confidence: number;
  existing_event_id: string | null;
}

export interface DropCreateBody {
  title: string;
  category: Category;
  starts_at: string;
  ends_at?: string;
  venue_id?: string;
  venue?: { name: string; location: LngLatPoint; locality: string };
  price_inr?: number;
  source_url?: string;
}

/**
 * 201 with status pending for a new drop. When the link is already on the map
 * the backend answers 200 with the existing event, whose status may be live.
 */
export interface DropCreateResponse {
  event_id: string;
  status: EventStatus;
}

export interface SavedResponse {
  events: EventListItem[];
}

export interface ApiErrorBody {
  error: string;
  message: string;
}
