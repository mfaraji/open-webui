/** The agent's pages, in the order the sidebar group and the phone assistant menu list them. */
export const agentPages = [
	{ href: '/agent/work', label: 'Ongoing work', icon: 'calendar' },
	{ href: '/agent/memory', label: 'Memory', icon: 'memory' },
	{ href: '/tasks', label: 'Tasks', icon: 'tasks' },
	{ href: '/agent/settings', label: 'Settings', icon: 'sliders' }
] as const;
