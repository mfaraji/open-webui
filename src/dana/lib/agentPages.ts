/** The agent's pages, in the order the agent's sidebar lists them (after its conversations). */
export const agentPages = [
	{ href: '/agent/work', label: 'Ongoing work', icon: 'calendar' },
	{ href: '/tasks', label: 'Tasks', icon: 'tasks' },
	{ href: '/agent/memory', label: 'Memory', icon: 'memory' },
	{ href: '/agent/settings', label: 'Settings', icon: 'sliders' }
] as const;
