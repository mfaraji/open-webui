/**
 * Behaviour that Chat.svelte reaches through its `dana-hook` lines. Keeping the logic here
 * leaves the hook lines in the upstream file to one-liners.
 */
import { classifyHtmlPreview, originalHtmlSource } from '$dana/lib/utils/messagePreview';
import { registerStreamController } from '$dana/lib/stores/streamActivity';

export { markStreamActivity } from '$dana/lib/stores/streamActivity';

type PreviewEntry = {
	type: 'iframe';
	variant: 'message';
	content: string;
	body: string;
	direction: 'rtl' | 'ltr';
};

/**
 * Message-like HTML fragments (text with <b>/<i> and newlines) get a dedicated preview wrapper.
 * `content` stays the original HTML so Copy, Download and matching the source code block keep
 * working. Returns null for everything else, which then uses the standard document.
 */
export const htmlMessagePreview = (group: Parameters<typeof classifyHtmlPreview>[0]): PreviewEntry | null => {
	const preview = classifyHtmlPreview(group);
	if (preview.kind !== 'message') return null;
	return {
		type: 'iframe',
		variant: 'message',
		content: originalHtmlSource(group.html),
		body: preview.body,
		direction: preview.direction
	};
};

/**
 * Watchdog for replies that went silent: reconnect if the socket is down, otherwise re-run the
 * reconnect sync, which reloads or fails replies whose task is gone. Returns the unregister
 * function, to be handed to `onDestroy`.
 */
export const registerChatWatchdog = (chat: {
	history: () => { messages?: Record<string, { done?: boolean } | undefined> } | undefined;
	socket: () => { connected?: boolean; connect: () => void } | null | undefined;
	resync: () => Promise<void>;
	stop: (messageId: string) => Promise<void> | void;
}) =>
	registerStreamController({
		owns: (messageId) => !!chat.history()?.messages?.[messageId],
		stop: (messageId) => chat.stop(messageId),
		recover: async (messageId) => {
			const message = chat.history()?.messages?.[messageId];
			if (!message || message.done) return;
			const socket = chat.socket();
			if (!socket?.connected) {
				socket?.connect();
				return;
			}
			await chat.resync();
		}
	});

/** The managed Generative UI filter (backend/open_webui/genui/catalog.py FILTER_ID). */
const GENUI_FILTER_ID = 'generative_ui';

/**
 * Composer toggles that start switched on for a new chat: each model's own defaults, plus
 * Generative UI on every model that offers it. The filter is global, so that is every model
 * while the admin keeps it enabled; users can still switch it off per chat.
 */
export const defaultFilterIds = (
	models: { filters?: { id: string }[]; info?: { meta?: { defaultFilterIds?: string[] } } }[]
): string[] => [
	...new Set(
		models.flatMap((model) => [
			...(model.info?.meta?.defaultFilterIds ?? []),
			...((model.filters ?? []).some((filter) => filter.id === GENUI_FILTER_ID) ? [GENUI_FILTER_ID] : [])
		])
	)
];
