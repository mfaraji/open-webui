/**
 * The person's own Dana agent: its name, model and instructions (loaded from the server), whether
 * the sidebar's agent group is open, and whether the open chat is one of Dana's. The helpers
 * below are pure.
 */
import { derived, writable } from 'svelte/store';
import type { Socket } from 'socket.io-client';
import { getDanaAgent, type DanaAgent } from '$dana/lib/apis/dana';
import { listenDanaEvents } from '$dana/lib/danaEvents';
import { splitDanaContext } from '$dana/lib/chat/danaContext';

/** localStorage key for the sidebar's collapsible agent group (`'true'` / `'false'`). */
export const AGENT_GROUP_KEY = 'dana-agent-group';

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

/** Pages that belong to the agent: its own pages and Tasks. The primary chat is not a route. */
export const isAgentRoute = (pathname: string | null | undefined): boolean => {
	const path = pathname ?? '';
	return (
		path === '/tasks' ||
		path.startsWith('/tasks/') ||
		path === '/agent' ||
		path.startsWith('/agent/')
	);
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
	// The agent's engine only ever runs in the agent's conversations (the server refuses it elsewhere),
	// so a chat on it is the agent's: this covers the chats its workflows ran in.
	if ((chat.chat as { models?: string[] } | null | undefined)?.models?.includes('dana')) return true;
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

/** Whether the agent group in the sidebar is open: the saved choice, open by default. */
export const readAgentGroupOpen = (): boolean => {
	try {
		return storage()?.getItem(AGENT_GROUP_KEY) !== 'false';
	} catch {
		return true;
	}
};

/** The agent group's open state; persisted. */
export const agentGroupOpen = (() => {
	const store = writable<boolean>(readAgentGroupOpen());
	return {
		subscribe: store.subscribe,
		set: (open: boolean) => {
			try {
				storage()?.setItem(AGENT_GROUP_KEY, open ? 'true' : 'false');
			} catch {
				// Private mode: the choice only lasts for this visit.
			}
			store.set(open);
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
