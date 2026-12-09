// Pure helpers for the admin "Agent models" checklist.
import type { AgentCandidate } from '$dana/lib/apis/dana';

/** The allowed ids that can actually be chosen (compatible and still a candidate). */
export const selectableIds = (candidates: AgentCandidate[], allowed: string[]): string[] =>
	candidates.filter((item) => item.compatible && allowed.includes(item.id)).map((item) => item.id);

/** The same set of ids, in any order. */
export const sameSelection = (a: string[], b: string[]): boolean => {
	const left = new Set(a);
	const right = new Set(b);
	return left.size === right.size && [...left].every((id) => right.has(id));
};
