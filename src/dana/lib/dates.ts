// Dates on the assistant's pages. One place decides the calendar: the person's own setting
// (`settings.danaCalendar`, see `$dana/lib/stores/calendar`): Gregorian by default (with Persian digits in fa-IR), or Jalali (Solar Hijri).
// Only the way dates are *shown* changes; nothing stored or scheduled depends on it.
export type CalendarPref = 'gregorian' | 'persian';

export const CALENDAR_SETTING = 'danaCalendar';
export const CALENDAR_CHOICES: CalendarPref[] = ['gregorian', 'persian'];

export const calendarOf = (value: unknown): CalendarPref =>
	value === 'persian' ? 'persian' : 'gregorian';

const format = (
	date: Date,
	locale: string,
	pref: CalendarPref,
	options: Intl.DateTimeFormatOptions
): string => {
	const calendar = pref === 'persian' ? 'persian' : 'gregory';
	try {
		return new Intl.DateTimeFormat(locale, { ...options, calendar }).format(date);
	} catch {
		return date.toLocaleString();
	}
};

/** "Sunday, December 20" (or its Jalali / Persian-digit form). */
export const formatDay = (date: Date, locale: string, pref: CalendarPref = 'gregorian'): string =>
	format(date, locale, pref, { weekday: 'long', month: 'long', day: 'numeric' });

/** A short date and time. */
export const formatDateTime = (
	date: Date | null,
	locale: string,
	pref: CalendarPref = 'gregorian'
): string => (date ? format(date, locale, pref, { dateStyle: 'medium', timeStyle: 'short' }) : '');

/** Just the clock time. */
export const formatTime = (date: Date, locale: string): string => {
	try {
		return new Intl.DateTimeFormat(locale, { timeStyle: 'short' }).format(date);
	} catch {
		return date.toLocaleTimeString();
	}
};

/** When a snooze ends: the time alone if it is today, else the day and time. */
export const formatSnoozeEnd = (
	until: Date,
	now: Date,
	locale: string,
	pref: CalendarPref = 'gregorian'
): string => {
	const sameDay =
		until.getFullYear() === now.getFullYear() &&
		until.getMonth() === now.getMonth() &&
		until.getDate() === now.getDate();
	return sameDay ? formatTime(until, locale) : formatDateTime(until, locale, pref);
};
