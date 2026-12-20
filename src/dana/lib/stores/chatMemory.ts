import { danaToken } from '$dana/lib/auth';
/**
 * Which chats have memory switched off, keyed by chat id. A chat that was never loaded is absent
 * (memory on). Loaded when a chat opens, set by the chat menu, and kept current by the
 * `dana:chat:memory` event (another device or tab flipped it).
 */
import { get, writable } from 'svelte/store';
import type { Socket } from 'socket.io-client';
import { getChatMemory, setChatMemory } from '$dana/lib/apis/dana';
import { listenDanaEvents } from '$dana/lib/danaEvents';

export const chatMemoryOff = writable<Record<string, boolean>>({});

/** A copy of the map with one chat's switch recorded. Pure. */
export const withChatMemory = (
	state: Record<string, boolean>,
	chatId: string,
	off: boolean
): Record<string, boolean> => (!!state[chatId] === off && chatId in state ? state : { ...state, [chatId]: off });

export const recordChatMemory = (chatId: string, off: boolean) =>
	chatMemoryOff.update((state) => withChatMemory(state, chatId, off));

/** Reads the switch for a saved chat from the server; a failed read keeps what is known. */
export const loadChatMemory = async (chatId: string, token?: string): Promise<boolean> => {
	try {
		const result = await getChatMemory(token ?? danaToken(), chatId);
		recordChatMemory(chatId, result.off);
		return result.off;
	} catch {
		return !!get(chatMemoryOff)[chatId];
	}
};

/** Switches memory off or on for a chat. Throws when the server refuses. */
export const switchChatMemory = async (chatId: string, off: boolean, token?: string) => {
	const result = await setChatMemory(token ?? danaToken(), chatId, off);
	recordChatMemory(chatId, result.off);
	return result.off;
};

/** Follows `dana:chat:memory`. Returns the function that stops listening. */
export const watchChatMemory = (socket: Socket | null | undefined) =>
	listenDanaEvents(socket, (event) => {
		if (event.type !== 'dana:chat:memory') return;
		const { chat_id, off } = event.data;
		if (chat_id && typeof off === 'boolean') recordChatMemory(chat_id, off);
	});
