/**
 * Pure helpers for "Send to Dana": which messages and files a hand-off covers, and when the
 * actions are offered. The server computes the real context; this mirrors it for the sheet.
 */
import type { Delegation, DelegationScope } from '$dana/lib/apis/dana';
import { splitDanaContext } from '$dana/lib/chat/danaContext';

export const DANA_MODEL_ID = 'dana';
/** Mirrors MAX_FILES in backend/open_webui/utils/dana_delegation.py. */
export const MAX_FILES = 20;

type Message = {
	id?: string;
	role?: string;
	model?: string;
	done?: boolean;
	content?: string;
	parentId?: string | null;
	files?: { type?: string; id?: string; name?: string; file?: { id?: string } }[];
};
export type HistoryLike = {
	messages?: Record<string, Message | undefined>;
	currentId?: string | null;
};

/** The messages from the start of the branch down to `anchorId`, oldest first. */
export const branchTo = (history: HistoryLike | null | undefined, anchorId: string): Message[] => {
	const list: Message[] = [];
	const seen = new Set<string>();
	let id: string | null | undefined = anchorId;
	while (id && !seen.has(id)) {
		const message: Message | undefined = history?.messages?.[id];
		if (!message) break;
		seen.add(id);
		list.push(message);
		id = message.parentId;
	}
	return list.reverse();
};

/** What a scope covers: the reply and the prompt before it, or the whole branch. */
export const scopeMessages = (
	history: HistoryLike | null | undefined,
	anchorId: string,
	scope: DelegationScope
): Message[] => {
	const branch = branchTo(history, anchorId);
	if (scope !== 'reply') return branch;
	return branch.length >= 2 && branch[branch.length - 2].role === 'user'
		? branch.slice(-2)
		: branch.slice(-1);
};

/** Files attached in the scope, once each, like the server's `build_context`. */
export const scopeFiles = (
	history: HistoryLike | null | undefined,
	anchorId: string,
	scope: DelegationScope
): { id: string; name: string }[] => {
	const files: { id: string; name: string }[] = [];
	const seen = new Set<string>();
	for (const message of scopeMessages(history, anchorId, scope)) {
		for (const item of message.files ?? []) {
			if (!item || item.type !== 'file') continue;
			const id = item.id || item.file?.id;
			if (!id || seen.has(id) || /^(https?|data):/.test(id)) continue;
			seen.add(id);
			files.push({ id, name: item.name || id });
		}
	}
	return files.slice(0, MAX_FILES);
};

export type SendToDanaRequest = { chatId: string; messageId: string; scope: DelegationScope };

type ModelLike = { id?: string };

/** The first message of a Dana chat that was created from a hand-off, if the history has one. */
export const linkedContext = (history: HistoryLike | null | undefined) => {
	for (const id in history?.messages ?? {}) {
		const message = history?.messages?.[id];
		if (message?.role === 'user' && !message.parentId)
			return splitDanaContext(message.content).context;
	}
	return null;
};

/**
 * The chat a person is reading was created by a hand-off: from `chat.meta.dana`, the delegation
 * that points at it, or (before either has loaded) its first message.
 */
export const linkedSource = (
	chatId: string,
	delegations: Delegation[],
	history?: HistoryLike | null,
	meta?: { dana?: { source_chat_id?: string; source_title?: string } } | null
): { chatId: string; title: string } | null => {
	if (meta?.dana?.source_chat_id)
		return { chatId: meta.dana.source_chat_id, title: meta.dana.source_title ?? '' };
	const delegation = delegations.find((item) => item.dana_chat_id === chatId);
	if (delegation) return { chatId: delegation.source_chat_id, title: delegation.source_title };
	const context = linkedContext(history);
	return context?.chatId ? { chatId: context.chatId, title: context.source } : null;
};

/**
 * Whether "Send to Dana" is offered: a saved chat, the Dana model is installed, the reply is
 * not Dana's own, and the chat is not itself a Dana chat made from a hand-off.
 */
export const canSendToDana = (input: {
	chatId: string | null | undefined;
	saved: boolean;
	temporary: boolean;
	models: ModelLike[] | null | undefined;
	history?: HistoryLike | null;
	messageId?: string | null;
	/** The chat was made by a hand-off (`chat.meta.dana`, a delegation pointing at it, or its first message). */
	linked?: boolean;
	readOnly?: boolean;
}): boolean => {
	if (!input.chatId || !input.saved || input.temporary || input.readOnly) return false;
	if (!(input.models ?? []).some((model) => model?.id === DANA_MODEL_ID)) return false;
	if (input.linked) return false;
	const anchor = input.messageId ? input.history?.messages?.[input.messageId] : undefined;
	if (input.messageId && (!anchor || anchor.done === false)) return false;
	if (anchor?.role === 'assistant' && anchor.model === DANA_MODEL_ID) return false;
	return true;
};
