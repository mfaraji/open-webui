// Pure helpers for the agent's Ongoing work screen and the result card in the conversation.
import { formatDateTime, type CalendarPref } from '$dana/lib/dates';
import type {
	AgentWorkflow,
	WorkflowDelivery,
	WorkflowFilter,
	WorkflowSchedule
} from '$dana/lib/apis/dana';

export type WorkState = 'active' | 'paused' | 'ended' | 'failing';

type Translate = (key: string, options?: Record<string, unknown>) => string;

/** Ended and paused win; an active workflow whose last run failed says so until a run succeeds. */
export const workflowState = (item: Pick<AgentWorkflow, 'status' | 'failing'>): WorkState =>
	item.status === 'ended' ? 'ended' : item.status === 'paused' ? 'paused' : item.failing ? 'failing' : 'active';

/**
 * What the latest cycle of a workflow is doing, apart from its lifecycle (active / paused / ended):
 * an approval still waiting wins over everything, so a workflow never looks finished while something
 * it asked for is undecided. Null when there is nothing to say yet (never ran, nothing scheduled).
 */
export type ExecutionStatus = 'scheduled' | 'running' | 'completed' | 'awaiting_approval' | 'failed';

export const executionStatus = (
	item: Pick<AgentWorkflow, 'status' | 'failing' | 'running' | 'approvals_waiting' | 'next_run_at' | 'last_run'>
): ExecutionStatus | null => {
	if ((item.approvals_waiting ?? 0) > 0) return 'awaiting_approval';
	if (item.running) return 'running';
	if (item.failing || item.last_run?.status === 'error') return 'failed';
	if (item.status === 'active' && item.next_run_at) return 'scheduled';
	if (item.last_run?.status === 'success') return 'completed';
	return null;
};

/** The list for a filter segment: Active includes the failing ones. */
export const filterWorkflows = (items: AgentWorkflow[], filter: WorkflowFilter): AgentWorkflow[] =>
	filter === 'all' ? items : items.filter((item) => item.status === filter);

export const countByStatus = (items: AgentWorkflow[]): Record<'active' | 'paused' | 'ended', number> => {
	const counts = { active: 0, paused: 0, ended: 0 };
	for (const item of items) if (item.status in counts) counts[item.status] += 1;
	return counts;
};

/** Swaps in a workflow the server answered with; unknown ones are left out (they are not on this list). */
export const replaceWorkflow = (items: AgentWorkflow[], updated: AgentWorkflow): AgentWorkflow[] =>
	items.map((item) => (item.id === updated.id ? { ...item, ...updated } : item));

/** Server times are seconds; Date wants milliseconds. */
export const secondsToDate = (seconds: number | null | undefined): Date | null =>
	seconds ? new Date(seconds * 1000) : null;

/**
 * A short date and time in the reader's locale. Gregorian unless the person chose Jalali (see
 * `$dana/lib/dates`); Persian digits in fa-IR either way.
 */
export const formatWhen = (date: Date | null, locale: string, calendar: CalendarPref = 'gregorian'): string =>
	formatDateTime(date, locale, calendar);

const WEEKDAY_INDEX: Record<string, number> = { mo: 1, tu: 2, we: 3, th: 4, fr: 5, sa: 6, su: 7 };

const formatNumber = (value: number, locale: string) => {
	try {
		return new Intl.NumberFormat(locale).format(value);
	} catch {
		return String(value);
	}
};

/** `HH:MM` as a clock time. The time is already in the person's timezone, so it is not converted. */
export const formatClock = (at: string | undefined, locale: string): string | null => {
	const match = /^(\d{1,2}):(\d{2})$/.exec(at ?? '');
	if (!match) return null;
	const date = new Date(Date.UTC(2024, 0, 1, Number(match[1]), Number(match[2])));
	try {
		return new Intl.DateTimeFormat(locale, { hour: 'numeric', minute: '2-digit', timeZone: 'UTC' }).format(date);
	} catch {
		return at ?? null;
	}
};

/** `YYYY-MM-DD` as a date in the reader's calendar. */
export const formatDay = (day: string | undefined, locale: string): string | null => {
	const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(day ?? '');
	if (!match) return null;
	const date = new Date(Date.UTC(Number(match[1]), Number(match[2]) - 1, Number(match[3])));
	try {
		return new Intl.DateTimeFormat(locale, { dateStyle: 'medium', timeZone: 'UTC' }).format(date);
	} catch {
		return day ?? null;
	}
};

const weekdayNames = (days: string[] | undefined, locale: string): string => {
	const names: string[] = [];
	for (const day of days ?? []) {
		const index = WEEKDAY_INDEX[day];
		if (!index) continue;
		try {
			names.push(
				new Intl.DateTimeFormat(locale, { weekday: 'long', timeZone: 'UTC' }).format(
					new Date(Date.UTC(2024, 0, index))
				)
			);
		} catch {
			names.push(day);
		}
	}
	try {
		return new Intl.ListFormat(locale, { style: 'long', type: 'conjunction' }).format(names);
	} catch {
		return names.join(', ');
	}
};

/**
 * The schedule in words, in the reader's language and calendar. Null (a rule the structured form
 * cannot express) reads "Custom schedule". Strings are whole phrases so each language can order them.
 */
export const scheduleText = (
	schedule: WorkflowSchedule | null | undefined,
	locale: string,
	t: Translate
): string => {
	if (!schedule) return t('Custom schedule');
	const interval = schedule.interval && schedule.interval > 1 ? schedule.interval : 1;
	const n = formatNumber(interval, locale);
	const clock = formatClock(schedule.at, locale);
	const at = clock ? t('at {{time}}', { time: clock }) : '';
	let base: string;
	switch (schedule.type) {
		case 'once': {
			const day = formatDay(schedule.start_date, locale);
			base = day ? t('Once on {{date}}', { date: day }) : t('Once');
			break;
		}
		case 'hourly':
			return withEnd(interval > 1 ? t('Every {{n}} hours', { n }) : t('Every hour'), schedule, locale, t);
		case 'daily':
			base = interval > 1 ? t('Every {{n}} days', { n }) : t('Every day');
			break;
		case 'weekly': {
			const days = weekdayNames(schedule.days, locale);
			if (days) base = interval > 1 ? t('Every {{n}} weeks on {{days}}', { n, days }) : t('Every {{days}}', { days });
			else base = interval > 1 ? t('Every {{n}} weeks', { n }) : t('Every week');
			break;
		}
		case 'monthly': {
			const day = schedule.day_of_month ? formatNumber(schedule.day_of_month, locale) : '';
			if (day) base = interval > 1 ? t('Every {{n}} months on day {{day}}', { n, day }) : t('Every month on day {{day}}', { day });
			else base = interval > 1 ? t('Every {{n}} months', { n }) : t('Every month');
			break;
		}
		default:
			return t('Custom schedule');
	}
	return withEnd(at ? `${base} ${at}` : base, schedule, locale, t);
};

const withEnd = (text: string, schedule: WorkflowSchedule, locale: string, t: Translate): string => {
	if (schedule.type === 'once') return text;
	const until = formatDay(schedule.end_date, locale);
	if (until) return `${text} · ${t('until {{date}}', { date: until })}`;
	if (schedule.count) return `${text} · ${t('{{n}} times', { n: formatNumber(schedule.count, locale) })}`;
	return text;
};

export type DeliveryState = 'delivered' | 'failed' | 'pending';

/**
 * Whether a run's result reached the person. The result card in the conversation is the delivery;
 * a failed card or a failed push means something did not arrive. No row (older runs) says nothing.
 */
export const deliveryState = (delivery: WorkflowDelivery | null | undefined): DeliveryState | null => {
	if (!delivery) return null;
	if (delivery.card_status === 'failed' || delivery.push_status === 'failed') return 'failed';
	// Written before anything is sent, finished in the background (also after a restart).
	if (delivery.card_status === 'pending' || delivery.push_status === 'pending') return 'pending';
	if (delivery.card_status === 'posted') return 'delivered';
	// Sent as a notification only (the workflow's destination).
	if (delivery.card_status === 'skipped' && delivery.push_status === 'sent') return 'delivered';
	return null;
};

export type WorkflowResult = {
	automation_id: string;
	name: string;
	run_id: string;
	run_chat_id: string | null;
	status: 'success' | 'error';
	error: string | null;
};

/** The `meta.dana.workflow_result` of an assistant message, if it is a workflow result card. */
export const workflowResultOf = (message: unknown): WorkflowResult | null => {
	const raw = (message as { meta?: { dana?: { workflow_result?: unknown } } } | null | undefined)?.meta?.dana
		?.workflow_result as Partial<WorkflowResult> | undefined;
	if (!raw || typeof raw !== 'object') return null;
	return {
		automation_id: String(raw.automation_id ?? ''),
		name: String(raw.name ?? ''),
		run_id: String(raw.run_id ?? ''),
		run_chat_id: raw.run_chat_id ? String(raw.run_chat_id) : null,
		status: raw.status === 'error' ? 'error' : 'success',
		error: raw.error ? String(raw.error) : null
	};
};

export type HandoffNote = {
	delegation_id: string;
	/** The conversation the work was done in (linked, not listed in the sidebar). */
	dana_chat_id: string | null;
	source_chat_id: string | null;
	source_title: string;
	instruction: string;
	status: string;
};

/**
 * The `meta.dana.delegation_note` of an assistant message: work sent from a chat for this channel.
 * Null for any other message.
 */
export const handoffNoteOf = (message: unknown): HandoffNote | null => {
	const raw = (message as { meta?: { dana?: { delegation_note?: unknown } } } | null | undefined)?.meta
		?.dana?.delegation_note as Partial<HandoffNote> | undefined;
	if (!raw || typeof raw !== 'object' || !raw.delegation_id) return null;
	return {
		delegation_id: String(raw.delegation_id),
		dana_chat_id: raw.dana_chat_id ? String(raw.dana_chat_id) : null,
		source_chat_id: raw.source_chat_id ? String(raw.source_chat_id) : null,
		source_title: String(raw.source_title ?? ''),
		instruction: String(raw.instruction ?? ''),
		status: String(raw.status ?? '')
	};
};

/**
 * One line of a result message for its collapsed card: the first line with words, without
 * markdown marks, cut at `max` characters. Empty when there is nothing to show.
 */
export const resultPreview = (content: unknown, max = 160): string => {
	if (typeof content !== 'string') return '';
	const line = content
		.split(/\r?\n/)
		.map((text) =>
			text
				.replace(/^\s{0,3}(#{1,6}|[-*+>]|\d+[.)])\s+/, '')
				.replace(/[*_`~]+/g, '')
				.replace(/!?\[([^\]]*)\]\([^)]*\)/g, '$1')
				.trim()
		)
		.find((text) => /[\p{L}\p{N}]/u.test(text));
	if (!line) return '';
	const chars = Array.from(line);
	return chars.length > max ? `${chars.slice(0, max - 1).join('').trimEnd()}…` : line;
};
