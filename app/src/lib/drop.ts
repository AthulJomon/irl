import type { Category, LngLatPoint } from '@/api/types';
import { atTime, dayOptions, isAllowedDropDay, parseTime } from '@/lib/time';

export const DROP_SUCCESS_TITLE = 'It’s on the map (pending)';
export const DROP_SUCCESS_BODY = 'Nearby people will be asked to confirm it. You earn a Scout point when it goes live.';
export const DROP_NOTE = 'Goes live once 2 people confirm it, or the host verifies.';
export const LINK_RE = /^https?:\/\/[^\s/]+\.[^\s]+$/i;

export interface PickedPlace {
  venue_id?: string;
  name: string;
  locality: string;
  location: LngLatPoint;
}

export interface DropForm {
  title: string;
  dayKey: string | null;
  time: string;
  category: Category | null;
  place: PickedPlace | null;
}

/** What still blocks "Put it on the map" (Screen 3 AC 3 and 5). Empty means ready. */
export function dropFormProblems(f: DropForm, now: Date = new Date()): string[] {
  const out: string[] = [];
  if (!f.title.trim()) out.push('name');
  const day = f.dayKey ? dayOptions(now).find((d) => d.key === f.dayKey) : null;
  if (!day || !isAllowedDropDay(day.date, now)) out.push('day');
  const t = parseTime(f.time);
  if (!t) out.push('time');
  else if (day && atTime(day.date, t).getTime() < now.getTime()) out.push('time');
  if (!f.category) out.push('category');
  if (!f.place) out.push('place');
  return out;
}

