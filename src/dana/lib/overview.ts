// Pure helpers for the Overview page: the greeting and the three lists it shows (what is
// coming up, what is being worked on, what finished). Real data only; nothing is padded.
import type { AgentWorkflow, DanaProposal, DanaTask } from '$dana/lib/apis/dana';

type Translate = (key: string, options?: Record<string, unknown>) => string;

/** "moe" → "Moe". Only a lowercase Latin first letter changes; Persian and other scripts are left alone. */
export const capitalizeLatin = (word: string): string => {
	const first = Array.from(word)[0] ?? '';
	if (!first || !/^\p{Script=Latin}$/u.test(first) || first === first.toUpperCase()) return word;
	return first.toUpperCase() + word.slice(first.length);
};

/** A greeting for the hour of the day; with the person's first name when known. */
export const greeting = (hour: number, name: string | null | undefined, t: Translate): string => {
	const who = capitalizeLatin((name ?? '').trim().split(/\s+/)[0] ?? '');
	if (hour >= 5 && hour < 12)
		return who ? t('Good morning, {{name}}', { name: who }) : t('Good morning');
	if (hour >= 12 && hour < 18)
		return who ? t('Good afternoon, {{name}}', { name: who }) : t('Good afternoon');
	return who ? t('Good evening, {{name}}', { name: who }) : t('Good evening');
};

export type UpcomingItem =
	| { kind: 'workflow'; id: string; title: string; at: Date; href: string; channel: string | null }
	| { kind: 'task'; id: string; title: string; at: Date; href: string; overdue: boolean };

const secondsToDate = (seconds: number) => new Date(seconds * 1000);
const nsToDate = (ns: number) => new Date(Math.floor(ns / 1e6));

/**
 * What is scheduled next: active workflows by their next run, and open tasks that have a due date,
 * soonest first. Overdue tasks lead (they are the most pressing). Paused and ended work is left out.
 */
export const upcomingItems = (
	workflows: AgentWorkflow[],
	tasks: DanaTask[],
	now: Date,
	limit = 5
): UpcomingItem[] => {
	const items: UpcomingItem[] = [];
	for (const workflow of workflows)
		if (workflow.status === 'active' && workflow.next_run_at)
			items.push({
				kind: 'workflow',
				id: workflow.id,
				title: workflow.name,
				at: secondsToDate(workflow.next_run_at),
				href: '/agent/work',
				channel: workflow.channel?.name ?? null
			});
	for (const task of tasks)
		if (task.status === 'open' && task.due_at) {
			const at = nsToDate(task.due_at);
			items.push({ kind: 'task', id: task.id, title: task.title, at, href: '/tasks', overdue: at < now });
		}
	return items.sort((a, b) => a.at.getTime() - b.at.getTime()).slice(0, limit);
};

/** Workflows being run right now. */
export const runningNow = (workflows: AgentWorkflow[]): AgentWorkflow[] =>
	workflows.filter((workflow) => workflow.running);

/** How a finished item ended. A green check is for `completed` and `approved` only. */
export type RecentState = 'completed' | 'approved' | 'rejected' | 'expired' | 'failed';

export type RecentItem =
	| { kind: 'workflow'; id: string; title: string; summary: string; at: Date; href: string; state: RecentState }
	| { kind: 'task'; id: string; title: string; summary: ''; at: Date; href: string; state: RecentState }
	| { kind: 'proposal'; id: string; title: string; summary: ''; at: Date; href: string; state: RecentState };

const OUTCOME_STATE: Record<string, RecentState | null> = {
	approved: 'approved',
	rejected: 'rejected',
	expired: 'expired',
	failed: 'failed',
	awaiting_approval: null
};

/**
 * What ended lately, newest first. The state of each item comes from the CURRENT state of what it asked
 * for (the server's `outcome` on the run, the proposal's status), never from the summary text written
 * when the run finished: a run whose approval is still waiting is not listed (it is in Needs attention),
 * and one whose approval was rejected or expired says so instead of showing a green check.
 * Plain failed runs are in Needs attention, not here.
 */
export const recentItems = (
	workflows: AgentWorkflow[],
	tasks: DanaTask[],
	applied: DanaProposal[],
	limit = 6
): RecentItem[] => {
	const items: RecentItem[] = [];
	const covered = new Set<string>();
	for (const workflow of workflows) {
		const run = workflow.last_run;
		if (!run || run.status !== 'success' || (workflow.approvals_waiting ?? 0) > 0) continue;
		let state: RecentState | null = 'completed';
		if (run.outcome) state = OUTCOME_STATE[run.outcome] ?? null;
		if (!state) continue;
		if (run.chat_id) covered.add(run.chat_id);
		items.push({
			kind: 'workflow',
			id: `${workflow.id}:${run.id}`,
			title: workflow.name,
			// Only a run that asked for nothing has a summary that is still true.
			summary: run.outcome ? '' : (run.summary ?? ''),
			at: secondsToDate(run.created_at),
			href: run.chat_id ? `/c/${run.chat_id}` : '/agent/work',
			state
		});
	}
	for (const task of tasks)
		if (task.status === 'done')
			items.push({
				kind: 'task',
				id: task.id,
				title: task.title,
				summary: '',
				at: nsToDate(task.completed_at ?? task.updated_at),
				href: '/tasks',
				state: 'completed'
			});
	for (const proposal of applied)
		if (proposal.status === 'applied' && !(proposal.chat_id && covered.has(proposal.chat_id)))
			items.push({
				kind: 'proposal',
				id: proposal.id,
				title: proposal.title,
				summary: '',
				at: nsToDate(proposal.updated_at ?? proposal.created_at ?? 0),
				href: proposal.chat_id ? `/c/${proposal.chat_id}` : '/agent',
				state: 'approved'
			});
	return items.sort((a, b) => b.at.getTime() - a.at.getTime()).slice(0, limit);
};

export type QuickAction = {
	id: 'plan_day' | 'review_inbox' | 'create_reminder';
	/** English source text (translated where shown). */
	label: string;
	/** What goes to the assistant. */
	text: string;
	/** Send it now, or leave it in the composer for the person to finish. */
	send: boolean;
};

type AppLike = { id?: string; name?: string; connected?: boolean; read?: string };

const usable = (app: AppLike, pattern: RegExp) =>
	Boolean(app.connected) && app.read !== 'never' && pattern.test(`${app.id ?? ''} ${app.name ?? ''}`);

/**
 * The first things to offer when nothing is going on. Only what can actually work: reminders are
 * built in; the day plan needs a connected calendar; the inbox review needs a connected mailbox.
 * `apps` is null when connections could not be read (then only the built-in one is offered).
 */
export const quickActions = (apps: AppLike[] | null | undefined): QuickAction[] => {
	const list = apps ?? [];
	const actions: QuickAction[] = [];
	if (list.some((app) => usable(app, /calendar/i)))
		actions.push({
			id: 'plan_day',
			label: 'Plan my day',
			text: 'Plan my day: look at my calendar and tasks and suggest an order for today.',
			send: true
		});
	if (list.some((app) => usable(app, /mail|gmail|outlook|inbox/i)))
		actions.push({
			id: 'review_inbox',
			label: 'Review my inbox',
			text: 'Review my inbox and tell me what needs a reply.',
			send: true
		});
	actions.push({ id: 'create_reminder', label: 'Create a reminder', text: 'Remind me to', send: false });
	return actions;
};
