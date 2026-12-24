import type { Category } from '@/api/types';

/** Palette from the design files Main, EventDetail and Post. */
export const colors = {
  bg: '#0E1116',
  surface: '#161B23',
  surface2: '#1A202A',
  border: '#2A323F',
  borderStrong: '#3A4352',
  divider: '#222935',
  text: '#EEF2F6',
  text2: '#C9D1DC',
  muted: '#A9B3C1',
  faint: '#8591A3',
  accent: '#D7F75B',
  onAccent: '#0E1116',
  success: '#5BD68A',
  danger: '#FF6B6B',
} as const;

export const categoryColors: Record<Category, string> = {
  Music: '#FF8A5B',
  Food: '#F5C451',
  Outdoors: '#5BD68A',
  Art: '#B38BFF',
  Meetups: '#5BB8FF',
};

/** Light tint used for the "Category · Vibe" tag on the detail header. */
export const categoryTints: Record<Category, string> = {
  Music: '#FFE3D6',
  Food: '#FDF0CC',
  Outdoors: '#D4F5E1',
  Art: '#ECE1FF',
  Meetups: '#D8EDFF',
};

export const fonts = {
  // Space Grotesk / Inter in the design. System fonts until the font files are added (see README).
  display: undefined as string | undefined,
  body: undefined as string | undefined,
};

/** Minimum touch target from the spec (44 x 44 pt). */
export const TOUCH = 44;
