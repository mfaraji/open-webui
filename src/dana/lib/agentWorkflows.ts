// Pure helpers for the agent's Workflows page.
import type { AutomationResponse } from '$lib/apis/automations';

export type WorkflowState = 'active' | 'paused' | 'failed';

/** Paused wins; otherwise a workflow whose last run failed says so until a run succeeds. */
export const workflowState = (item: Pick<AutomationResponse, 'is_active' | 'last_run'>): WorkflowState =>
	!item.is_active ? 'paused' : item.last_run?.status === 'error' ? 'failed' : 'active';

/** Server times are nanoseconds; Date wants milliseconds. */
export const nsToDate = (ns: number | null | undefined): Date | null =>
	ns ? new Date(Math.floor(ns / 1_000_000)) : null;

/** The next run to show: the first upcoming one the server listed, else next_run_at; none while paused. */
export const nextRun = (
	item: Pick<AutomationResponse, 'is_active' | 'next_run_at' | 'next_runs'>
): Date | null => {
	if (!item.is_active) return null;
	const first = item.next_runs?.[0];
	return nsToDate(first ?? item.next_run_at);
};

/** A short date and time in the reader's locale (fa-IR uses the Solar Hijri calendar). */
export const formatWhen = (date: Date | null, locale: string): string => {
	if (!date) return '';
	try {
		return new Intl.DateTimeFormat(locale, { dateStyle: 'medium', timeStyle: 'short' }).format(date);
	} catch {
		return date.toLocaleString();
	}
};

/** Keep page 1 fresh on top without dropping or repeating items from later pages. */
export const mergeWorkflows = (
	first: AutomationResponse[],
	rest: AutomationResponse[]
): AutomationResponse[] => {
	const seen = new Set(first.map((item) => item.id));
	return [...first, ...rest.filter((item) => !seen.has(item.id))];
};
