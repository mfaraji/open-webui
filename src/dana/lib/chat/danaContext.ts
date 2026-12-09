/**
 * The first message of a linked Dana chat is `<instruction>\n\n<dana-context source="…" chat="…">
 * transcript</dana-context>` (backend/open_webui/utils/dana_delegation.py, `context_block`).
 * The app shows the instruction and keeps the transcript behind a chip; the stored content is
 * never changed. Also the pure label helpers for the delegation card and the send sheet.
 */
import type { DelegationScope, DelegationStatus } from '$dana/lib/apis/dana';

/** `raw` is the block exactly as stored, to put back when the instruction is edited. */
export type DanaContext = { source: string; chatId: string; transcript: string; raw: string };

const BLOCK =
	/<dana-context source="([^"]*)" chat="([^"]*)">\r?\n?([\s\S]*?)\r?\n?<\/dana-context>[ \t\r\n]*$/;

/** Splits a message into what the person asked and the context block, when there is one. */
export const splitDanaContext = (
	content: string | null | undefined
): { instruction: string; context: DanaContext | null } => {
	const text = content ?? '';
	const match = BLOCK.exec(text);
	if (!match) return { instruction: text, context: null };
	return {
		instruction: text.slice(0, match.index).replace(/[\r\n\s]+$/, ''),
		context: {
			source: match[1],
			chatId: match[2],
			transcript: match[3],
			raw: text.slice(match.index).replace(/[\r\n\s]+$/, '')
		}
	};
};

export type Translate = (key: string, options?: Record<string, unknown>) => string;

/** i18n key for each delegation state (the English string is the key; `{{name}}` is the agent's name). */
export const STATUS_KEYS: Record<DelegationStatus, string> = {
	queued: '{{name}} is working…',
	running: '{{name}} is working…',
	needs_approval: 'Needs your approval',
	done: 'Done',
	failed: '{{name}} could not finish this'
};

export const statusKey = (status: DelegationStatus): string =>
	STATUS_KEYS[status] ?? STATUS_KEYS.running;

/** The status text, with the agent's name filled in (`name` comes from `displayAgentName`). */
export const statusLabel = (status: DelegationStatus, tr: Translate, name: string): string =>
	tr(statusKey(status), { name });

/** Dana is still on it: show the spinner. */
export const isWorking = (status: DelegationStatus): boolean =>
	status === 'queued' || status === 'running';

/**
 * "This reply" or "Whole conversation · N messages". `num` formats the count (Persian digits);
 * the plural is chosen from the real number.
 */
export const scopeLabel = (
	scope: DelegationScope,
	messageCount: number,
	tr: Translate,
	num: (value: number) => string = String
): string =>
	scope === 'reply'
		? tr('This reply')
		: tr('Whole conversation · {{n}} messages', { count: messageCount, n: num(messageCount) });
