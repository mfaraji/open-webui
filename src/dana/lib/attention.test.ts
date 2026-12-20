import { describe, expect, it } from 'vitest';

import type { AgentWorkflow, DanaProposal } from '$dana/lib/apis/dana';
import {
	approvalCategory,
	attentionCounts,
	attentionOrigin,
	badgeText,
	buildAttention,
	isImportantNotice,
	needsDecision,
	needsIntervention
} from '$dana/lib/attention';

const item = (kind: string, status = 'proposed') => ({ id: kind + status, kind, status, show: {} }) as never;
const proposal = (patch: Partial<DanaProposal>): DanaProposal => ({
	id: 'p1',
	title: 'T',
	time_zone: null,
	status: 'pending',
	chat_id: 'c1',
	items: [item('task')],
	created_at: 2e9,
	...patch
});
const workflow = (patch: Partial<AgentWorkflow>): AgentWorkflow => ({
	id: 'w1',
	name: 'Digest',
	objective: '',
	status: 'active',
	failing: true,
	schedule: null,
	rrule: '',
	next_run_at: null,
	last_run: { id: 'r', status: 'error', error: 'x', chat_id: 'rc', created_at: 50, summary: '', delivery: null },
	created_at: 0,
	updated_at: 10,
	...patch
});

describe('needsDecision', () => {
	it('is true for pending and for partial ones with failed or unconfirmed items', () => {
		expect(needsDecision(proposal({}))).toBe(true);
		expect(needsDecision(proposal({ status: 'partial', items: [item('task', 'failed')] }))).toBe(true);
		expect(needsDecision(proposal({ status: 'partial', items: [item('task', 'unverified')] }))).toBe(true);
	});
	it('is false for finished, rejected, applying or fully handled ones', () => {
		for (const status of ['applied', 'rejected', 'applying'] as const)
			expect(needsDecision(proposal({ status }))).toBe(false);
		expect(needsDecision(proposal({ status: 'partial', items: [item('task', 'done')] }))).toBe(false);
	});
});

describe('approvalCategory', () => {
	it('names what the change touches', () => {
		expect(approvalCategory(proposal({}))).toBe('tasks');
		expect(approvalCategory(proposal({ items: [item('event_create'), item('event_delete')] }))).toBe('calendar');
		expect(approvalCategory(proposal({ items: [item('integration_call')] }))).toBe('external');
		expect(approvalCategory(proposal({ items: [item('channel_delete')] }))).toBe('channel');
		expect(approvalCategory(proposal({ items: [item('task'), item('event_create')] }))).toBe('mixed');
	});
});

describe('notices and workflows', () => {
	it('counts only unread notices that need a look; approval requests are the proposals', () => {
		expect(isImportantNotice({ id: 'n', event_type: 'dana.approval_needed' })).toBe(false);
		expect(isImportantNotice({ id: 'n', event_type: 'dana.actions_done', data: { failed: 0 } })).toBe(false);
		expect(isImportantNotice({ id: 'n', event_type: 'dana.actions_done', data: { failed: 1 } })).toBe(true);
		expect(isImportantNotice({ id: 'n', event_type: 'dana.actions_done', data: { unverified: 2 } })).toBe(true);
		expect(isImportantNotice({ id: 'n', event_type: 'system.announcement' })).toBe(true);
		expect(
			isImportantNotice({ id: 'n', event_type: 'system.announcement', read_at: '1' })
		).toBe(false);
	});
	it('needs intervention when failing, not ended, not running', () => {
		expect(needsIntervention(workflow({}))).toBe(true);
		expect(needsIntervention(workflow({ status: 'paused' }))).toBe(true);
		expect(needsIntervention(workflow({ status: 'ended' }))).toBe(false);
		expect(needsIntervention(workflow({ running: true }))).toBe(false);
		expect(needsIntervention(workflow({ failing: false }))).toBe(false);
	});
});

describe('buildAttention', () => {
	it('orders decisions, then failures, then notices, and counts them', () => {
		const items = buildAttention({
			proposals: [proposal({ id: 'a', created_at: 1e9 }), proposal({ id: 'b', created_at: 3e9 }), proposal({ id: 'c', status: 'applied' })],
			workflows: [workflow({}), workflow({ id: 'w2', failing: false })],
			notices: [{ id: 'n1', event_type: 'system.announcement', created_at: '5000000000' }]
		});
		expect(items.map((entry) => entry.id)).toEqual([
			'approval:b',
			'approval:a',
			'workflow:w1',
			'notice:n1'
		]);
		expect(attentionCounts(items)).toEqual({ total: 4, approvals: 2, failed: 1, notices: 1 });
	});
	it('is empty when nothing waits', () => {
		expect(buildAttention({ proposals: [], workflows: [], notices: [] })).toEqual([]);
	});
});

describe('attentionOrigin', () => {
	it('links back to the conversation or workflow', () => {
		const [approval, failed] = buildAttention({ proposals: [proposal({})], workflows: [workflow({})], notices: [] });
		expect(attentionOrigin(approval)).toEqual({ href: '/c/c1', kind: 'conversation' });
		expect(attentionOrigin(failed)).toEqual({ href: '/c/rc', kind: 'conversation' });
		const [bare] = buildAttention({
			proposals: [],
			workflows: [workflow({ last_run: null })],
			notices: []
		});
		expect(attentionOrigin(bare)).toEqual({ href: '/agent/work', kind: 'workflow' });
		const [noChat] = buildAttention({ proposals: [proposal({ chat_id: null })], workflows: [], notices: [] });
		expect(attentionOrigin(noChat)).toBeNull();
	});
});

describe('badgeText', () => {
	it('hides zero and caps large counts', () => {
		expect(badgeText(0)).toBe('');
		expect(badgeText(3)).toBe('3');
		expect(badgeText(120)).toBe('99+');
	});
});
