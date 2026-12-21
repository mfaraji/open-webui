import { describe, expect, it } from 'vitest';

import type { AgentWorkflow, DanaProposal, DanaTask } from '$dana/lib/apis/dana';
import { capitalizeLatin, greeting, quickActions, recentItems, runningNow, upcomingItems } from '$dana/lib/overview';

const t = (key: string, options: Record<string, unknown> = {}) =>
	key.replace(/\{\{(\w+)\}\}/g, (_, name) => String(options[name]));

const wf = (patch: Partial<AgentWorkflow>): AgentWorkflow => ({
	id: 'w',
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
const task = (patch: Partial<DanaTask>): DanaTask => ({
	id: 't',
	title: 'Call Sara',
	notes: null,
	status: 'open',
	due_at: null,
	source_chat_id: null,
	proposal_id: null,
	completed_at: null,
	created_at: 1,
	updated_at: 1,
	...patch
});
const ok = (id: string, at: number, chat: string | null = 'rc') => ({
	id,
	status: 'success' as const,
	error: null,
	chat_id: chat,
	created_at: at,
	summary: 'Rain in Tehran',
	delivery: null
});

describe('greeting', () => {
	it('follows the hour and uses the first name', () => {
		expect(greeting(8, 'Moe Faraji', t)).toBe('Good morning, Moe');
		expect(greeting(13, 'Moe', t)).toBe('Good afternoon, Moe');
		expect(greeting(21, ' Moe ', t)).toBe('Good evening, Moe');
		expect(greeting(2, 'Moe', t)).toBe('Good evening, Moe');
	});
	it('capitalises Latin names and leaves other scripts alone', () => {
		expect(greeting(21, 'moe', t)).toBe('Good evening, Moe');
		expect(capitalizeLatin('élodie')).toBe('Élodie');
		expect(capitalizeLatin('موسی')).toBe('موسی');
		expect(capitalizeLatin('123')).toBe('123');
		expect(capitalizeLatin('')).toBe('');
	});
	it('works without a name', () => {
		expect(greeting(9, '', t)).toBe('Good morning');
		expect(greeting(9, null, t)).toBe('Good morning');
	});
});

describe('upcomingItems', () => {
	const now = new Date(2026, 11, 20, 12);
	it('mixes active workflows and dated open tasks, soonest first', () => {
		const soon = Math.floor(new Date(2026, 11, 21, 8).getTime() / 1000);
		const later = Math.floor(new Date(2026, 11, 25, 8).getTime() / 1000);
		const dueNs = new Date(2026, 11, 22, 9).getTime() * 1e6;
		const items = upcomingItems(
			[wf({ id: 'a', next_run_at: later }), wf({ id: 'b', next_run_at: soon }), wf({ id: 'p', status: 'paused', next_run_at: soon }), wf({ id: 'n' })],
			[task({ id: 'x', due_at: dueNs }), task({ id: 'y' }), task({ id: 'z', status: 'done', due_at: dueNs })],
			now
		);
		expect(items.map((item) => `${item.kind}:${item.id}`)).toEqual(['workflow:b', 'task:x', 'workflow:a']);
	});
	it('puts overdue tasks first and says so', () => {
		const items = upcomingItems([], [task({ id: 'late', due_at: new Date(2026, 11, 1).getTime() * 1e6 })], now);
		expect(items[0]).toMatchObject({ id: 'late', overdue: true });
	});
	it('respects the limit', () => {
		const flows = Array.from({ length: 9 }, (_, index) => wf({ id: `w${index}`, next_run_at: 1000 + index }));
		expect(upcomingItems(flows, [], now, 3)).toHaveLength(3);
	});
});

describe('recentItems', () => {
	it('lists successful runs, done tasks and applied proposals, newest first, without failures', () => {
		const proposal = { id: 'p', title: 'Add event', status: 'applied', chat_id: 'pc', updated_at: 3e9, items: [] } as unknown as DanaProposal;
		const items = recentItems(
			[
				wf({ id: 'a', last_run: ok('r1', 5) }),
				wf({ id: 'b', last_run: { ...ok('r2', 9), status: 'error' as const } }),
				wf({ id: 'c', last_run: ok('r3', 1, null) })
			],
			[task({ id: 't1', status: 'done', completed_at: 2e9 }), task({ id: 't2', status: 'cancelled' })],
			[proposal, { ...proposal, id: 'q', status: 'rejected' }]
		);
		expect(items.map((item) => item.id)).toEqual(['a:r1', 'p', 't1', 'c:r3']);
		expect(items.find((item) => item.id === 'a:r1')).toMatchObject({ summary: 'Rain in Tehran', href: '/c/rc' });
		expect(items.find((item) => item.id === 'c:r3')?.href).toBe('/agent/work');
	});
});

describe('recentItems status accuracy', () => {
	const waitingRun = { ...ok('r', 5), summary: 'Telegram message is waiting for approval' };
	it('never lists a run whose approval is still waiting, whatever its stored summary says', () => {
		const stale = wf({ id: 'a', approvals_waiting: 1, last_run: waitingRun });
		const byOutcome = wf({ id: 'b', last_run: { ...waitingRun, outcome: 'awaiting_approval' } });
		expect(recentItems([stale, byOutcome], [], [])).toEqual([]);
	});
	it('labels resolved approvals by their current state and drops the stale summary', () => {
		const items = recentItems(
			(['rejected', 'expired', 'failed', 'approved'] as const).map((outcome, index) =>
				wf({ id: outcome, last_run: { ...waitingRun, id: outcome, created_at: 10 + index, outcome } })
			),
			[],
			[]
		);
		expect(items.map((item) => [item.id.split(':')[0], item.state, item.summary])).toEqual([
			['approved', 'approved', ''],
			['failed', 'failed', ''],
			['expired', 'expired', ''],
			['rejected', 'rejected', '']
		]);
	});
	it('marks plain successes as completed and does not list an approved run twice', () => {
		const proposal = { id: 'p', title: 'Send', status: 'applied', chat_id: 'rc', updated_at: 3e9, items: [] } as unknown as DanaProposal;
		const items = recentItems([wf({ id: 'a', last_run: { ...ok('r1', 5), outcome: 'approved' } }), wf({ id: 'c', last_run: ok('r3', 1, 'other') })], [], [proposal]);
		expect(items.map((item) => [item.id, item.state])).toEqual([['a:r1', 'approved'], ['c:r3', 'completed']]);
	});
});

describe('runningNow', () => {
	it('keeps the workflows that are running', () => {
		expect(runningNow([wf({ id: 'a', running: true }), wf({ id: 'b' })]).map((w) => w.id)).toEqual(['a']);
	});
});

describe('quickActions', () => {
	const app = (id: string, over = {}) => ({ id, name: id, connected: true, read: 'allow', ...over });
	it('offers only the reminder when nothing is connected or connections are unknown', () => {
		expect(quickActions(null).map((a) => a.id)).toEqual(['create_reminder']);
		expect(quickActions([app('google_calendar', { connected: false })]).map((a) => a.id)).toEqual(['create_reminder']);
	});
	it('adds the plan and the inbox review for a connected calendar and mailbox', () => {
		expect(quickActions([app('google_calendar'), app('gmail')]).map((a) => a.id)).toEqual(['plan_day', 'review_inbox', 'create_reminder']);
	});
	it('skips an app whose reading is turned off, and the reminder is left to finish', () => {
		const actions = quickActions([app('gmail', { read: 'never' })]);
		expect(actions.map((a) => a.id)).toEqual(['create_reminder']);
		expect(actions[0].send).toBe(false);
	});
});
