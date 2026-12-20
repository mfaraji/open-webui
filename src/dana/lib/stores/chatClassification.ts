import { danaToken } from '$dana/lib/auth';
/**
 * Which experience each opened conversation belongs to, as the server classifies it. Asked once per
 * chat id, so a deep link or a notification opens the right sidebar even before the chat has loaded,
 * and before the app could guess from the chat itself.
 */
import { get, writable } from 'svelte/store';

import { getChatExperience, type Experience } from '$dana/lib/apis/dana';

/** The server's answer per chat id; `null` when asking failed (offline), so callers can fall back. */
export const knownExperiences = writable<Record<string, Experience | null | undefined>>({});

const asking = new Map<string, Promise<Experience | null>>();

export const classifyChat = (
	chatId: string | null | undefined,
	token?: string
): Promise<Experience | null> => {
	if (!chatId || chatId.startsWith('local:')) return Promise.resolve(null);
	const known = get(knownExperiences)[chatId];
	if (known) return Promise.resolve(known);
	// A failed answer is asked again on the next visit.
	const pending = asking.get(chatId);
	if (pending) return pending;
	const request = getChatExperience(token ?? danaToken(), chatId)
		.then((experience) => {
			knownExperiences.update((all) => ({ ...all, [chatId]: experience }));
			return experience;
		})
		.catch(() => {
			knownExperiences.update((all) => ({ ...all, [chatId]: null }));
			return null;
		})
		.finally(() => asking.delete(chatId));
	asking.set(chatId, request);
	return request;
};

/** Forget what is known (another account signed in). */
export const resetClassification = () => {
	asking.clear();
	knownExperiences.set({});
};
