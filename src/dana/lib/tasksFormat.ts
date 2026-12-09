// Pure helpers for the Tasks page: sections, order and title checks.
import type { DanaTask } from '$dana/lib/apis/dana';

export const TASK_TITLE_MAX = 300;

export type TaskSections = { open: DanaTask[]; closed: DanaTask[] };

// Soonest due first, tasks without a date last, then newest first.
const byDue = (a: DanaTask, b: DanaTask) => {
	if (a.due_at && b.due_at && a.due_at !== b.due_at) return a.due_at - b.due_at;
	if (!!a.due_at !== !!b.due_at) return a.due_at ? -1 : 1;
	return b.created_at - a.created_at;
};

// Most recently finished first.
const byFinished = (a: DanaTask, b: DanaTask) =>
	(b.completed_at ?? b.updated_at) - (a.completed_at ?? a.updated_at);

/** Open tasks, and finished ones (done or cancelled) for the "Done" section. */
export const splitTasks = (tasks: DanaTask[]): TaskSections => ({
	open: tasks.filter((task) => task.status === 'open').sort(byDue),
	closed: tasks.filter((task) => task.status !== 'open').sort(byFinished)
});

/** A title the server will take: trimmed, not empty, at most 300 characters; otherwise null. */
export const cleanTaskTitle = (value: string | null | undefined): string | null => {
	const title = (value ?? '').trim();
	return title && title.length <= TASK_TITLE_MAX ? title : null;
};
