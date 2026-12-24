import type {
  AuthResponse,
  DropCreateBody,
  DropCreateResponse,
  DropPreviewResponse,
  EventDetail,
  EventListResponse,
  EventsQuery,
  FlagReason,
  LngLatPoint,
  SavedResponse,
  SignalResponse,
  SignalType,
  User,
  VenueSearchResult,
} from './types';

/**
 * Everything the app needs from the irl. API. There are two implementations:
 * `createHttpApi` (the real backend) and `createMockApi` (in memory, for
 * building and testing before the backend exists). `src/api/index.ts` picks one
 * from EXPO_PUBLIC_USE_MOCK_API.
 */
export interface IrlApi {
  requestOtp(phone: string): Promise<void>;
  verifyOtp(phone: string, code: string): Promise<AuthResponse>;
  signInWithGoogle(idToken: string): Promise<AuthResponse>;
  getMe(): Promise<User>;

  listEvents(query: EventsQuery): Promise<EventListResponse>;
  getEvent(id: string, near?: LngLatPoint): Promise<EventDetail>;
  addSignal(id: string, type: SignalType): Promise<SignalResponse>;
  removeSignal(id: string, type: Exclude<SignalType, 'confirm'>): Promise<SignalResponse>;
  flagEvent(id: string, reason: FlagReason, note?: string): Promise<void>;
  getSaved(): Promise<SavedResponse>;

  searchVenues(q: string, near?: LngLatPoint): Promise<VenueSearchResult[]>;
  previewDrop(url: string): Promise<DropPreviewResponse>;
  createDrop(body: DropCreateBody): Promise<DropCreateResponse>;

  health(): Promise<boolean>;
}

/** Supplies the current bearer token, or null when signed out. */
export type TokenGetter = () => string | null;
