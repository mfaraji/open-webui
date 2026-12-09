import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { get } from 'svelte/store';

import type { DanaAgent } from '$dana/lib/apis/dana';
import {
	SIDEBAR_TAB_KEY,
	danaAgent,
	danaAgentName,
	displayAgentName,
	isDanaChat,
	readSidebarTab,
	sidebarTab,
	tabAfterKey,
	tabForRoute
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

describe('tabForRoute', () => {
	it('puts Tasks and the agent pages on the agent tab', () => {
		expect(tabForRoute('/tasks')).toBe('agent');
		expect(tabForRoute('/agent')).toBe('agent');
		expect(tabForRoute('/agent/settings')).toBe('agent');
	});

	it('decides a chat by whether it is Dana’s', () => {
		expect(tabForRoute('/c/abc', { isDana: true })).toBe('agent');
		expect(tabForRoute('/c/abc', { isDana: false })).toBe('chat');
		expect(tabForRoute('/c/abc')).toBe('chat');
	});

	it('says nothing about other pages, so the saved choice stays', () => {
		expect(tabForRoute('/')).toBeNull();
		expect(tabForRoute('/notes')).toBeNull();
		expect(tabForRoute('/workspace/models')).toBeNull();
		expect(tabForRoute('/agentic')).toBeNull();
		expect(tabForRoute('/tasksx')).toBeNull();
		expect(tabForRoute('/c/')).toBeNull();
		expect(tabForRoute(undefined)).toBeNull();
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

describe('sidebar tab preference', () => {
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

	it('defaults to chat', () => {
		expect(readSidebarTab()).toBe('chat');
	});

	it('is saved under dana-sidebar-tab and read back', () => {
		sidebarTab.set('agent');
		expect(SIDEBAR_TAB_KEY).toBe('dana-sidebar-tab');
		expect(data['dana-sidebar-tab']).toBe('agent');
		expect(get(sidebarTab)).toBe('agent');
		expect(readSidebarTab()).toBe('agent');
		sidebarTab.set('chat');
		expect(readSidebarTab()).toBe('chat');
	});

	it('ignores a stored value it does not know', () => {
		data['dana-sidebar-tab'] = 'bogus';
		expect(readSidebarTab()).toBe('chat');
	});
});

describe('tabAfterKey', () => {
	it('moves with the arrow keys in left-to-right text', () => {
		expect(tabAfterKey('chat', 'ArrowRight', false)).toBe('agent');
		expect(tabAfterKey('agent', 'ArrowLeft', false)).toBe('chat');
		expect(tabAfterKey('agent', 'ArrowRight', false)).toBe('agent');
	});

	it('mirrors the arrows in right-to-left text', () => {
		expect(tabAfterKey('chat', 'ArrowLeft', true)).toBe('agent');
		expect(tabAfterKey('agent', 'ArrowRight', true)).toBe('chat');
		expect(tabAfterKey('chat', 'ArrowRight', true)).toBe('chat');
	});

	it('jumps with Home and End and ignores other keys', () => {
		expect(tabAfterKey('agent', 'Home', true)).toBe('chat');
		expect(tabAfterKey('chat', 'End', false)).toBe('agent');
		expect(tabAfterKey('chat', 'Enter', false)).toBeNull();
	});
});
