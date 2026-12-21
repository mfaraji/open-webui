import { danaToken } from '$dana/lib/auth';
/**
 * The agent's channels: named conversations with the same agent, for ongoing topics. Loaded from
 * the server and again when it says they changed. The helpers below are pure.
 */
import { derived, writable } from 'svelte/store';
import type { Socket } from 'socket.io-client';

import { ensureDefaultChannel, listChannels, type DanaChannel } from '$dana/lib/apis/dana';
import { listenDanaEvents } from '$dana/lib/danaEvents';
import i18next from 'i18next';

/** localStorage key for the sidebar's Channels section (`'true'` / `'false'`). */
export const CHANNELS_OPEN_KEY = 'dana-channels-open';
/** The longest name the server accepts. */
export const CHANNEL_NAME_MAX = 60;

/**
 * What the default channel was called before it became "General". The name is stored with the channel
 * (in the person's language at the time it was made), so existing ones keep the old name in the database
 * and are only shown as "General": no migration of live rows.
 */
const LEGACY_DEFAULT_NAMES = new Set(['everything', 'everything (dana)', 'همه چیز', 'همه\u200cچیز']);

/** The channels as they are shown: the default channel under its old stored name reads "General". */
export const withDisplayNames = (
	channels: DanaChannel[],
	general: string
): DanaChannel[] =>
	channels.map((channel) =>
		channel.default && LEGACY_DEFAULT_NAMES.has(channel.name.trim().toLowerCase())
			? { ...channel, name: general }
			: channel
	);

/** `null` until the first successful load. */
export const danaChannels = writable<DanaChannel[] | null>(null);

/** Channels for the sidebar list, in the order they were made. */
export const activeChannels = (channels: DanaChannel[] | null | undefined): DanaChannel[] =>
	(channels ?? []).filter((channel) => !channel.archived);

export const archivedChannels = (channels: DanaChannel[] | null | undefined): DanaChannel[] =>
	(channels ?? []).filter((channel) => channel.archived);

/** The channel a chat is the conversation of, or null (the main conversation, any other chat). */
export const channelOfChat = (
	channels: DanaChannel[] | null | undefined,
	chatId: string | null | undefined
): DanaChannel | null =>
	(chatId && (channels ?? []).find((channel) => channel.chat_id === chatId)) || null;

const key = (name: string) =>
	name
		.toLocaleLowerCase()
		.replace(/[\p{P}\p{S}\s_]+/gu, ' ')
		.trim();

/**
 * What is wrong with a name before it is sent, as an i18n key; null when it looks fine. The server
 * checks again (and has the final word on duplicates).
 */
export const channelNameProblem = (
	name: string,
	channels: DanaChannel[] | null | undefined,
	exceptId?: string
): string | null => {
	const clean = name.replace(/\s+/g, ' ').trim().replace(/^#+/, '').trim();
	if (!clean) return 'A channel needs a name';
	if (clean.length > CHANNEL_NAME_MAX) return 'Keep the channel name short';
	if (/[<>{}]/.test(clean)) return 'A channel name cannot contain < > { }';
	if (
		(channels ?? []).some((channel) => channel.id !== exceptId && key(channel.name) === key(clean))
	)
		return 'There is already a channel with this name';
	return null;
};

let loadNumber = 0;

/** Loads the channels; a slow older answer never replaces a newer one. */
export const loadChannels = async (token?: string): Promise<DanaChannel[] | null> => {
	const request = ++loadNumber;
	try {
		const channels = await listChannels(token ?? danaToken());
		const shown = withDisplayNames(channels, i18next.t('General') as string);
		if (request === loadNumber) danaChannels.set(shown);
		return shown;
	} catch {
		return null;
	}
};

let ensuring: Promise<void> | null = null;

/**
 * Makes sure the person has their default ("General") channel: the server makes it the first time and
 * returns the same one every time after, so asking again (another tab, a reload) is harmless. Runs
 * only when the channel list was read and has none, and never twice at once.
 */
export const ensureEverythingChannel = (
	channels: DanaChannel[] | null,
	name: string
): Promise<void> => {
	if (!channels || channels.some((channel) => channel.default)) return Promise.resolve();
	if (ensuring) return ensuring;
	ensuring = ensureDefaultChannel(danaToken(), name)
		.then(() => void loadChannels())
		.catch(() => {})
		.finally(() => {
			ensuring = null;
		});
	return ensuring;
};

/** Reloads on `dana:channels:changed`; `onChange` runs after each reload. Returns the stop function. */
export const watchChannels = (
	socket: Socket | null | undefined,
	token?: string,
	onChange?: (channels: DanaChannel[] | null) => void
) =>
	listenDanaEvents(socket, (event) => {
		if (event.type === 'dana:channels:changed')
			void loadChannels(token).then((channels) => onChange?.(channels));
	});

const storage = () => {
	try {
		return typeof localStorage === 'undefined' ? null : localStorage;
	} catch {
		return null;
	}
};

/** Whether the sidebar's Channels section is open: the saved choice, open by default. */
export const channelsOpen = (() => {
	const read = () => {
		try {
			return storage()?.getItem(CHANNELS_OPEN_KEY) !== 'false';
		} catch {
			return true;
		}
	};
	const store = writable<boolean>(read());
	return {
		subscribe: store.subscribe,
		set: (open: boolean) => {
			try {
				storage()?.setItem(CHANNELS_OPEN_KEY, open ? 'true' : 'false');
			} catch {
				// Private mode: the choice only lasts for this visit.
			}
			store.set(open);
		}
	};
})();

/** Chat ids of every channel, archived ones too. */
export const channelChatIds = derived(
	danaChannels,
	($channels) => new Set(($channels ?? []).map((channel) => channel.chat_id))
);
