import { derived } from 'svelte/store';

import { settings } from '$lib/stores';
import { CALENDAR_SETTING, calendarOf, type CalendarPref } from '$dana/lib/dates';

/** The person's calendar for dates on the assistant's pages, from their settings. */
export const calendarPref = derived(
	settings,
	($settings): CalendarPref =>
		calendarOf(($settings as Record<string, unknown> | undefined)?.[CALENDAR_SETTING])
);
