// Pure helpers for the agent's chat list in the sidebar.
import type { AgentChat, DelegationStatus } from '$dana/lib/apis/dana';

/** The server's page size for `GET /agent/chats`. */
export const PAGE_SIZE = 30;

/**
 * `first` stays on top; chats of `rest` that `first` does not have follow, so a refreshed page 1
 * never drops older pages already loaded and a chat is never listed twice. Newest first overall.
 */
export const mergeAgentChats = (first: AgentChat[], rest: AgentChat[]): AgentChat[] => {
	const seen = new Set(first.map((chat) => chat.id));
	return [...first, ...rest.filter((chat) => !seen.has(chat.id))].sort(
		(a, b) => b.updated_at - a.updated_at
	);
};

export type StatusTone = 'working' | 'approval' | 'done' | 'failed';

/** Colour group of a hand-off status for the row's chip; null when the chat has no hand-off. */
export const statusTone = (status: DelegationStatus | null | undefined): StatusTone | null => {
	switch (status) {
		case 'queued':
		case 'running':
			return 'working';
		case 'needs_approval':
			return 'approval';
		case 'done':
			return 'done';
		case 'failed':
			return 'failed';
		default:
			return null;
	}
};
