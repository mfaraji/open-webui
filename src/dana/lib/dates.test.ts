import { describe, expect, it } from 'vitest';

import { calendarOf, formatDateTime, formatDay, formatSnoozeEnd } from '$dana/lib/dates';

const sunday = new Date(2026, 11, 20, 9, 30);

describe('calendarOf', () => {
	it('is Gregorian unless Jalali was chosen', () => {
		expect(calendarOf(undefined)).toBe('gregorian');
		expect(calendarOf('nonsense')).toBe('gregorian');
		expect(calendarOf('persian')).toBe('persian');
	});
});

describe('formatDay', () => {
	it('shows the Gregorian day in English', () => {
		expect(formatDay(sunday, 'en-US')).toBe('Sunday, December 20');
	});

	it('keeps the Gregorian calendar in fa-IR by default, with Persian digits', () => {
		const text = formatDay(sunday, 'fa-IR');
		expect(text).toContain('۲۰');
		expect(text).toContain('دسامبر');
	});

	it('shows the Solar Hijri date when asked', () => {
		const text = formatDay(sunday, 'fa-IR', 'persian');
		expect(text).toContain('آذر');
		expect(text).not.toContain('دسامبر');
	});
});

describe('formatDateTime and formatSnoozeEnd', () => {
	it('formats date and time, or nothing without a date', () => {
		expect(formatDateTime(null, 'en-US')).toBe('');
		expect(formatDateTime(sunday, 'en-US')).toContain('Dec 20, 2026');
	});

	it('shows only the time for a snooze that ends today, the date otherwise', () => {
		const later = new Date(2026, 11, 20, 12, 30);
		const tomorrow = new Date(2026, 11, 21, 8, 0);
		expect(formatSnoozeEnd(later, sunday, 'en-US')).not.toContain('Dec');
		expect(formatSnoozeEnd(tomorrow, sunday, 'en-US')).toContain('Dec 21, 2026');
	});
});
