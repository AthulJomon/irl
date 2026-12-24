import type { Platform } from '@/api/types';

/** "Free" when price is 0, "₹300" otherwise, null (hidden) when unknown (Screen 2 AC 1). */
export function formatPrice(price: number | null | undefined): string | null {
  if (price === null || price === undefined) return null;
  if (price === 0) return 'Free';
  return `₹${price.toLocaleString('en-IN')}`;
}

export const PLATFORM_BADGE: Record<Platform, { label: string; bg: string; fg: string }> = {
  instagram: { label: 'IG', bg: '#2A1F35', fg: '#D6BFFF' },
  x: { label: 'X', bg: '#1B2530', fg: '#BFE2FF' },
  reddit: { label: 'Reddit', bg: '#2E1F1A', fg: '#FFB89A' },
  meetup: { label: 'Meetup', bg: '#2E1A22', fg: '#FFB3C7' },
  listing: { label: 'Web', bg: '#1F2A2A', fg: '#A9E4E4' },
  telegram: { label: 'TG', bg: '#1A2530', fg: '#9AD4FF' },
  whatsapp: { label: 'WA', bg: '#1A2B22', fg: '#8DE3AC' },
  user: { label: 'User', bg: '#2A2E1A', fg: '#D7F75B' },
};

/**
 * Crowd tile (spec Q17): the API's crowd value when it sends one, otherwise
 * derived from going count bands.
 */
export function crowdLabel(crowd: string | null | undefined, going: number): string {
  if (crowd) return crowd;
  if (going >= 150) return 'Packed';
  if (going >= 40) return 'Busy';
  return 'Easy';
}
