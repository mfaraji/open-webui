import { describe, expect, it } from 'vitest';

import type { AgentWorkflow } from '$dana/lib/apis/dana';
import {
	countByStatus,
	deliveryState,
	executionStatus,
	filterWorkflows,
	formatClock,
	formatDay,
	formatWhen,
	replaceWorkflow,
	resultPreview,
	scheduleText,
	secondsToDate,
	workflowResultOf,
	workflowState
} from '$dana/lib/agentWork';

const wf = (patch: Partial<AgentWorkflow>): AgentWorkflow => ({
	id: 'w1',
	name: 'Digest',
	objective: '',
	status: 'active',
	failing: false,
	schedule: null,
	rrule: '',
	next_run_at: null,
	last_run: null,
	created_at: 0,
	updated_at: 0,
	...patch
});

// Messages come back as "key {opt=value}" so the structure of each phrase can be checked.
const t = (key: string, options: Record<string, unknown> = {}) =>
	key.replace(/\{\{(\w+)\}\}/g, (_, name) => String(options[name]));

describe('workflowState', () => {
	it('puts ended and paused first, then failing, else active', () => {
		expect(workflowState(wf({ status: 'ended', failing: true }))).toBe('ended');
		expect(workflowState(wf({ status: 'paused', failing: true }))).toBe('paused');
		expect(workflowState(wf({ failing: true }))).toBe('failing');
		expect(workflowState(wf({}))).toBe('active');
	});
});

describe('filtering', () => {
	const items = [
		wf({ id: 'a' }),
		wf({ id: 'b', status: 'paused' }),
		wf({ id: 'c', status: 'ended' }),
		wf({ id: 'd', failing: true })
	];

	it('filters by status; Active keeps the failing ones', () => {
		expect(filterWorkflows(items, 'active').map((i) => i.id)).toEqual(['a', 'd']);
		expect(filterWorkflows(items, 'paused').map((i) => i.id)).toEqual(['b']);
		expect(filterWorkflows(items, 'ended').map((i) => i.id)).toEqual(['c']);
		expect(filterWorkflows(items, 'all')).toHaveLength(4);
	});

	it('counts each status', () => {
		expect(countByStatus(items)).toEqual({ active: 2, paused: 1, ended: 1 });
	});

	it('replaces one workflow by id and keeps the rest', () => {
		const next = replaceWorkflow(items, wf({ id: 'b', status: 'active' }));
		expect(next.map((i) => i.status)).toEqual(['active', 'active', 'ended', 'active']);
		expect(next).toHaveLength(4);
	});
});

describe('times', () => {
	it('reads seconds, not nanoseconds', () => {
		expect(secondsToDate(1_700_000_000)?.toISOString()).toBe('2023-11-14T22:13:20.000Z');
		expect(secondsToDate(null)).toBeNull();
		expect(secondsToDate(0)).toBeNull();
	});

	it('formats a clock time as written, without moving it to another timezone', () => {
		expect(formatClock('08:00', 'en-US')).toBe('8:00 AM');
		expect(formatClock('21:30', 'en-US')).toBe('9:30 PM');
		expect(formatClock('08:00', 'fa-IR')).toContain('۸');
		expect(formatClock('nope', 'en-US')).toBeNull();
		expect(formatClock(undefined, 'en-US')).toBeNull();
	});

	it('formats a day in the reader’s calendar', () => {
		expect(formatDay('2026-03-21', 'en-US')).toBe('Mar 21, 2026');
		expect(formatDay('2026-03-21', 'fa-IR')).toContain('۱۴۰۵');
		expect(formatDay('', 'en-US')).toBeNull();
	});

	it('formats a date and time: Gregorian by default (Persian digits in fa-IR), Solar Hijri when chosen', () => {
		const date = new Date(Date.UTC(2026, 2, 21, 12, 0));
		expect(formatWhen(date, 'fa-IR')).toContain('۲۰۲۶');
		expect(formatWhen(date, 'fa-IR', 'persian')).toContain('۱۴۰۵');
		expect(formatWhen(null, 'en-US')).toBe('');
	});
});

describe('scheduleText', () => {
	it('says a rule without a structured form is custom', () => {
		expect(scheduleText(null, 'en-US', t)).toBe('Custom schedule');
	});

	it('writes daily, hourly and monthly schedules', () => {
		expect(scheduleText({ type: 'daily', at: '08:00' }, 'en-US', t)).toBe('Every day at 8:00 AM');
		expect(scheduleText({ type: 'daily', interval: 2, at: '09:00' }, 'en-US', t)).toBe(
			'Every 2 days at 9:00 AM'
		);
		expect(scheduleText({ type: 'hourly' }, 'en-US', t)).toBe('Every hour');
		expect(scheduleText({ type: 'hourly', interval: 3 }, 'en-US', t)).toBe('Every 3 hours');
		expect(scheduleText({ type: 'monthly', day_of_month: 5, at: '10:00' }, 'en-US', t)).toBe(
			'Every month on day 5 at 10:00 AM'
		);
	});

	it('names the weekdays in the reader’s language', () => {
		expect(scheduleText({ type: 'weekly', days: ['sa', 'mo'], at: '09:00' }, 'en-US', t)).toBe(
			'Every Saturday and Monday at 9:00 AM'
		);
		expect(scheduleText({ type: 'weekly', days: ['sa'], at: '09:00' }, 'fa-IR', t)).toContain(
			'شنبه'
		);
		expect(scheduleText({ type: 'weekly', at: '09:00' }, 'en-US', t)).toBe('Every week at 9:00 AM');
	});

	it('writes a one-off with its date', () => {
		expect(scheduleText({ type: 'once', start_date: '2026-03-21', at: '18:00' }, 'en-US', t)).toBe(
			'Once on Mar 21, 2026 at 6:00 PM'
		);
		expect(scheduleText({ type: 'once' }, 'en-US', t)).toBe('Once');
	});

	it('appends the end date or the number of runs', () => {
		expect(scheduleText({ type: 'daily', at: '08:00', end_date: '2026-04-01' }, 'en-US', t)).toBe(
			'Every day at 8:00 AM · until Apr 1, 2026'
		);
		expect(scheduleText({ type: 'daily', at: '08:00', count: 5 }, 'en-US', t)).toBe(
			'Every day at 8:00 AM · 5 times'
		);
	});

	it('uses Persian digits in Persian', () => {
		expect(scheduleText({ type: 'daily', interval: 2, at: '09:00' }, 'fa-IR', t)).toContain('۲');
	});
});

describe('deliveryState', () => {
	it('says nothing without a delivery row', () => {
		expect(deliveryState(null)).toBeNull();
		expect(deliveryState({ card_status: null, push_status: null })).toBeNull();
	});

	it('is delivered when the card was posted and nothing failed', () => {
		expect(deliveryState({ card_status: 'posted', push_status: 'sent' })).toBe('delivered');
		expect(deliveryState({ card_status: 'posted', push_status: 'no_device' })).toBe('delivered');
		expect(deliveryState({ card_status: 'posted', push_status: 'skipped' })).toBe('delivered');
		expect(deliveryState({ card_status: 'skipped', push_status: 'sent' })).toBe('delivered');
		expect(deliveryState({ card_status: 'pending', push_status: 'pending' })).toBe('pending');
		expect(deliveryState({ card_status: 'posted', push_status: 'pending' })).toBe('pending');
	});

	it('is failed when the card or the notification failed', () => {
		expect(deliveryState({ card_status: 'posted', push_status: 'failed' })).toBe('failed');
		expect(deliveryState({ card_status: 'failed', push_status: 'sent' })).toBe('failed');
	});
});

describe('workflowResultOf', () => {
	it('reads the result a message carries', () => {
		const result = workflowResultOf({
			meta: {
				dana: {
					workflow_result: {
						automation_id: 'a1',
						name: 'Digest',
						run_id: 'r1',
						run_chat_id: 'c1',
						status: 'error',
						error: 'boom'
					}
				}
			}
		});
		expect(result).toEqual({
			automation_id: 'a1',
			name: 'Digest',
			run_id: 'r1',
			run_chat_id: 'c1',
			status: 'error',
			error: 'boom'
		});
	});

	it('is null for other messages and fills gaps safely', () => {
		expect(workflowResultOf({ meta: { dana: {} } })).toBeNull();
		expect(workflowResultOf({})).toBeNull();
		expect(workflowResultOf(null)).toBeNull();
		expect(workflowResultOf({ meta: { dana: { workflow_result: { name: 'X' } } } })).toMatchObject({
			name: 'X',
			run_chat_id: null,
			status: 'success',
			error: null
		});
	});
});

describe('executionStatus', () => {
	const ok = {
		id: 'r',
		status: 'success' as const,
		error: null,
		chat_id: null,
		created_at: 1,
		summary: '',
		delivery: null
	};
	it('is scheduled for an active workflow with a next run', () => {
		expect(executionStatus(wf({ next_run_at: 100 }))).toBe('scheduled');
		expect(executionStatus(wf({ next_run_at: 100, last_run: ok }))).toBe('scheduled');
	});
	it('is running while a run is going', () => {
		expect(executionStatus(wf({ running: true, next_run_at: 100 }))).toBe('running');
	});
	it('is completed when the last run succeeded and nothing is scheduled', () => {
		expect(executionStatus(wf({ status: 'ended', last_run: ok }))).toBe('completed');
		expect(executionStatus(wf({ status: 'paused', next_run_at: null, last_run: ok }))).toBe(
			'completed'
		);
	});
	it('is failed after a failed run', () => {
		expect(executionStatus(wf({ failing: true, next_run_at: 100 }))).toBe('failed');
	});
	it('never looks completed or scheduled while an approval waits', () => {
		expect(executionStatus(wf({ status: 'ended', last_run: ok, approvals_waiting: 1 }))).toBe(
			'awaiting_approval'
		);
		expect(
			executionStatus(wf({ next_run_at: 100, last_run: ok, approvals_waiting: 2, running: true }))
		).toBe('awaiting_approval');
	});
	it('says nothing for a workflow that never ran and is not scheduled', () => {
		expect(executionStatus(wf({}))).toBeNull();
		expect(executionStatus(wf({ status: 'paused' }))).toBeNull();
	});
});

describe('resultPreview', () => {
	it('takes the first line with words and drops markdown marks', () => {
		expect(resultPreview('\n## **Morning** digest\n\nRain in Tehran')).toBe('Morning digest');
		expect(resultPreview('- [Read more](https://x.test) today')).toBe('Read more today');
		expect(resultPreview('---\n\nباران در تهران')).toBe('باران در تهران');
	});
	it('cuts long lines and handles nothing', () => {
		expect(resultPreview('a'.repeat(300), 20)).toBe(`${'a'.repeat(19)}…`);
		expect(resultPreview('')).toBe('');
		expect(resultPreview(undefined)).toBe('');
		expect(resultPreview('***\n---')).toBe('');
	});
});
