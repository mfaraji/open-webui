// Pure helpers for "Needs attention": what in the assistant's world waits for the person, built
// only from real server data (proposals, workflows, inbox items). Nothing here is invented.
import type { AgentWorkflow, AttentionStateEntry, DanaProposal } from '$dana/lib/apis/dana';

/** The few inbox fields this uses (the app's InboxItem satisfies it). */
export type NoticeLike = {
	id: string;
	event_type: string;
	title?: string | null;
	preview?: string | null;
	resource_type?: string | null;
	resource_id?: string | null;
	object_id?: string | null;
	data?: { failed?: number; unverified?: number; title?: string; message?: string } | null;
	created_at?: string | null;
	read_at?: string | null;
};

type Translate = (key: string, options?: Record<string, unknown>) => string;

/**
 * A proposal that still needs the person: waiting for approval, or partly applied with changes that
 * failed or whose outcome is unconfirmed (the card lets them retry or settle those).
 */
export const needsDecision = (proposal: Pick<DanaProposal, 'status' | 'items'>): boolean => {
	if (proposal.status === 'pending') return true;
	if (proposal.status === 'partial')
		return proposal.items.some((item) => item.status === 'failed' || item.status === 'unverified');
	return false;
};

export type ApprovalCategory = 'tasks' | 'calendar' | 'external' | 'channel' | 'mixed';

/** What kind of change a proposal asks for, from its items. */
export const approvalCategory = (proposal: Pick<DanaProposal, 'items'>): ApprovalCategory => {
	const kinds = new Set<ApprovalCategory>();
	for (const item of proposal.items) {
		if (item.kind === 'task') kinds.add('tasks');
		else if (item.kind === 'integration_call') kinds.add('external');
		else if (item.kind === 'channel_delete') kinds.add('channel');
		else kinds.add('calendar');
	}
	return kinds.size === 1 ? [...kinds][0] : 'mixed';
};

export const approvalCategoryLabel = (category: ApprovalCategory, t: Translate): string => {
	switch (category) {
		case 'tasks':
			return t('Task changes');
		case 'calendar':
			return t('Calendar changes');
		case 'external':
			return t('Action in an external service');
		case 'channel':
			return t('Channel change');
		default:
			return t('Proposed changes');
	}
};

/** Inbox items worth interrupting for. Approval requests are not here: they are the proposals. */
export const isImportantNotice = (item: NoticeLike): boolean => {
	if (item.read_at) return false;
	if (item.event_type === 'system.announcement') return true;
	if (item.event_type === 'dana.actions_done')
		return Number(item.data?.failed) > 0 || Number(item.data?.unverified) > 0;
	return false;
};

/** A workflow that is not ended and whose latest run failed: it needs a look, a retry or a change. */
export const needsIntervention = (
	workflow: Pick<AgentWorkflow, 'status' | 'failing' | 'running'>
): boolean => workflow.status !== 'ended' && workflow.failing && !workflow.running;

export type AttentionItem =
	| { type: 'approval'; id: string; at: number; proposal: DanaProposal; category: ApprovalCategory }
	| { type: 'workflow_failed'; id: string; at: number; workflow: AgentWorkflow }
	| { type: 'notice'; id: string; at: number; notice: NoticeLike };

/**
 * The key the server remembers snoozes and dismissals under. A failed workflow is keyed by its latest
 * run, so dismissing one failure does not hide the next.
 */
export const itemKey = (item: AttentionItem): string => {
	if (item.type === 'approval') return `approval:${item.proposal.id}`;
	if (item.type === 'workflow_failed')
		return `workflow:${item.workflow.id}:${item.workflow.last_run?.id ?? ''}`;
	return `notice:${item.notice.id}`;
};

/** Failures and notices can be dismissed; something waiting for a decision cannot (it can be snoozed). */
export const canDismiss = (item: AttentionItem): boolean => item.type !== 'approval';

export type SplitItems = {
	visible: AttentionItem[];
	snoozed: { item: AttentionItem; until: number }[];
	dismissed: AttentionItem[];
};

/**
 * Sorts items by what the person did with them. A snooze that has ended no longer hides the item;
 * an approval is never hidden by a dismissal (the server refuses one, and an old row is ignored).
 */
export const splitByState = (
	items: AttentionItem[],
	states: AttentionStateEntry[],
	nowNs: number
): SplitItems => {
	const byKey = new Map(states.map((entry) => [entry.item_key, entry]));
	const result: SplitItems = { visible: [], snoozed: [], dismissed: [] };
	for (const item of items) {
		const entry = byKey.get(itemKey(item));
		if (entry?.state === 'snoozed' && (entry.until ?? 0) > nowNs)
			result.snoozed.push({ item, until: entry.until as number });
		else if (entry?.state === 'dismissed' && canDismiss(item)) result.dismissed.push(item);
		else result.visible.push(item);
	}
	result.snoozed.sort((a, b) => a.until - b.until);
	return result;
};

/** "Why am I seeing this": one plain sentence from what the item is, never from a model. */
export const whyText = (item: AttentionItem, t: Translate, name = ''): string => {
	if (item.type === 'approval') {
		const external =
			approvalCategory(item.proposal) === 'external' || approvalCategory(item.proposal) === 'mixed';
		return external
			? t(
					'This would change something outside Dana, so it waits for your approval before anything is done.'
				)
			: t('{{name}} proposed this change and will not make it until you approve it.', { name });
	}
	if (item.type === 'workflow_failed')
		return t(
			'The latest run of “{{name}}” did not finish, so it will not run as planned until you look at it.',
			{
				name: item.workflow.name
			}
		);
	return t('{{name}} left you a notification about something that went wrong or needs a look.', { name });
};

const nsToSeconds = (ns: number | undefined | null) => (ns ? Math.floor(ns / 1e9) : 0);

const noticeSeconds = (notice: NoticeLike) => {
	const value = Number(notice.created_at);
	// The inbox stamps nanoseconds as text.
	return Number.isFinite(value) && value > 0 ? nsToSeconds(value) : 0;
};

/** Everything that waits for the person, most urgent first: decisions, then failures, then notices; newest first within each. */
export const buildAttention = (input: {
	proposals: DanaProposal[];
	workflows: AgentWorkflow[];
	notices: NoticeLike[];
}): AttentionItem[] => {
	const approvals: AttentionItem[] = input.proposals.filter(needsDecision).map((proposal) => ({
		type: 'approval' as const,
		id: `approval:${proposal.id}`,
		at: nsToSeconds(proposal.updated_at ?? proposal.created_at),
		proposal,
		category: approvalCategory(proposal)
	}));
	const failed: AttentionItem[] = input.workflows.filter(needsIntervention).map((workflow) => ({
		type: 'workflow_failed' as const,
		id: `workflow:${workflow.id}`,
		at: workflow.last_run?.created_at ?? workflow.updated_at,
		workflow
	}));
	const notices: AttentionItem[] = input.notices.filter(isImportantNotice).map((notice) => ({
		type: 'notice' as const,
		id: `notice:${notice.id}`,
		at: noticeSeconds(notice),
		notice
	}));
	const newest = (a: AttentionItem, b: AttentionItem) => b.at - a.at;
	return [...approvals.sort(newest), ...failed.sort(newest), ...notices.sort(newest)];
};

export type AttentionCounts = { total: number; approvals: number; failed: number; notices: number };

export const attentionCounts = (items: AttentionItem[]): AttentionCounts => {
	const counts = { total: items.length, approvals: 0, failed: 0, notices: 0 };
	for (const item of items) {
		if (item.type === 'approval') counts.approvals += 1;
		else if (item.type === 'workflow_failed') counts.failed += 1;
		else counts.notices += 1;
	}
	return counts;
};

/** Where an item's origin is: the chat the proposal was made in, the workflow's run, the notice's chat. */
export const attentionOrigin = (
	item: AttentionItem
): { href: string; kind: 'conversation' | 'workflow' } | null => {
	if (item.type === 'approval')
		return item.proposal.chat_id
			? { href: `/c/${item.proposal.chat_id}`, kind: 'conversation' }
			: null;
	if (item.type === 'workflow_failed') {
		const chat = item.workflow.last_run?.chat_id;
		return chat
			? { href: `/c/${chat}`, kind: 'conversation' }
			: { href: '/agent/work', kind: 'workflow' };
	}
	const notice = item.notice;
	return notice.resource_type === 'chat' && notice.resource_id
		? { href: `/c/${notice.resource_id}`, kind: 'conversation' }
		: null;
};

/** The count shown beside "Needs attention": nothing when there is nothing, "99+" when large. */
export const badgeText = (count: number): string =>
	count <= 0 ? '' : count > 99 ? '99+' : String(count);
