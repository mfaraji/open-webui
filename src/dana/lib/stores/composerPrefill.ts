/**
 * Text to put in a chat's composer once it opens: "Change with …" on the Ongoing work screen
 * opens the primary conversation with the composer prefilled. The composer (MessageInput
 * override) takes it when its chat is the one asked for, so it is applied once.
 */
import { get, writable } from 'svelte/store';

/** `send`: the text is the person's own request (typed on Overview), so it is sent, not just filled in. */
export type ComposerPrefill = { chatId: string; text: string; send?: boolean };

export const composerPrefill = writable<ComposerPrefill | null>(null);

/** Asks for `text` in the composer of chat `chatId`. */
export const prefillComposer = (chatId: string, text: string, send = false) =>
	composerPrefill.set({ chatId, text, ...(send ? { send: true } : {}) });

/** The pending request for this chat (clearing it), else null. */
export const takeComposerRequest = (
	chatId: string | null | undefined
): { text: string; send: boolean } | null => {
	const pending = get(composerPrefill);
	if (!pending || !chatId || pending.chatId !== chatId) return null;
	composerPrefill.set(null);
	return { text: pending.text, send: !!pending.send };
};

/** The pending text for this chat (clearing it), else null. */
export const takeComposerPrefill = (chatId: string | null | undefined): string | null =>
	takeComposerRequest(chatId)?.text ?? null;
