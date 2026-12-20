/**
 * Chat and the personal agent are two experiences. These helpers decide which one a page belongs to
 * (and so which sidebar and phone tab show), and where each returns to when you switch:
 * `lastRegularChat` remembers the last place in Chat, `lastAgentDestination` the last in the agent.
 */
import { writable } from 'svelte/store';

export type PhoneTab = 'chat' | 'agent';

export const LAST_CHAT_KEY = 'dana-last-chat';
export const LAST_AGENT_KEY = 'dana-last-agent';

/** Pages that carry the tab bar: new chat, any chat, the agent's pages and Tasks. */
export const showsPhoneTabBar = (pathname: string | null | undefined): boolean => {
	const path = pathname ?? '';
	if (path === '/') return true;
	if (path.startsWith('/c/')) return path.length > 3;
	return (
		path === '/agent' ||
		path.startsWith('/agent/') ||
		path === '/tasks' ||
		path.startsWith('/tasks/')
	);
};

/** Chat's own pages besides its conversations (they keep Chat's sidebar). */
const CHAT_PAGES = [
	'/notes',
	'/workspace',
	'/automations',
	'/calendar',
	'/playground',
	'/channels'
];

const under = (path: string, root: string) => path === root || path.startsWith(`${root}/`);

export type ExperienceOptions = {
	isDana?: boolean;
	primaryChatId?: string | null;
	channelChatIds?: Set<string>;
	/** What the server said about chats (`/dana/chats/{id}/experience`), by chat id. */
	known?: Record<string, PhoneTab | null | undefined>;
};

/**
 * Which experience a path belongs to, when that is certain: the agent's pages and Tasks, its main
 * conversation and channels, and any chat the server has classified; Chat's new-chat page and its
 * own pages. A chat not yet classified, and pages that belong to neither (settings, admin), give null.
 */
export const experienceOfPath = (
	pathname: string | null | undefined,
	options: ExperienceOptions = {}
): PhoneTab | null => {
	const path = pathname ?? '';
	if (under(path, '/tasks') || under(path, '/agent')) return 'agent';
	if (path.startsWith('/c/') && path.length > 3) {
		const id = path.slice(3);
		// The main conversation and channels are known before their chat has loaded.
		if (options.primaryChatId && id === options.primaryChatId) return 'agent';
		if (options.channelChatIds?.has(id)) return 'agent';
		return options.known?.[id] ?? null;
	}
	if (path === '/' || CHAT_PAGES.some((root) => under(path, root))) return 'chat';
	return null;
};

/** The tab to mark and the sidebar to show: the agent for its pages, Tasks and its conversations; Chat otherwise. */
export const activePhoneTab = (
	pathname: string | null | undefined,
	options: ExperienceOptions = {}
): PhoneTab => {
	const path = pathname ?? '';
	const certain = experienceOfPath(path, options);
	if (certain) return certain;
	if (path.startsWith('/c/') && path.length > 3) return options.isDana ? 'agent' : 'chat';
	return 'chat';
};

/**
 * The experience to show, or null while it cannot be known yet: before the agent has loaded (for
 * anything but Chat's own pages) and while the server is still classifying an opened conversation.
 * Nothing experience-specific is rendered while it is null, so the wrong sidebar never flashes.
 * When classifying failed (offline) the open chat's own look decides, as before.
 */
export const settledExperience = (
	pathname: string | null | undefined,
	options: ExperienceOptions,
	agent: { settled: boolean; available: boolean }
): PhoneTab | null => {
	const path = pathname ?? '';
	if (experienceOfPath(path) === 'chat') return 'chat';
	if (!agent.settled) return null;
	if (!agent.available) return 'chat';
	const certain = experienceOfPath(path, options);
	if (certain) return certain;
	if (path.startsWith('/c/') && path.length > 3) {
		const id = path.slice(3);
		if (id.startsWith('local:')) return 'chat';
		if (options.known?.[id] === null) return options.isDana ? 'agent' : 'chat';
		return null;
	}
	return 'chat';
};

/** A place Chat can be returned to: a conversation, the new-chat page or one of Chat's pages. */
export const isChatDestination = (path: string | null | undefined): path is string => {
	if (!path) return false;
	const bare = path.split(/[?#]/)[0];
	return (bare.startsWith('/c/') && bare.length > 3) || experienceOfPath(bare) === 'chat';
};

/**
 * Where the Chat tab goes: the last place in Chat (a conversation or one of its pages), else the
 * new-chat page. Pressing it while Chat is already showing starts a new chat.
 */
export const chatTabTarget = (active: PhoneTab, lastChatPath: string | null | undefined): string =>
	active === 'chat' ? '/' : isChatDestination(lastChatPath) ? lastChatPath : '/';

/**
 * Where the agent goes back to: the last of its pages or conversations, else null (its main
 * conversation). A conversation is only returned to while it is still known to be the agent's.
 */
export const agentTabTarget = (
	lastAgentPath: string | null | undefined,
	options: ExperienceOptions = {}
): string | null => {
	if (!lastAgentPath) return null;
	return experienceOfPath(lastAgentPath, options) === 'agent' ? lastAgentPath : null;
};

/**
 * Where entering the assistant goes: back to where it was left this session (its last page or
 * conversation), else Overview, its landing page.
 */
export const agentEntryTarget = (
	lastAgentPath: string | null | undefined,
	options: ExperienceOptions = {}
): string => agentTabTarget(lastAgentPath, options) ?? '/agent';

/** A focused element the on-screen keyboard opens for. */
export const isTextEntry = (element: Element | null | undefined): boolean => {
	if (!element) return false;
	const tag = element.tagName;
	if (tag === 'TEXTAREA') return true;
	if (tag === 'INPUT') {
		const type = ((element as HTMLInputElement).type || 'text').toLowerCase();
		return ![
			'button',
			'checkbox',
			'radio',
			'range',
			'file',
			'submit',
			'reset',
			'image',
			'color'
		].includes(type);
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

const remembered = (key: string, valid: (path: string) => boolean) => {
	const read = (): string | null => {
		try {
			const value = storage()?.getItem(key);
			return value && valid(value) ? value : null;
		} catch {
			return null;
		}
	};
	const store = writable<string | null>(read());
	return {
		subscribe: store.subscribe,
		set: (path: string | null) => {
			try {
				if (path) storage()?.setItem(key, path);
				else storage()?.removeItem(key);
			} catch {
				// Private mode: remembered for this visit only.
			}
			store.set(path);
		}
	};
};

/** The last place in Chat (`/c/<id>`, `/` or one of Chat's pages), kept for this tab session. */
export const lastRegularChat = remembered(LAST_CHAT_KEY, isChatDestination);

/** The last place in the agent (a conversation or one of its pages), kept for this tab session. */
export const lastAgentDestination = remembered(
	LAST_AGENT_KEY,
	(path) =>
		(path.startsWith('/c/') && path.length > 3) || under(path, '/agent') || under(path, '/tasks')
);
