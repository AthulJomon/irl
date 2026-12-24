import type { EventListItem } from '@/api/types';

/** Ended events drop off even if the server still lists them (spec A7). */
export function visibleSaved(events: EventListItem[], now: Date = new Date()): EventListItem[] {
  const t = now.getTime();
  return events
    .filter((e) => (e.ends_at ? new Date(e.ends_at).getTime() : new Date(e.starts_at).getTime() + 4 * 3600_000) > t)
    .sort((a, b) => a.starts_at.localeCompare(b.starts_at));
}

