/**
 * Text to put in a chat's composer once it opens: "Change with …" on the Ongoing work screen
 * opens the primary conversation with the composer prefilled. The composer (MessageInput
 * override) takes it when its chat is the one asked for, so it is applied once.
 */
import { get, writable } from 'svelte/store';

export type ComposerPrefill = { chatId: string; text: string };

export const composerPrefill = writable<ComposerPrefill | null>(null);

/** Asks for `text` in the composer of chat `chatId`. */
export const prefillComposer = (chatId: string, text: string) => composerPrefill.set({ chatId, text });

/** The pending text for this chat (clearing it), else null. */
export const takeComposerPrefill = (chatId: string | null | undefined): string | null => {
	const pending = get(composerPrefill);
	if (!pending || !chatId || pending.chatId !== chatId) return null;
	composerPrefill.set(null);
	return pending.text;
};
