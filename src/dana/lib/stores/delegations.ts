import { danaToken } from '$dana/lib/auth';
/**
 * Hand-offs of the open chat. `delegations` holds the ones for `delegationsChatId`: for a source
 * chat, everything sent from it; for a linked Dana chat, the one it was created from.
 * `sendToDanaRequest` is how the reply action and the chat menu ask the sheet to open.
 */
import { get, writable } from 'svelte/store';
import { listDelegations, type Delegation } from '$dana/lib/apis/dana';
import type { SendToDanaRequest } from '$dana/lib/chat/handoff';

export const delegations = writable<Delegation[]>([]);
export const delegationsChatId = writable('');
export const sendToDanaRequest = writable<SendToDanaRequest | null>(null);

export const requestSendToDana = (request: SendToDanaRequest) => sendToDanaRequest.set(request);

let requestNumber = 0;

/** Oldest first, so a newer delegation replaces its older self and cards keep their order. */
export const upsertDelegation = (delegation: Delegation) =>
	delegations.update((list) => {
		const index = list.findIndex((item) => item.id === delegation.id);
		if (index === -1) return [...list, delegation].sort((a, b) => a.created_at - b.created_at);
		const next = [...list];
		next[index] = delegation;
		return next;
	});

/** Replaces a delegation with the one that supersedes it (a retry returns a new one). */
export const replaceDelegation = (oldId: string, delegation: Delegation) =>
	delegations.update((list) => {
		const rest = list.filter((item) => item.id !== oldId && item.id !== delegation.id);
		return [...rest, delegation].sort((a, b) => a.created_at - b.created_at);
	});

/**
 * Loads the hand-offs for a chat; an empty id clears them. A slow answer for a chat the person
 * has already left is dropped.
 */
export const loadDelegations = async (chatId: string | null | undefined, token?: string) => {
	const request = ++requestNumber;
	const id = chatId ?? '';
	if (get(delegationsChatId) !== id) {
		delegations.set([]);
		delegationsChatId.set(id);
	}
	if (!id) return;
	try {
		const list = await listDelegations(token ?? danaToken(), id);
		if (request !== requestNumber) return;
		delegations.set([...list].sort((a, b) => a.created_at - b.created_at));
	} catch {
		// A chat without hand-offs, or an offline moment: the cards simply do not show.
	}
};

/** Whether a `dana:delegation:changed` event concerns what is on screen. */
export const concernsOpenChat = (
	event: { id?: string; chat_id?: string | null },
	openChatId: string,
	known: Delegation[]
) =>
	!!openChatId &&
	((!!event.chat_id && event.chat_id === openChatId) ||
		(!!event.id && known.some((item) => item.id === event.id)));
