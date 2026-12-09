import { describe, expect, it } from 'vitest';

import type { DanaProposal, ProposalItem } from '$dana/lib/apis/dana';
import {
	buildDetails,
	canRetry,
	describeReminder,
	describeRepeat,
	dueToInputValue,
	formatDueText,
	formatWhen,
	initialSelection,
	inputValueToDue,
	isOverdue,
	itemHref,
	kindLabel,
	parseLocalMoment,
	parseProposalId,
	reconcileSelection,
	repeatPiece,
	selectedCount,
	selectedIds,
	type Translate
} from '$dana/lib/proposalFormat';

// Echoes the key with {{placeholders}} filled, so the tests read the English templates.
const t: Translate = (key, options = {}) =>
	key.replace(/\{\{(\w+)\}\}/g, (_, name) => String(options[name] ?? ''));

const item = (
	id: string,
	status: ProposalItem['status'] = 'proposed',
	kind: ProposalItem['kind'] = 'task'
) => ({ id, kind, status, show: {} }) as ProposalItem;

const proposal = (
	items: ProposalItem[],
	status: DanaProposal['status'] = 'pending'
): DanaProposal => ({
	id: 'p1',
	title: 'Follow-ups',
	time_zone: 'Asia/Tehran',
	status,
	chat_id: 'c1',
	items
});

describe('parseProposalId', () => {
	it('reads the id from the tool result JSON', () => {
		expect(parseProposalId('{"status":"waiting_for_approval","proposal_id":"abc123"}')).toBe(
			'abc123'
		);
	});

	it('unwraps JSON-encoded strings and accepts objects', () => {
		expect(parseProposalId(JSON.stringify('{"proposal_id":"x1"}'))).toBe('x1');
		expect(parseProposalId({ proposal_id: 'x2' })).toBe('x2');
	});

	it('returns null for errors, junk and missing ids', () => {
		expect(parseProposalId('{"error":"Not proposed: bad date"}')).toBeNull();
		expect(parseProposalId('{"error":"x","proposal_id":"abc"}')).toBeNull();
		expect(parseProposalId('Error: boom')).toBeNull();
		expect(parseProposalId('')).toBeNull();
		expect(parseProposalId(undefined)).toBeNull();
		expect(parseProposalId('[1,2]')).toBeNull();
		expect(parseProposalId('{"proposal_id":""}')).toBeNull();
		expect(parseProposalId('{"proposal_id":5}')).toBeNull();
	});
});

describe('selection', () => {
	const open = proposal([item('a'), item('b'), item('c', 'done')]);

	it('starts with every waiting item ticked, none once finished', () => {
		expect([...initialSelection(open)]).toEqual(['a', 'b']);
		expect(initialSelection(proposal([item('a', 'done')], 'applied')).size).toBe(0);
		expect(initialSelection(null).size).toBe(0);
	});

	it('counts only ticked items that are still waiting', () => {
		expect(selectedCount(new Set(['a', 'c', 'zzz']), open)).toBe(1);
		expect(selectedCount(new Set(), open)).toBe(0);
		expect(selectedCount(new Set(['a']), null)).toBe(0);
	});

	it('sends ids in card order', () => {
		expect(selectedIds(new Set(['b', 'a', 'c']), open)).toEqual(['a', 'b']);
	});

	it('keeps ticks across a refresh and ticks new items', () => {
		const known = new Set(['a', 'b']);
		const previous = new Set(['a']); // the user unticked b
		const refreshed = proposal([item('a'), item('b'), item('n'), item('c', 'done')]);
		expect([...reconcileSelection(previous, known, refreshed)].sort()).toEqual(['a', 'n']);
		const finished = proposal([item('a', 'done'), item('b', 'skipped')], 'applied');
		expect(reconcileSelection(previous, known, finished).size).toBe(0);
	});

	it('offers a retry only for a partial proposal with failures', () => {
		expect(canRetry(proposal([item('a', 'failed'), item('b', 'done')], 'partial'))).toBe(true);
		expect(canRetry(proposal([item('a', 'failed')], 'applied'))).toBe(false);
		expect(canRetry(proposal([item('a', 'done')], 'partial'))).toBe(false);
		expect(canRetry(null)).toBe(false);
	});
});

describe('itemHref', () => {
	it('links tasks to /tasks and events to the calendar', () => {
		expect(itemHref(item('a'))).toBe('/tasks');
		expect(itemHref({ ...item('a', 'done', 'event_create'), result: { event_id: 'e 1' } })).toBe(
			'/calendar?event=e%201'
		);
		expect(itemHref({ ...item('a', 'done', 'event_delete'), result: { event_id: 'e1' } })).toBe(
			'/calendar'
		);
		expect(itemHref(item('a', 'done', 'event_update'))).toBe('/calendar');
	});
});

describe('parseLocalMoment', () => {
	it('reads wall-clock text with or without a time', () => {
		expect(parseLocalMoment('2026-12-14 10:05')).toEqual({
			year: 2026,
			month: 12,
			day: 14,
			hour: 10,
			minute: 5,
			hasTime: true
		});
		expect(parseLocalMoment('2026-12-14')).toMatchObject({ hour: 0, hasTime: false });
		expect(parseLocalMoment('2026-12-14T09:30')).toMatchObject({ hour: 9, minute: 30 });
	});

	it('rejects impossible dates', () => {
		expect(parseLocalMoment('2026-02-31')).toBeNull();
		expect(parseLocalMoment('2026-13-01')).toBeNull();
		expect(parseLocalMoment('2026-12-14 25:00')).toBeNull();
		expect(parseLocalMoment('tomorrow')).toBeNull();
		expect(parseLocalMoment(null)).toBeNull();
	});
});

describe('formatWhen', () => {
	it('shows a Jalali date with Persian digits and the Gregorian date alongside in Persian', () => {
		const when = formatWhen('2026-12-14 10:00', null, 'fa-IR');
		expect(when).not.toBeNull();
		// 14 Dec 2026 is 23 Azar 1405.
		expect(when!.text).toContain('۱۴۰۵');
		expect(when!.text).toContain('۲۳');
		expect(when!.text).toContain('۱۰:۰۰');
		expect(when!.text).not.toMatch(/[0-9]/);
		expect(when!.gregorian).toContain('۲۰۲۶');
		expect(when!.gregorian).toContain('۱۴');
	});

	it('uses the locale and no second calendar outside Persian', () => {
		const when = formatWhen('2026-12-14 10:00', null, 'en-US');
		expect(when!.gregorian).toBeNull();
		expect(when!.text).toMatch(/Dec/);
		expect(when!.text).toMatch(/2026/);
		expect(when!.text).toMatch(/10:00/);
		expect(when!.text).not.toContain('،');
	});

	it('does not shift the day with the machine time zone', () => {
		expect(formatWhen('2026-12-14 23:30', null, 'en-US')!.text).toMatch(/14/);
		expect(formatWhen('2026-12-14 00:15', null, 'en-US')!.text).toMatch(/14/);
	});

	it('shows the date once for a range inside one day', () => {
		const text = formatWhen('2026-12-14 10:00', '2026-12-14 11:30', 'en-US')!.text;
		expect(text.match(/2026/g)).toHaveLength(1);
		expect(text).toMatch(/10:00.*–.*11:30/);
	});

	it('shows both ends across days, and a date only for all-day', () => {
		const text = formatWhen('2026-12-14 22:00', '2026-12-15 02:00', 'en-US')!.text;
		expect(text.match(/2026/g)).toHaveLength(2);
		expect(formatWhen('2026-12-14', null, 'en-US')!.text).not.toMatch(/:/);
	});

	it('returns null for nothing and the text itself when it is not a date', () => {
		expect(formatWhen(null, null, 'en-US')).toBeNull();
		expect(formatWhen('next week', null, 'en-US')).toEqual({ text: 'next week', gregorian: null });
	});
});

describe('formatDueText', () => {
	it('drops the end-of-day default time', () => {
		expect(formatDueText('2026-12-14 23:59', 'en-US')!.text).not.toMatch(/:/);
		expect(formatDueText('2026-12-14 16:00', 'en-US')!.text).toMatch(/4:00|16:00/);
		expect(formatDueText(null, 'en-US')).toBeNull();
	});
});

describe('task due dates', () => {
	it('round-trips a picked day through the 23:59 local default', () => {
		const ns = inputValueToDue('2026-12-14')!;
		expect(dueToInputValue(ns)).toBe('2026-12-14');
		expect(new Date(ns / 1e6).getHours()).toBe(23);
	});

	it('clears on empty or invalid input', () => {
		expect(inputValueToDue('')).toBeNull();
		expect(inputValueToDue('nope')).toBeNull();
		expect(dueToInputValue(null)).toBe('');
	});

	it('knows when a task is overdue', () => {
		const now = new Date(2026, 11, 14, 12, 0).getTime();
		expect(isOverdue(new Date(2026, 11, 13, 23, 59).getTime() * 1e6, now)).toBe(true);
		expect(isOverdue(new Date(2026, 11, 14, 23, 59).getTime() * 1e6, now)).toBe(false);
		expect(isOverdue(null, now)).toBe(false);
	});
});

describe('describeRepeat', () => {
	it('words the common rules', () => {
		expect(describeRepeat('FREQ=DAILY', t, 'en-US')).toBe('Every day');
		expect(describeRepeat('RRULE:FREQ=DAILY;INTERVAL=3', t, 'en-US')).toBe('Every 3 days');
		expect(describeRepeat('FREQ=WEEKLY', t, 'en-US')).toBe('Every week');
		expect(describeRepeat('FREQ=WEEKLY;INTERVAL=2', t, 'en-US')).toBe('Every 2 weeks');
		expect(describeRepeat('FREQ=MONTHLY', t, 'en-US')).toBe('Every month');
		expect(describeRepeat('FREQ=YEARLY', t, 'en-US')).toBe('Every year');
	});

	it('names the weekdays in the UI language', () => {
		expect(describeRepeat('FREQ=WEEKLY;BYDAY=SA,MO', t, 'en-US')).toBe(
			'Every week, Saturday and Monday'
		);
		expect(describeRepeat('FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR', t, 'en-US')).toBe('Every weekday');
		const fa = describeRepeat('FREQ=WEEKLY;BYDAY=SA,MO', t, 'fa-IR');
		expect(fa).toContain('شنبه');
		expect(fa).toContain('دوشنبه');
	});

	it('words month days, counts and end dates', () => {
		expect(describeRepeat('FREQ=MONTHLY;BYMONTHDAY=15', t, 'en-US')).toBe('Every month, on day 15');
		expect(describeRepeat('FREQ=DAILY;COUNT=5', t, 'en-US')).toBe('Every day, 5 times');
		expect(describeRepeat('FREQ=WEEKLY;UNTIL=20261231T000000Z', t, 'en-US')).toMatch(
			/^Every week, until .*2026/
		);
	});

	it('uses Persian digits in Persian', () => {
		expect(describeRepeat('FREQ=DAILY;INTERVAL=2', t, 'fa-IR')).toBe('Every ۲ days');
		expect(describeRepeat('FREQ=DAILY;COUNT=10', t, 'fa-IR')).toContain('۱۰');
	});

	it('gives up on rules it cannot word, so the raw rule shows', () => {
		expect(describeRepeat('FREQ=MONTHLY;BYDAY=1MO', t, 'en-US')).toBeNull();
		expect(describeRepeat('FREQ=YEARLY;BYMONTH=3', t, 'en-US')).toBeNull();
		expect(describeRepeat('FREQ=DAILY;BYSETPOS=1', t, 'en-US')).toBeNull();
		expect(describeRepeat('FREQ=DAILY;COUNT=2;UNTIL=20261231', t, 'en-US')).toBeNull();
		expect(describeRepeat('FREQ=HOURLY', t, 'en-US')).toBeNull();
		expect(describeRepeat('FREQ=WEEKLY;BYDAY=XX', t, 'en-US')).toBeNull();
		expect(describeRepeat('FREQ=DAILY;INTERVAL=0', t, 'en-US')).toBeNull();
		expect(describeRepeat('nonsense', t, 'en-US')).toBeNull();
		expect(describeRepeat(null, t, 'en-US')).toBeNull();
	});
});

describe('describeReminder', () => {
	it('words minutes, hours and days', () => {
		expect(describeReminder(10, t, 'en-US')).toBe('Reminder: 10 minutes before');
		expect(describeReminder(60, t, 'en-US')).toBe('Reminder: 1 hour before');
		expect(describeReminder(1440, t, 'en-US')).toBe('Reminder: 1 day before');
		expect(describeReminder(90, t, 'en-US')).toBe('Reminder: 90 minutes before');
	});

	it('handles the start time, none, and Persian digits', () => {
		expect(describeReminder(0, t, 'en-US')).toBe('Reminder at the start time');
		expect(describeReminder(null, t, 'en-US')).toBeNull();
		expect(describeReminder(undefined, t, 'en-US')).toBeNull();
		expect(describeReminder(-5, t, 'en-US')).toBeNull();
		expect(describeReminder(15, t, 'fa-IR')).toContain('۱۵');
	});
});

describe('kindLabel', () => {
	it('names each kind', () => {
		expect(kindLabel('task', t)).toBe('Task');
		expect(kindLabel('event_create', t)).toBe('New event');
		expect(kindLabel('event_update', t)).toBe('Change event');
		expect(kindLabel('event_delete', t)).toBe('Delete event');
	});
});

describe('repeatPiece', () => {
	it('words the rule, falls back to the raw rule, and names no repeat', () => {
		expect(repeatPiece('FREQ=DAILY', t, 'en-US')).toEqual({ text: 'Every day' });
		expect(repeatPiece('FREQ=MONTHLY;BYDAY=1MO', t, 'en-US')).toEqual({
			text: 'FREQ=MONTHLY;BYDAY=1MO',
			raw: true
		});
		expect(repeatPiece(null, t, 'en-US')).toEqual({ text: 'Does not repeat' });
	});
});

describe('buildDetails', () => {
	const labels = (lines: { label: string }[]) => lines.map((line) => line.label);

	it('lists a task with its due date and notes', () => {
		const lines = buildDetails(
			{
				kind: 'task',
				show: { title: 'Send report', notes: 'Use the new template', due: '2026-12-14 23:59' }
			},
			t,
			'en-US'
		);
		expect(labels(lines)).toEqual(['Due', 'Notes']);
		expect(lines[0].value.text).not.toMatch(/:/);
	});

	it('shows a new repeating event with its next dates and reminder', () => {
		const lines = buildDetails(
			{
				kind: 'event_create',
				show: {
					title: 'Standup',
					start: '2026-12-14 10:00',
					end: '2026-12-14 10:30',
					repeat: 'FREQ=WEEKLY;BYDAY=MO',
					next: ['2026-12-14 10:00', '2026-12-21 10:00', '2026-12-28 10:00'],
					reminder_minutes: 10,
					location: 'Room 2'
				}
			},
			t,
			'en-US'
		);
		expect(labels(lines)).toEqual(['When', 'Repeat', 'Next', 'Where', 'Reminder']);
		expect(lines[1].value.text).toBe('Every week, Monday');
	});

	it('leaves out what a one-off event does not have', () => {
		const lines = buildDetails(
			{
				kind: 'event_create',
				show: { title: 'Dentist', start: '2026-12-14 10:00', repeat: null, reminder_minutes: null }
			},
			t,
			'en-US'
		);
		expect(labels(lines)).toEqual(['When']);
	});

	it('shows before and after for a change, and only what changed', () => {
		const lines = buildDetails(
			{
				kind: 'event_update',
				show: {
					title: 'Standup (new)',
					before: {
						title: 'Standup',
						start: '2026-12-14 10:00',
						end: '2026-12-14 10:30',
						repeat: null
					},
					start: '2026-12-14 11:00',
					end: '2026-12-14 11:30',
					repeat: 'FREQ=DAILY',
					next: ['2026-12-14 11:00', '2026-12-15 11:00'],
					reminder_minutes: null
				}
			},
			t,
			'en-US'
		);
		expect(labels(lines)).toEqual(['Title', 'When', 'Repeat', 'Next']);
		expect(lines[0].before?.text).toBe('Standup');
		expect(lines[1].before?.text).toMatch(/10:00/);
		expect(lines[1].value.text).toMatch(/11:00/);
		expect(lines[2].before?.text).toBe('Does not repeat');
		expect(lines[2].value.text).toBe('Every day');
	});

	it('keeps an unchanged time without a before value', () => {
		const lines = buildDetails(
			{
				kind: 'event_update',
				show: {
					title: 'Standup',
					before: { title: 'Standup', start: '2026-12-14 10:00', end: null, repeat: null },
					start: '2026-12-14 10:00',
					end: null,
					repeat: null,
					next: null,
					reminder_minutes: 30
				}
			},
			t,
			'en-US'
		);
		expect(labels(lines)).toEqual(['When', 'Reminder']);
		expect(lines[0].before).toBeUndefined();
	});

	it('shows what a deletion removes', () => {
		const lines = buildDetails(
			{
				kind: 'event_delete',
				show: {
					title: 'Old meeting',
					before: {
						title: 'Old meeting',
						start: '2026-12-14 10:00',
						end: null,
						repeat: 'FREQ=DAILY'
					}
				}
			},
			t,
			'fa-IR'
		);
		expect(labels(lines)).toEqual(['When', 'Repeat']);
		expect(lines[0].value.alt).toBeTruthy();
	});
});

describe('integration actions', () => {
	const t = (key: string) => key;
	it('names the kind and shows the workflow and the exact call', () => {
		expect(kindLabel('integration_call', t)).toBe('Integration action');
		const lines = buildDetails(
			{
				kind: 'integration_call',
				show: { title: 'Send message', workflow: 'Daily report', details: '{"chat": "me", "text": "hi"}' }
			},
			t,
			'en-US'
		);
		expect(lines.map((line) => line.label)).toEqual(['Workflow', 'Sends']);
		expect(lines[1].value.raw).toBe(true);
	});
});

describe('channel deletion', () => {
	const t = (key: string) => key;
	it('names the kind and lists the ongoing work that moves to the main conversation', () => {
		expect(kindLabel('channel_delete', t)).toBe('Delete channel');
		const lines = buildDetails(
			{ kind: 'channel_delete', show: { title: 'Fitness', workflows: ['Workout plan'] } },
			t,
			'en-US'
		);
		expect(lines.map((line) => line.label)).toEqual(['Moves to the main conversation']);
		expect(lines[0].value.text).toBe('Workout plan');
		expect(buildDetails({ kind: 'channel_delete', show: { title: 'Fitness' } }, t, 'en-US')).toEqual([]);
	});
});
