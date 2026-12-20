/**
 * The assistant's pages, in the order its sidebar lists them. `primary` is the operational
 * navigation (what to look at and decide); `secondary` (Memory, Settings) sits below it and the
 * channels. "Conversation" is the main conversation: it is a chat, not a route, so it has no entry
 * here (the sidebar builds its link from the agent's primary chat id).
 */
export const AGENT_HOME = '/agent';
export const AGENT_ATTENTION = '/agent/attention';
export const AGENT_WORK = '/agent/work';

export const agentOverview = { href: AGENT_HOME, label: 'Overview', icon: 'overview' } as const;

/** Between Conversation and Channels. */
export const agentOperations = [
	{ href: AGENT_ATTENTION, label: 'Needs attention', icon: 'inbox' },
	{ href: AGENT_WORK, label: 'Ongoing work', icon: 'calendar' },
	{ href: '/tasks', label: 'Tasks', icon: 'tasks' }
] as const;

/** Below Channels. */
export const agentSecondaryPages = [
	{ href: '/agent/memory', label: 'Memory', icon: 'memory' },
	{ href: '/agent/settings', label: 'Settings', icon: 'sliders' }
] as const;

/** Every page link, in sidebar order (Overview first), for places that list them flat. */
export const agentPages = [
	agentOverview,
	...agentOperations,
	...agentSecondaryPages
] as const;

/**
 * Whether `path` is on the page at `href`. Overview is exactly `/agent`: every other agent page is
 * under it, so a prefix match would keep Overview marked everywhere.
 */
export const isOnPage = (path: string, href: string): boolean =>
	href === AGENT_HOME ? path === href : path === href || path.startsWith(`${href}/`);
