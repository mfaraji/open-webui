/**
 * The person's own Dana agent: its name, model and instructions (loaded from the server), which
 * sidebar tab they use, and whether the open chat is one of Dana's. The helpers below are pure.
 */
import { derived, writable } from 'svelte/store';
import type { Socket } from 'socket.io-client';
import { getDanaAgent, type DanaAgent } from '$dana/lib/apis/dana';
import { listenDanaEvents } from '$dana/lib/danaEvents';
import { splitDanaContext } from '$dana/lib/chat/danaContext';

export type SidebarTab = 'chat' | 'agent';

export const SIDEBAR_TAB_KEY = 'dana-sidebar-tab';

/** `null` until the first successful load: the agent UI stays hidden. */
export const danaAgent = writable<DanaAgent | null>(null);

/** The agent's own name, trimmed; null when it has none (or the agent is not available). */
export const danaAgentName = derived(danaAgent, ($agent) =>
	$agent?.available ? ($agent.name?.trim() || null) : null
);

/** The open chat is the primary conversation or a chat Dana made (set by the chat navbar). */
export const openChatIsDana = writable(false);

type Translate = (key: string, options?: Record<string, unknown>) => string;

/** The name to show for the agent: the person's own, else "Dana" / "دانا". */
export const displayAgentName = (
	agent: { name?: string | null } | null | undefined,
	t: Translate
): string => agent?.name?.trim() || t('Dana');

/** Which sidebar tab a page belongs to; null when it says nothing (keep the saved choice). */
export const tabForRoute = (
	pathname: string | null | undefined,
	options: { isDana?: boolean } = {}
): SidebarTab | null => {
	const path = pathname ?? '';
	if (path === '/tasks' || path.startsWith('/tasks/')) return 'agent';
	if (path === '/agent' || path.startsWith('/agent/')) return 'agent';
	if (path.startsWith('/c/') && path.length > 3) return options.isDana ? 'agent' : 'chat';
	return null;
};

/**
 * The tab a key press on the tab strip moves to (arrow keys follow the reading direction, so in
 * RTL the first tab is on the right and ArrowLeft goes forward). Null for other keys.
 */
export const tabAfterKey = (current: SidebarTab, key: string, rtl: boolean): SidebarTab | null => {
	const order: SidebarTab[] = ['chat', 'agent'];
	if (key === 'Home') return order[0];
	if (key === 'End') return order[order.length - 1];
	if (key !== 'ArrowLeft' && key !== 'ArrowRight') return null;
	const forward = key === (rtl ? 'ArrowLeft' : 'ArrowRight');
	const index = order.indexOf(current) + (forward ? 1 : -1);
	return order[Math.min(order.length - 1, Math.max(0, index))];
};

type ChatLike = {
	id?: string | null;
	meta?: { dana?: unknown } | null;
	chat?: { meta?: { dana?: unknown } | null; history?: unknown } | null;
} | null;

/**
 * A chat that belongs to the agent: the primary conversation, or one made by "Send to Dana"
 * (`chat.meta.dana`, as the hand-off code checks; the first message's context block is the
 * fallback while the meta has not loaded).
 */
export const isDanaChat = (
	chat: ChatLike | undefined,
	primaryChatId: string | null | undefined,
	history?: { messages?: Record<string, { role?: string; parentId?: string | null; content?: string } | undefined> } | null
): boolean => {
	if (!chat) return false;
	if (chat.id && primaryChatId && chat.id === primaryChatId) return true;
	if (chat.meta?.dana || chat.chat?.meta?.dana) return true;
	for (const id in history?.messages ?? {}) {
		const message = history?.messages?.[id];
		if (message?.role === 'user' && !message.parentId)
			return !!splitDanaContext(message.content).context;
	}
	return false;
};

const storage = () => {
	try {
		return typeof localStorage === 'undefined' ? null : localStorage;
	} catch {
		return null;
	}
};

export const readSidebarTab = (): SidebarTab => {
	try {
		return storage()?.getItem(SIDEBAR_TAB_KEY) === 'agent' ? 'agent' : 'chat';
	} catch {
		return 'chat';
	}
};

const writeSidebarTab = (tab: SidebarTab) => {
	try {
		storage()?.setItem(SIDEBAR_TAB_KEY, tab);
	} catch {
		// Private mode: the choice only lasts for this visit.
	}
};

/** The tab the person last chose; persisted. */
export const sidebarTab = (() => {
	const store = writable<SidebarTab>(readSidebarTab());
	return {
		subscribe: store.subscribe,
		set: (tab: SidebarTab) => {
			writeSidebarTab(tab);
			store.set(tab === 'agent' ? 'agent' : 'chat');
		}
	};
})();

let loadNumber = 0;

/** Loads the agent; a slow older answer never replaces a newer one. */
export const loadDanaAgent = async (token?: string): Promise<DanaAgent | null> => {
	const request = ++loadNumber;
	try {
		const agent = await getDanaAgent(token ?? localStorage.token);
		if (request === loadNumber) danaAgent.set(agent);
		return agent;
	} catch {
		// Offline or signed out: keep what is shown; the agent UI stays hidden until a load works.
		return null;
	}
};

/** Reloads the agent on `dana:agent:changed`. Returns the function that stops listening. */
export const watchDanaAgent = (socket: Socket | null | undefined, token?: string) =>
	listenDanaEvents(socket, (event) => {
		if (event.type === 'dana:agent:changed') void loadDanaAgent(token);
	});
