// Pure helpers for the memory page and the memory chips.

export type MemoryVisibility = 'shared' | 'agent_only';
export type MemoryFilter = 'all' | MemoryVisibility;

/** A memory as either API returns it: Dana's rows carry `visibility`, upstream's `meta.dana_visibility`. */
export type MemoryLike = {
	content?: string | null;
	path?: string | null;
	visibility?: string | null;
	meta?: { dana_visibility?: string | null } | null;
};

export const isVisibility = (value: unknown): value is MemoryVisibility =>
	value === 'shared' || value === 'agent_only';

/** Who may see a memory. Missing or unknown means shared, so older memories stay visible in Chat. */
export const visibilityOf = (memory: MemoryLike | null | undefined): MemoryVisibility => {
	const value = memory?.visibility ?? memory?.meta?.dana_visibility;
	return value === 'agent_only' ? 'agent_only' : 'shared';
};

export const otherVisibility = (value: MemoryVisibility): MemoryVisibility =>
	value === 'shared' ? 'agent_only' : 'shared';

/** Rows of one visibility (or all) whose content or path contains the query, ignoring case and outer spaces. */
export const filterMemories = <T extends MemoryLike>(
	rows: readonly T[],
	visibility: MemoryFilter,
	query: string
): T[] => {
	const needle = query.trim().toLowerCase();
	return rows.filter((row) => {
		if (visibility !== 'all' && visibilityOf(row) !== visibility) return false;
		if (!needle) return true;
		return (
			(row.content ?? '').toLowerCase().includes(needle) ||
			(row.path ?? '').toLowerCase().includes(needle)
		);
	});
};

export const countByVisibility = (rows: readonly MemoryLike[]) => {
	const counts = { all: rows.length, shared: 0, agent_only: 0 };
	for (const row of rows) counts[visibilityOf(row)] += 1;
	return counts;
};

/** The filter a key press on the segmented control moves to (arrow keys follow the reading direction). */
export const filterAfterKey = (current: MemoryFilter, key: string, rtl: boolean): MemoryFilter | null => {
	const order: MemoryFilter[] = ['all', 'shared', 'agent_only'];
	if (key === 'Home') return order[0];
	if (key === 'End') return order[order.length - 1];
	if (key !== 'ArrowLeft' && key !== 'ArrowRight') return null;
	const forward = key === (rtl ? 'ArrowLeft' : 'ArrowRight');
	const index = order.indexOf(current) + (forward ? 1 : -1);
	return order[Math.min(order.length - 1, Math.max(0, index))];
};
