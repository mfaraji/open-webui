// Pure helpers for the Overview page: the greeting and the three lists it shows (what is
// coming up, what is being worked on, what finished). Real data only; nothing is padded.
import type { AgentWorkflow, DanaProposal, DanaTask } from '$dana/lib/apis/dana';

type Translate = (key: string, options?: Record<string, unknown>) => string;

/** A greeting for the hour of the day; with the person's first name when known. */
export const greeting = (hour: number, name: string | null | undefined, t: Translate): string => {
	const who = (name ?? '').trim().split(/\s+/)[0] ?? '';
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

export type RecentItem =
	| { kind: 'workflow'; id: string; title: string; summary: string; at: Date; href: string }
	| { kind: 'task'; id: string; title: string; summary: ''; at: Date; href: string }
	| { kind: 'proposal'; id: string; title: string; summary: ''; at: Date; href: string };

/**
 * What finished lately, newest first: workflow runs that succeeded (with the result's summary),
 * tasks that were done, and proposals that were applied. Failures are in Needs attention, not here.
 */
export const recentItems = (
	workflows: AgentWorkflow[],
	tasks: DanaTask[],
	applied: DanaProposal[],
	limit = 6
): RecentItem[] => {
	const items: RecentItem[] = [];
	for (const workflow of workflows) {
		const run = workflow.last_run;
		if (run && run.status === 'success')
			items.push({
				kind: 'workflow',
				id: `${workflow.id}:${run.id}`,
				title: workflow.name,
				summary: run.summary ?? '',
				at: secondsToDate(run.created_at),
				href: run.chat_id ? `/c/${run.chat_id}` : '/agent/work'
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
				href: '/tasks'
			});
	for (const proposal of applied)
		if (proposal.status === 'applied')
			items.push({
				kind: 'proposal',
				id: proposal.id,
				title: proposal.title,
				summary: '',
				at: nsToDate(proposal.updated_at ?? proposal.created_at ?? 0),
				href: proposal.chat_id ? `/c/${proposal.chat_id}` : '/agent'
			});
	return items.sort((a, b) => b.at.getTime() - a.at.getTime()).slice(0, limit);
};
