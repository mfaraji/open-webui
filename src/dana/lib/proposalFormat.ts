// Pure helpers for the approval card and the Tasks page: reading the tool result, selection,
// dates ("2026-12-14 10:00" wall-clock text in the user's time zone), repeat rules and reminders.
import { isPersian, localizeDigits } from '$dana/lib/utils/digits';
import type { DanaProposal, ProposalItem, ProposalItemKind } from '$dana/lib/apis/dana';

/** The i18n `t` function, reduced to what these helpers need. */
export type Translate = (key: string, options?: Record<string, unknown>) => string;

export const PROPOSAL_TOOL_NAME = 'propose_actions';

const NS_PER_MS = 1_000_000;

// ---- Tool result -------------------------------------------------------------------------------

/**
 * Proposal id from the `propose_actions` result: the tool returns JSON, possibly wrapped in JSON
 * strings. An error result (`{error}`), a malformed one or a missing id gives null, so upstream's
 * plain rendering stays.
 */
export const parseProposalId = (result: unknown): string | null => {
	let value: unknown = result;
	for (let i = 0; i < 4 && typeof value === 'string'; i++) {
		try {
			value = JSON.parse(value);
		} catch {
			return null;
		}
	}
	if (typeof value !== 'object' || value === null || Array.isArray(value)) return null;
	const record = value as Record<string, unknown>;
	if (record.error) return null;
	const id = record.proposal_id;
	return typeof id === 'string' && id.trim() ? id.trim() : null;
};

// ---- Selection ---------------------------------------------------------------------------------

/** Items the user can still approve. */
export const pendingItems = (proposal: Pick<DanaProposal, 'items'> | null | undefined) =>
	(proposal?.items ?? []).filter((item) => item.status === 'proposed');

/** Pending proposals start with every waiting item ticked. */
export const initialSelection = (proposal: DanaProposal | null | undefined): Set<string> =>
	new Set(proposal?.status === 'pending' ? pendingItems(proposal).map((item) => item.id) : []);

/**
 * Keep the user's ticks across a refresh: ids that are no longer waiting drop out, items that
 * appeared since the last load start ticked.
 */
export const reconcileSelection = (
	previous: Set<string>,
	known: Set<string>,
	proposal: DanaProposal
): Set<string> => {
	const next = new Set<string>();
	for (const item of pendingItems(proposal)) {
		if (previous.has(item.id) || !known.has(item.id)) next.add(item.id);
	}
	return next;
};

/** Ticked items that can still be approved: stale ids never count. */
export const selectedCount = (
	selection: Set<string>,
	proposal: Pick<DanaProposal, 'items'> | null | undefined
) => pendingItems(proposal).filter((item) => selection.has(item.id)).length;

/** Ids to send in `selected`, in card order. */
export const selectedIds = (selection: Set<string>, proposal: Pick<DanaProposal, 'items'>) =>
	pendingItems(proposal)
		.filter((item) => selection.has(item.id))
		.map((item) => item.id);

export const failedCount = (proposal: Pick<DanaProposal, 'items'> | null | undefined) =>
	(proposal?.items ?? []).filter((item) => item.status === 'failed').length;

/** "Retry failed" shows on a partial proposal that still has failed items. */
export const canRetry = (proposal: DanaProposal | null | undefined) =>
	proposal?.status === 'partial' && failedCount(proposal) > 0;

export const itemHref = (item: ProposalItem): string => {
	if (item.kind === 'task') return '/tasks';
	if (item.kind === 'integration_call') return '/agent/work';
	if (item.kind === 'channel_delete') return '/agent/work';
	const eventId = item.result?.event_id;
	return eventId && item.kind !== 'event_delete'
		? `/calendar?event=${encodeURIComponent(eventId)}`
		: '/calendar';
};

// ---- Dates -------------------------------------------------------------------------------------

export type LocalMoment = {
	year: number;
	month: number;
	day: number;
	hour: number;
	minute: number;
	hasTime: boolean;
};

/** "2026-12-14 10:00", "2026-12-14T10:00" or "2026-12-14"; anything else is null. */
export const parseLocalMoment = (text: string | null | undefined): LocalMoment | null => {
	const match = /^(\d{4})-(\d{2})-(\d{2})(?:[ T](\d{2}):(\d{2}))?/.exec((text ?? '').trim());
	if (!match) return null;
	const [year, month, day] = [Number(match[1]), Number(match[2]), Number(match[3])];
	const hasTime = match[4] !== undefined;
	const [hour, minute] = hasTime ? [Number(match[4]), Number(match[5])] : [0, 0];
	if (month < 1 || month > 12 || day < 1 || day > 31 || hour > 23 || minute > 59) return null;
	const probe = new Date(Date.UTC(year, month - 1, day));
	if (probe.getUTCMonth() !== month - 1) return null;
	return { year, month, day, hour, minute, hasTime };
};

// The wall-clock text is formatted as if it were UTC, so no time zone can shift the shown day.
const asUtc = (m: LocalMoment) => new Date(Date.UTC(m.year, m.month - 1, m.day, m.hour, m.minute));

const locales = (lang: string | null | undefined) => ({
	primary: isPersian(lang) ? 'fa-IR-u-ca-persian' : (lang ?? 'en-US'),
	gregorian: isPersian(lang) ? 'fa-IR-u-ca-gregory' : (lang ?? 'en-US')
});

const safeFormat = (
	locale: string,
	options: Intl.DateTimeFormatOptions,
	date: Date,
	fallback: string
) => {
	try {
		return new Intl.DateTimeFormat(locale, { ...options, timeZone: 'UTC' }).format(date);
	} catch {
		return fallback;
	}
};

const pad = (value: number) => String(value).padStart(2, '0');
const isoDate = (m: LocalMoment) => `${m.year}-${pad(m.month)}-${pad(m.day)}`;
const isoTime = (m: LocalMoment) => `${pad(m.hour)}:${pad(m.minute)}`;

const sameDay = (a: LocalMoment, b: LocalMoment) =>
	a.year === b.year && a.month === b.month && a.day === b.day;

const formatDay = (m: LocalMoment, locale: string, withWeekday: boolean) =>
	safeFormat(
		locale,
		{
			...(withWeekday ? { weekday: 'short' } : {}),
			day: 'numeric',
			month: 'short',
			year: 'numeric'
		},
		asUtc(m),
		isoDate(m)
	);

const formatClock = (m: LocalMoment, lang: string | null | undefined) =>
	safeFormat(
		isPersian(lang) ? 'fa-IR' : (lang ?? 'en-US'),
		{ hour: 'numeric', minute: '2-digit', ...(isPersian(lang) ? { hour12: false } : {}) },
		asUtc(m),
		isoTime(m)
	);

export type FormattedWhen = {
	/** In the UI calendar: Jalali with Persian digits for Persian, the locale's own otherwise. */
	text: string;
	/** Persian only: the same moment in the Gregorian calendar. */
	gregorian: string | null;
};

/**
 * A start (and optional end) given as local wall-clock text, shown in the user's locale. Persian
 * gets a Jalali date with Persian digits plus the Gregorian date as `gregorian`. A range within
 * one day shows the date once. Text that is not a date is returned unchanged.
 */
export const formatWhen = (
	start: string | null | undefined,
	end: string | null | undefined,
	lang: string | null | undefined
): FormattedWhen | null => {
	if (!start) return null;
	const from = parseLocalMoment(start);
	if (!from) return { text: start, gregorian: null };
	const to = end ? parseLocalMoment(end) : null;
	const { primary, gregorian } = locales(lang);

	const comma = isPersian(lang) ? '، ' : ', ';
	const clock = (m: LocalMoment) => (m.hasTime ? formatClock(m, lang) : '');
	const full = (m: LocalMoment) =>
		[formatDay(m, primary, true), clock(m)].filter(Boolean).join(comma);

	let text: string;
	if (!to || (sameDay(from, to) && isoTime(from) === isoTime(to))) {
		text = full(from);
	} else if (sameDay(from, to)) {
		text = from.hasTime && to.hasTime ? `${full(from)} – ${clock(to)}` : full(from);
	} else {
		text = `${full(from)} – ${full(to)}`;
	}
	if (!isPersian(lang)) return { text, gregorian: null };

	const days = (m: LocalMoment) => formatDay(m, gregorian, false);
	const gregorianText = !to || sameDay(from, to) ? days(from) : `${days(from)} – ${days(to)}`;
	return { text, gregorian: gregorianText };
};

/** A task's due text from a proposal ("2026-12-14 23:59" is the end-of-day default, shown as a date). */
export const formatDueText = (
	due: string | null | undefined,
	lang: string | null | undefined
): FormattedWhen | null => {
	const moment = parseLocalMoment(due);
	if (!moment) return due ? { text: due, gregorian: null } : null;
	const dateOnly = !moment.hasTime || (moment.hour === 23 && moment.minute === 59);
	return formatWhen(
		dateOnly ? isoDate(moment) : `${isoDate(moment)} ${isoTime(moment)}`,
		null,
		lang
	);
};

// ---- Tasks (nanosecond timestamps) -------------------------------------------------------------

export const nsToMs = (ns: number) => Math.floor(ns / NS_PER_MS);

/** Date input value ("2026-12-14") for a due timestamp, in the browser's time zone. */
export const dueToInputValue = (ns: number | null | undefined): string => {
	if (!ns) return '';
	const date = new Date(nsToMs(ns));
	if (Number.isNaN(date.getTime())) return '';
	return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
};

/** A picked day becomes 23:59 local that day, as the assistant's due dates do; empty clears it. */
export const inputValueToDue = (value: string | null | undefined): number | null => {
	const moment = parseLocalMoment(value);
	if (!moment) return null;
	return new Date(moment.year, moment.month - 1, moment.day, 23, 59).getTime() * NS_PER_MS;
};

export const isOverdue = (dueNs: number | null | undefined, nowMs: number = Date.now()) =>
	!!dueNs && nsToMs(dueNs) < nowMs;

/** A due timestamp for display, in the UI calendar, with the Gregorian date alongside for Persian. */
export const formatDueNs = (
	ns: number | null | undefined,
	lang: string | null | undefined
): FormattedWhen | null => {
	const value = dueToInputValue(ns);
	return value ? formatWhen(value, null, lang) : null;
};

// ---- Repeat rules ------------------------------------------------------------------------------

const WEEKDAYS = ['SU', 'MO', 'TU', 'WE', 'TH', 'FR', 'SA'] as const;

const weekdayName = (code: string, lang: string | null | undefined) => {
	const index = WEEKDAYS.indexOf(code as (typeof WEEKDAYS)[number]);
	if (index < 0) return null;
	// 2024-01-07 was a Sunday.
	const date = new Date(Date.UTC(2024, 0, 7 + index));
	try {
		return new Intl.DateTimeFormat(isPersian(lang) ? 'fa-IR' : (lang ?? 'en-US'), {
			weekday: 'long',
			timeZone: 'UTC'
		}).format(date);
	} catch {
		return code;
	}
};

const joinList = (items: string[], lang: string | null | undefined) => {
	try {
		return new Intl.ListFormat(isPersian(lang) ? 'fa-IR' : (lang ?? 'en-US'), {
			style: 'long',
			type: 'conjunction'
		}).format(items);
	} catch {
		return items.join(', ');
	}
};

export type ParsedRule = Record<string, string>;

export const parseRrule = (rrule: string | null | undefined): ParsedRule | null => {
	let text = (rrule ?? '').trim();
	if (!text) return null;
	if (/^RRULE:/i.test(text)) text = text.slice(6);
	const parts: ParsedRule = {};
	for (const piece of text.split(';')) {
		const [key, ...rest] = piece.split('=');
		const value = rest.join('=').trim();
		if (!key.trim() || !value) return null;
		parts[key.trim().toUpperCase()] = value.toUpperCase();
	}
	return parts.FREQ ? parts : null;
};

/**
 * A repeat rule in plain words ("Every week, Saturday and Monday"), or null when the rule uses
 * something not worded here (the card then shows the raw rule).
 */
export const describeRepeat = (
	rrule: string | null | undefined,
	t: Translate,
	lang: string | null | undefined
): string | null => {
	const rule = parseRrule(rrule);
	if (!rule) return null;
	const { FREQ, INTERVAL, BYDAY, BYMONTHDAY, COUNT, UNTIL, WKST, ...rest } = rule;
	void WKST;
	if (Object.keys(rest).length) return null;
	if (BYDAY && FREQ !== 'WEEKLY') return null;
	if (BYMONTHDAY && FREQ !== 'MONTHLY') return null;
	if (COUNT && UNTIL) return null;

	const interval = INTERVAL ? Number(INTERVAL) : 1;
	if (!Number.isInteger(interval) || interval < 1) return null;
	const n = localizeDigits(interval, lang);

	let base: string;
	if (FREQ === 'DAILY') {
		base = interval === 1 ? t('Every day') : t('Every {{n}} days', { n });
	} else if (FREQ === 'WEEKLY') {
		base = interval === 1 ? t('Every week') : t('Every {{n}} weeks', { n });
		if (BYDAY) {
			const codes = BYDAY.split(',');
			if (codes.some((code) => !WEEKDAYS.includes(code as (typeof WEEKDAYS)[number]))) return null;
			const isWeekdays =
				interval === 1 &&
				codes.length === 5 &&
				['MO', 'TU', 'WE', 'TH', 'FR'].every((code) => codes.includes(code));
			if (isWeekdays) {
				base = t('Every weekday');
			} else {
				const names = codes.map((code) => weekdayName(code, lang) ?? code);
				base = t('{{rule}}, {{days}}', { rule: base, days: joinList(names, lang) });
			}
		}
	} else if (FREQ === 'MONTHLY') {
		base = interval === 1 ? t('Every month') : t('Every {{n}} months', { n });
		if (BYMONTHDAY) {
			const days = BYMONTHDAY.split(',').map(Number);
			if (days.some((day) => !Number.isInteger(day) || day < 1 || day > 31)) return null;
			base = t('{{rule}}, on day {{days}}', {
				rule: base,
				days: joinList(
					days.map((day) => localizeDigits(day, lang)),
					lang
				)
			});
		}
	} else if (FREQ === 'YEARLY') {
		base = interval === 1 ? t('Every year') : t('Every {{n}} years', { n });
	} else {
		return null;
	}

	if (COUNT) {
		const count = Number(COUNT);
		if (!Number.isInteger(count) || count < 1) return null;
		return t('{{rule}}, {{n}} times', { rule: base, n: localizeDigits(count, lang) });
	}
	if (UNTIL) {
		const match = /^(\d{4})(\d{2})(\d{2})/.exec(UNTIL);
		if (!match) return null;
		const day = `${match[1]}-${match[2]}-${match[3]}`;
		const until = parseLocalMoment(day) ? formatWhen(day, null, lang) : null;
		if (!until) return null;
		return t('{{rule}}, until {{date}}', { rule: base, date: until.text });
	}
	return base;
};

// ---- Reminder ----------------------------------------------------------------------------------

/**
 * "Reminder: 10 minutes before"; null when there is none to show. 0 means at the start time.
 * Whole days and hours are worded as such.
 */
export const describeReminder = (
	minutes: number | null | undefined,
	t: Translate,
	lang: string | null | undefined
): string | null => {
	if (minutes === null || minutes === undefined || !Number.isFinite(minutes) || minutes < 0) {
		return null;
	}
	if (minutes === 0) return t('Reminder at the start time');
	const [value, unit] =
		minutes % 1440 === 0
			? [minutes / 1440, 'day']
			: minutes % 60 === 0
				? [minutes / 60, 'hour']
				: [minutes, 'minute'];
	let amount: string;
	try {
		amount = new Intl.NumberFormat(isPersian(lang) ? 'fa-IR' : (lang ?? 'en-US'), {
			style: 'unit',
			unit,
			unitDisplay: 'long'
		}).format(value);
	} catch {
		amount = `${localizeDigits(value, lang)} ${unit}`;
	}
	return t('Reminder: {{amount}} before', { amount });
};

// ---- Labels ------------------------------------------------------------------------------------

export const kindLabel = (kind: ProposalItemKind, t: Translate): string => {
	switch (kind) {
		case 'task':
			return t('Task');
		case 'event_create':
			return t('New event');
		case 'event_update':
			return t('Change event');
		case 'event_delete':
			return t('Delete event');
		case 'integration_call':
			return t('Integration action');
		case 'channel_delete':
			return t('Delete channel');
		default:
			return kind;
	}
};

// ---- Card details ------------------------------------------------------------------------------

/** A piece of text on the card. `raw` is a repeat rule that could not be worded: show it left-to-right. */
export type Piece = { text: string; alt?: string | null; raw?: boolean };

/** One labelled line on a card row; `before` is the old value of a change ("before -> after"). */
export type DetailLine = { label: string; value: Piece; before?: Piece | null };

const whenPiece = (
	start: string | null | undefined,
	end: string | null | undefined,
	lang: string | null | undefined
): Piece | null => {
	const when = formatWhen(start, end, lang);
	return when ? { text: when.text, alt: when.gregorian } : null;
};

/** A repeat rule worded, or raw when it cannot be; no rule reads as "Does not repeat". */
export const repeatPiece = (
	rrule: string | null | undefined,
	t: Translate,
	lang: string | null | undefined
): Piece => {
	if (!rrule || !rrule.trim()) return { text: t('Does not repeat') };
	const words = describeRepeat(rrule, t, lang);
	return words ? { text: words } : { text: rrule.trim(), raw: true };
};

const nextPiece = (next: string[] | null | undefined, lang: string | null | undefined) => {
	const shown = (next ?? [])
		.slice(0, 3)
		.map((value) => formatWhen(value, null, lang)?.text)
		.filter((value): value is string => !!value);
	return shown.length > 1 ? { text: shown.join(isPersian(lang) ? '، ' : ', ') } : null;
};

/** What a row shows under its title, by kind. Empty values are left out. */
export const buildDetails = (
	item: Pick<ProposalItem, 'kind' | 'show'>,
	t: Translate,
	lang: string | null | undefined
): DetailLine[] => {
	const { show } = item;
	const lines: DetailLine[] = [];
	const add = (label: string, value: Piece | null | undefined, before?: Piece | null) => {
		if (value && value.text) lines.push({ label, value, ...(before ? { before } : {}) });
	};
	const reminder = describeReminder(show.reminder_minutes, t, lang);

	if (item.kind === 'task') {
		const due = formatDueText(show.due, lang);
		add(t('Due'), due ? { text: due.text, alt: due.gregorian } : null);
		add(t('Notes'), show.notes ? { text: show.notes } : null);
	} else if (item.kind === 'event_create') {
		add(t('When'), whenPiece(show.start, show.end, lang));
		if (show.repeat) {
			add(t('Repeat'), repeatPiece(show.repeat, t, lang));
			add(t('Next'), nextPiece(show.next, lang));
		}
		add(t('Where'), show.location ? { text: show.location } : null);
		add(t('Reminder'), reminder ? { text: reminder } : null);
	} else if (item.kind === 'event_update') {
		const before = show.before;
		if (before && show.title && before.title !== show.title) {
			add(t('Title'), { text: show.title }, { text: before.title });
		}
		const timeChanged = !!before && (before.start !== show.start || before.end !== show.end);
		add(
			t('When'),
			whenPiece(show.start, show.end, lang),
			timeChanged ? whenPiece(before?.start, before?.end, lang) : null
		);
		if (before && (before.repeat ?? null) !== (show.repeat ?? null)) {
			add(t('Repeat'), repeatPiece(show.repeat, t, lang), repeatPiece(before.repeat, t, lang));
			add(t('Next'), nextPiece(show.next, lang));
		}
		add(t('Reminder'), reminder ? { text: reminder } : null);
	} else if (item.kind === 'event_delete') {
		add(t('When'), whenPiece(show.before?.start, show.before?.end, lang));
		if (show.before?.repeat) add(t('Repeat'), repeatPiece(show.before.repeat, t, lang));
	} else if (item.kind === 'integration_call') {
		add(t('Workflow'), show.workflow ? { text: show.workflow } : null);
		// The exact call that will be made: shown as written, left to right.
		add(t('Sends'), show.details ? { text: show.details, raw: true } : null);
	} else if (item.kind === 'channel_delete') {
		// Its conversation goes; its ongoing work is kept and moves to the main conversation.
		add(
			t('Moves to the main conversation'),
			show.workflows?.length ? { text: show.workflows.join((lang ?? '').startsWith('fa') ? '، ' : ', ') } : null
		);
	}
	return lines;
};
