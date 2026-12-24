import { dayOptions, formatStart, isAllowedDropDay, istDate, parseTime, toIstIso, windowFor } from '@/lib/time';

// Wednesday 24 Dec 2026, 18:05 IST.
const WED_EVENING = istDate(2026, 11, 24, 18, 5);

describe('When windows (spec Q2, Asia/Kolkata)', () => {
  it('Tonight runs from now to 4 AM the next day', () => {
    const w = windowFor('tonight', WED_EVENING);
    expect(w.from).toEqual(WED_EVENING);
    expect(toIstIso(w.to)).toBe('2026-12-25T04:00:00+05:30');
  });

  it('Tonight after midnight still ends at 4 AM the same morning', () => {
    const w = windowFor('tonight', istDate(2026, 11, 25, 1, 30));
    expect(toIstIso(w.to)).toBe('2026-12-25T04:00:00+05:30');
  });

  it('This weekend on a weekday is Friday 6 PM to Sunday midnight', () => {
    const w = windowFor('weekend', WED_EVENING);
    expect(toIstIso(w.from)).toBe('2026-12-25T18:00:00+05:30'); // Fri 25 Dec
    expect(toIstIso(w.to)).toBe('2026-12-28T00:00:00+05:30'); // end of Sun 27 Dec
  });

  it('This weekend during the weekend starts now', () => {
    const sat = istDate(2026, 11, 26, 10, 0);
    const w = windowFor('weekend', sat);
    expect(w.from).toEqual(sat);
    expect(toIstIso(w.to)).toBe('2026-12-28T00:00:00+05:30');
  });

  it('Anytime is the next 30 days', () => {
    const w = windowFor('any', WED_EVENING);
    expect(w.to.getTime() - w.from.getTime()).toBe(30 * 24 * 3600_000);
  });
});

describe('formatStart', () => {
  it('writes times the way the designs do', () => {
    expect(formatStart('2026-12-24T20:30:00+05:30', WED_EVENING)).toBe('Tonight, 8:30 PM');
    expect(formatStart('2026-12-24T11:00:00+05:30', istDate(2026, 11, 24, 9))).toBe('Today, 11:00 AM');
    expect(formatStart('2026-12-25T19:00:00+05:30', WED_EVENING)).toBe('Tomorrow, 7:00 PM');
    expect(formatStart('2026-12-26T06:00:00+05:30', WED_EVENING)).toBe('Sat, 6:00 AM');
    expect(formatStart('2027-01-03T06:00:00+05:30', WED_EVENING)).toBe('Sun 3 Jan, 6:00 AM');
    expect(formatStart('2026-12-25T01:00:00+05:30', WED_EVENING)).toBe('Tonight, 1:00 AM');
  });
});

describe('parseTime', () => {
  it.each([
    ['7:00 PM', { hour: 19, minute: 0 }],
    ['7pm', { hour: 19, minute: 0 }],
    ['7:30 am', { hour: 7, minute: 30 }],
    ['12 am', { hour: 0, minute: 0 }],
    ['12:15 PM', { hour: 12, minute: 15 }],
    ['19:00', { hour: 19, minute: 0 }],
    ['1930', { hour: 19, minute: 30 }],
  ])('reads %s', (input, out) => expect(parseTime(input)).toEqual(out));

  it.each(['', 'soon', '25:00', '13pm', '7:75'])('refuses %s', (input) => expect(parseTime(input)).toBeNull());
});

describe('drop days (Screen 3 AC 5)', () => {
  it('offers today through 60 days ahead', () => {
    const days = dayOptions(WED_EVENING);
    expect(days).toHaveLength(61);
    expect(days[0].label).toBe('Today');
    expect(days[1].label).toBe('Tomorrow');
  });

  it('refuses past days and more than 60 days ahead', () => {
    expect(isAllowedDropDay(istDate(2026, 11, 23), WED_EVENING)).toBe(false);
    expect(isAllowedDropDay(istDate(2026, 11, 24), WED_EVENING)).toBe(true);
    expect(isAllowedDropDay(istDate(2026, 11, 24 + 60), WED_EVENING)).toBe(true);
    expect(isAllowedDropDay(istDate(2026, 11, 24 + 61), WED_EVENING)).toBe(false);
  });
});
