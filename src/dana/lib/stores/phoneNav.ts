/**
 * Phone navigation: where the bottom tab bar shows, which tab is active, and where the Chat tab
 * returns to. The helpers are pure; `lastRegularChat` remembers the last non-Dana chat.
 */
import { writable } from 'svelte/store';

export type PhoneTab = 'chat' | 'agent';

export const LAST_CHAT_KEY = 'dana-last-chat';

/** Pages that carry the tab bar: new chat, any chat, the agent's pages and Tasks. */
export const showsPhoneTabBar = (pathname: string | null | undefined): boolean => {
	const path = pathname ?? '';
	if (path === '/') return true;
	if (path.startsWith('/c/')) return path.length > 3;
	return (
		path === '/agent' || path.startsWith('/agent/') || path === '/tasks' || path.startsWith('/tasks/')
	);
};

/** The tab to mark: the agent for its pages, Tasks and Dana's chats; Chat for everything else. */
export const activePhoneTab = (
	pathname: string | null | undefined,
	options: { isDana?: boolean; primaryChatId?: string | null; channelChatIds?: Set<string> } = {}
): PhoneTab => {
	const path = pathname ?? '';
	if (path === '/tasks' || path.startsWith('/tasks/')) return 'agent';
	if (path === '/agent' || path.startsWith('/agent/')) return 'agent';
	if (path.startsWith('/c/') && path.length > 3) {
		// The primary conversation is known before its chat has loaded.
		if (options.primaryChatId && path === `/c/${options.primaryChatId}`) return 'agent';
		if (options.channelChatIds?.has(path.slice(3))) return 'agent';
		return options.isDana ? 'agent' : 'chat';
	}
	return 'chat';
};

/**
 * Where the Chat tab goes: the last regular chat, else the new-chat page. Pressing it while Chat
 * is already showing starts a new chat.
 */
export const chatTabTarget = (active: PhoneTab, lastChatPath: string | null | undefined): string =>
	active === 'chat' ? '/' : lastChatPath && lastChatPath.startsWith('/c/') ? lastChatPath : '/';

/** A focused element the on-screen keyboard opens for. */
export const isTextEntry = (element: Element | null | undefined): boolean => {
	if (!element) return false;
	const tag = element.tagName;
	if (tag === 'TEXTAREA') return true;
	if (tag === 'INPUT') {
		const type = ((element as HTMLInputElement).type || 'text').toLowerCase();
		return !['button', 'checkbox', 'radio', 'range', 'file', 'submit', 'reset', 'image', 'color'].includes(
			type
		);
	}
	const editable = (element as HTMLElement).isContentEditable;
	return editable === true || element.getAttribute('contenteditable') === 'true';
};

const storage = () => {
	try {
		return typeof sessionStorage === 'undefined' ? null : sessionStorage;
	} catch {
		return null;
	}
};

const readLastChat = (): string | null => {
	try {
		const value = storage()?.getItem(LAST_CHAT_KEY);
		return value && value.startsWith('/c/') ? value : null;
	} catch {
		return null;
	}
};

/** Path of the last chat that is not Dana's (`/c/<id>`), kept for this tab session. */
export const lastRegularChat = (() => {
	const store = writable<string | null>(readLastChat());
	return {
		subscribe: store.subscribe,
		set: (path: string | null) => {
			try {
				if (path) storage()?.setItem(LAST_CHAT_KEY, path);
				else storage()?.removeItem(LAST_CHAT_KEY);
			} catch {
				// Private mode: remembered for this visit only.
			}
			store.set(path);
		}
	};
})();
