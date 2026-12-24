import type { When } from '@/api/types';

/**
 * Time helpers in Asia/Kolkata. IST is a fixed UTC+05:30 with no daylight
 * saving, so we convert by offset instead of relying on Intl time zone support.
 */
export const IST_OFFSET_MIN = 330;
const MIN = 60_000;
const DAY = 24 * 60 * MIN;

const WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

/** Wall-clock parts of an instant in IST. */
export function istParts(d: Date) {
  const s = new Date(d.getTime() + IST_OFFSET_MIN * MIN);
  return {
    year: s.getUTCFullYear(),
    month: s.getUTCMonth(),
    day: s.getUTCDate(),
    weekday: s.getUTCDay(),
    hour: s.getUTCHours(),
    minute: s.getUTCMinutes(),
  };
}

/** The instant for a wall-clock time in IST. month is 0-based; day may overflow. */
export function istDate(year: number, month: number, day: number, hour = 0, minute = 0): Date {
  return new Date(Date.UTC(year, month, day, hour, minute) - IST_OFFSET_MIN * MIN);
}

/** Midnight IST at the start of the IST day containing d. */
export function istStartOfDay(d: Date): Date {
  const p = istParts(d);
  return istDate(p.year, p.month, p.day);
}

/** ISO 8601 string with the +05:30 offset, as the API uses. */
export function toIstIso(d: Date): string {
  const p = istParts(d);
  const s = new Date(d.getTime() + IST_OFFSET_MIN * MIN);
  const pad = (n: number, w = 2) => String(n).padStart(w, '0');
  return `${p.year}-${pad(p.month + 1)}-${pad(p.day)}T${pad(p.hour)}:${pad(p.minute)}:${pad(s.getUTCSeconds())}+05:30`;
}

/**
 * The When windows Athul chose (spec Q2):
 * - Tonight: now to 4 AM the next day.
 * - This weekend: Friday 6 PM to Sunday midnight (from now if the weekend has started).
 * - Anytime: the next 30 days.
 * The backend owns the real window; the app uses this for the mock API and tests.
 */
export function windowFor(when: When, now: Date = new Date()): { from: Date; to: Date } {
  const p = istParts(now);
  if (when === 'tonight') {
    // Before 4 AM we are still in "last night", which ends at 4 AM today.
    const dayOffset = p.hour < 4 ? 0 : 1;
    return { from: now, to: istDate(p.year, p.month, p.day + dayOffset, 4) };
  }
  if (when === 'weekend') {
    // Days until Friday (5). Sat = 6 and Sun = 0 belong to the current weekend.
    const wd = p.weekday;
    const back = wd === 6 ? 1 : wd === 0 ? 2 : wd === 5 ? 0 : -(5 - wd);
    const friday = istDate(p.year, p.month, p.day - back, 18);
    const sundayMidnight = istDate(p.year, p.month, p.day - back + 3, 0);
    const from = now > friday ? now : friday;
    return { from, to: sundayMidnight };
  }
  return { from: now, to: new Date(now.getTime() + 30 * DAY) };
}

function clock(h: number, m: number): string {
  const ampm = h >= 12 ? 'PM' : 'AM';
  const h12 = h % 12 === 0 ? 12 : h % 12;
  return `${h12}:${String(m).padStart(2, '0')} ${ampm}`;
}

/**
 * Start time as the designs write it: "Tonight, 8:30 PM", "Today, 11:00 AM",
 * "Tomorrow, 7:00 PM", "Sat, 6:00 AM" (within a week) or "Sat 3 Jan, 6:00 AM".
 */
export function formatStart(iso: string, now: Date = new Date()): string {
  const d = new Date(iso);
  const p = istParts(d);
  const dayDiff = Math.round((istStartOfDay(d).getTime() - istStartOfDay(now).getTime()) / DAY);
  const t = clock(p.hour, p.minute);
  const nowP = istParts(now);
  if (dayDiff === 0) return `${p.hour >= 17 ? 'Tonight' : 'Today'}, ${t}`;
  // Just after midnight but before 4 AM still reads as tonight.
  if (dayDiff === 1 && p.hour < 4 && nowP.hour >= 17) return `Tonight, ${t}`;
  if (dayDiff === 1) return `Tomorrow, ${t}`;
  if (dayDiff > 1 && dayDiff < 7) return `${WEEKDAYS[p.weekday]}, ${t}`;
  return `${WEEKDAYS[p.weekday]} ${p.day} ${MONTHS[p.month]}, ${t}`;
}

/** "updated 2 h ago" style ages. */
export function formatAgo(iso: string, now: Date = new Date()): string {
  const mins = Math.max(0, Math.round((now.getTime() - new Date(iso).getTime()) / MIN));
  if (mins < 1) return 'just now';
  if (mins < 60) return `${mins} min ago`;
  const h = Math.round(mins / 60);
  if (h < 48) return `${h} h ago`;
  return `${Math.round(h / 24)} days ago`;
}

export interface DayOption {
  key: string;
  label: string;
  /** Midnight IST of that day. */
  date: Date;
}

/** Days a drop can be on: today through 60 days ahead (spec Screen 3). */
export const MAX_DAYS_AHEAD = 60;

export function dayOptions(now: Date = new Date(), count = MAX_DAYS_AHEAD + 1): DayOption[] {
  const p = istParts(now);
  const out: DayOption[] = [];
  for (let i = 0; i < count; i++) {
    const date = istDate(p.year, p.month, p.day + i);
    const dp = istParts(date);
    const label = i === 0 ? 'Today' : i === 1 ? 'Tomorrow' : `${WEEKDAYS[dp.weekday]}, ${dp.day} ${MONTHS[dp.month]}`;
    out.push({ key: `${dp.year}-${dp.month + 1}-${dp.day}`, label, date });
  }
  return out;
}

/** True when the day (midnight IST) is today or up to 60 days ahead. */
export function isAllowedDropDay(day: Date, now: Date = new Date()): boolean {
  const diff = Math.round((istStartOfDay(day).getTime() - istStartOfDay(now).getTime()) / DAY);
  return diff >= 0 && diff <= MAX_DAYS_AHEAD;
}

/**
 * Reads a start time typed by hand: "7:00 PM", "7pm", "7:30 am", "19:00", "1930".
 * Returns null when it can't.
 */
export function parseTime(input: string): { hour: number; minute: number } | null {
  const s = input.trim().toLowerCase().replace(/\s+/g, '').replace(/\./g, '');
  const m = s.match(/^(\d{1,2})(?::?(\d{2}))?(am|pm|a|p)?$/);
  if (!m) return null;
  let hour = Number(m[1]);
  const minute = m[2] ? Number(m[2]) : 0;
  const suffix = m[3];
  if (minute > 59) return null;
  if (suffix) {
    if (hour < 1 || hour > 12) return null;
    const pm = suffix.startsWith('p');
    if (hour === 12) hour = pm ? 12 : 0;
    else if (pm) hour += 12;
  } else if (hour > 23) {
    return null;
  }
  return { hour, minute };
}

/** Combines a day (midnight IST) and a wall-clock time into an instant. */
export function atTime(day: Date, t: { hour: number; minute: number }): Date {
  const p = istParts(day);
  return istDate(p.year, p.month, p.day, t.hour, t.minute);
}

export function formatClock(t: { hour: number; minute: number }): string {
  return clock(t.hour, t.minute);
}
