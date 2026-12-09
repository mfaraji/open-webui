import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { get } from 'svelte/store';

import type { DanaAgent } from '$dana/lib/apis/dana';
import {
	AGENT_GROUP_KEY,
	agentGroupOpen,
	danaAgent,
	danaAgentName,
	displayAgentName,
	isAgentRoute,
	isDanaChat,
	readAgentGroupOpen
} from '$dana/lib/stores/agent';

const t = (key: string) => (key === 'Dana' ? 'دانا' : key);

describe('displayAgentName', () => {
	it('uses the trimmed name, else the translated Dana', () => {
		expect(displayAgentName({ name: '  Sara ' }, t)).toBe('Sara');
		expect(displayAgentName({ name: '' }, t)).toBe('دانا');
		expect(displayAgentName({ name: '   ' }, t)).toBe('دانا');
		expect(displayAgentName({ name: null }, t)).toBe('دانا');
		expect(displayAgentName(null, t)).toBe('دانا');
		expect(displayAgentName(undefined, (key) => key)).toBe('Dana');
	});
});

describe('danaAgentName', () => {
	afterEach(() => danaAgent.set(null));

	it('is the trimmed name while the agent is available', () => {
		expect(get(danaAgentName)).toBeNull();
		danaAgent.set({ available: true, name: ' Sara ' } as DanaAgent);
		expect(get(danaAgentName)).toBe('Sara');
		danaAgent.set({ available: true, name: '  ' } as DanaAgent);
		expect(get(danaAgentName)).toBeNull();
		danaAgent.set({ available: false, name: 'Sara' } as DanaAgent);
		expect(get(danaAgentName)).toBeNull();
	});
});

describe('isAgentRoute', () => {
	it('is true for Tasks and the agent pages', () => {
		expect(isAgentRoute('/tasks')).toBe(true);
		expect(isAgentRoute('/agent')).toBe(true);
		expect(isAgentRoute('/agent/work')).toBe(true);
		expect(isAgentRoute('/agent/settings')).toBe(true);
	});

	it('is false for chats and other pages', () => {
		expect(isAgentRoute('/')).toBe(false);
		expect(isAgentRoute('/c/abc')).toBe(false);
		expect(isAgentRoute('/agentic')).toBe(false);
		expect(isAgentRoute('/tasksx')).toBe(false);
		expect(isAgentRoute(undefined)).toBe(false);
	});
});

describe('isDanaChat', () => {
	it('recognises the primary conversation by id', () => {
		expect(isDanaChat({ id: 'p1' }, 'p1')).toBe(true);
		expect(isDanaChat({ id: 'p2' }, 'p1')).toBe(false);
		expect(isDanaChat({ id: 'p2' }, null)).toBe(false);
	});

	it('recognises a chat made by a hand-off from its meta', () => {
		expect(isDanaChat({ id: 'x', meta: { dana: { source_chat_id: 's' } } }, null)).toBe(true);
		expect(isDanaChat({ id: 'x', chat: { meta: { dana: {} } } }, null)).toBe(true);
		expect(isDanaChat({ id: 'x', meta: {} }, 'p1')).toBe(false);
	});

	it('falls back to the context block of the first message', () => {
		const history = {
			messages: {
				m1: {
					role: 'user',
					parentId: null,
					content: 'Do it\n\n<dana-context source="T" chat="c1">\nhi\n</dana-context>'
				}
			}
		};
		expect(isDanaChat({ id: 'x' }, null, history)).toBe(true);
		expect(
			isDanaChat({ id: 'x' }, null, { messages: { m1: { role: 'user', content: 'plain' } } })
		).toBe(false);
	});

	it('is false without a chat', () => {
		expect(isDanaChat(null, 'p1')).toBe(false);
		expect(isDanaChat(undefined, null)).toBe(false);
	});
});

describe('agent group preference', () => {
	let data: Record<string, string>;

	beforeEach(() => {
		data = {};
		vi.stubGlobal('localStorage', {
			getItem: (key: string) => data[key] ?? null,
			setItem: (key: string, value: string) => {
				data[key] = value;
			}
		});
	});
	afterEach(() => {
		vi.unstubAllGlobals();
	});

	it('is open by default', () => {
		expect(readAgentGroupOpen()).toBe(true);
	});

	it('is saved under dana-agent-group and read back', () => {
		agentGroupOpen.set(false);
		expect(AGENT_GROUP_KEY).toBe('dana-agent-group');
		expect(data['dana-agent-group']).toBe('false');
		expect(get(agentGroupOpen)).toBe(false);
		expect(readAgentGroupOpen()).toBe(false);
		agentGroupOpen.set(true);
		expect(readAgentGroupOpen()).toBe(true);
	});

	it('treats a value it does not know as open', () => {
		data['dana-agent-group'] = 'bogus';
		expect(readAgentGroupOpen()).toBe(true);
	});
});
