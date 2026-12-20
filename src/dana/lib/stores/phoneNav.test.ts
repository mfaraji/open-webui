import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { get } from 'svelte/store';

import {
	LAST_AGENT_KEY,
	LAST_CHAT_KEY,
	activePhoneTab,
	agentEntryTarget,
	agentTabTarget,
	chatTabTarget,
	experienceOfPath,
	isChatDestination,
	isTextEntry,
	lastAgentDestination,
	lastRegularChat,
	settledExperience,
	showsPhoneTabBar
} from '$dana/lib/stores/phoneNav';

describe('showsPhoneTabBar', () => {
	it('shows on chats, the agent pages and Tasks', () => {
		for (const path of [
			'/',
			'/c/abc',
			'/agent',
			'/agent/work',
			'/agent/settings',
			'/tasks',
			'/tasks/1'
		])
			expect(showsPhoneTabBar(path), path).toBe(true);
	});

	it('hides elsewhere', () => {
		for (const path of [
			'/c/',
			'/notes',
			'/workspace',
			'/admin/users',
			'/agentic',
			'/tasksx',
			'/calendar'
		])
			expect(showsPhoneTabBar(path), path).toBe(false);
		expect(showsPhoneTabBar(undefined)).toBe(false);
	});
});

describe('activePhoneTab', () => {
	it('marks the agent for its pages and Tasks', () => {
		expect(activePhoneTab('/tasks')).toBe('agent');
		expect(activePhoneTab('/agent/work')).toBe('agent');
		expect(activePhoneTab('/agent')).toBe('agent');
	});

	it('decides a chat by whether it is Dana’s', () => {
		expect(activePhoneTab('/c/a', { isDana: true })).toBe('agent');
		expect(activePhoneTab('/c/a', { isDana: false })).toBe('chat');
		expect(activePhoneTab('/c/p', { primaryChatId: 'p' })).toBe('agent');
		expect(activePhoneTab('/c/q', { primaryChatId: 'p' })).toBe('chat');
	});

	it('marks Chat on the new-chat page and anything else', () => {
		expect(activePhoneTab('/')).toBe('chat');
		expect(activePhoneTab('/notes')).toBe('chat');
		expect(activePhoneTab(undefined)).toBe('chat');
	});
});

describe('experienceOfPath', () => {
	const channels = new Set(['fit']);

	it('knows the agent’s pages, main conversation and channels without asking', () => {
		for (const path of ['/agent', '/agent/work', '/agent/memory', '/tasks', '/tasks/1'])
			expect(experienceOfPath(path), path).toBe('agent');
		expect(experienceOfPath('/c/p', { primaryChatId: 'p' })).toBe('agent');
		expect(experienceOfPath('/c/fit', { channelChatIds: channels })).toBe('agent');
	});

	it('knows Chat’s new-chat page and its own pages', () => {
		for (const path of [
			'/',
			'/notes',
			'/notes/1',
			'/workspace/models',
			'/automations',
			'/calendar'
		])
			expect(experienceOfPath(path), path).toBe('chat');
	});

	it('takes the server’s word for any other conversation, and is unsure until then', () => {
		expect(experienceOfPath('/c/x')).toBeNull();
		expect(experienceOfPath('/c/x', { known: { x: 'agent' } })).toBe('agent');
		expect(experienceOfPath('/c/x', { known: { x: 'chat' } })).toBe('chat');
		// The server's answer wins over a guess from the chat's contents.
		expect(activePhoneTab('/c/x', { isDana: true, known: { x: 'chat' } })).toBe('chat');
		expect(activePhoneTab('/c/x', { isDana: false, known: { x: 'agent' } })).toBe('agent');
	});

	it('belongs to neither for settings and admin pages', () => {
		for (const path of ['/admin/users', '/settings', '/agentic', '/tasksx', '/c/'])
			expect(experienceOfPath(path), path).toBeNull();
	});
});

describe('agentTabTarget', () => {
	it('returns to the last agent place while it is still the agent’s', () => {
		expect(agentTabTarget('/agent/memory')).toBe('/agent/memory');
		expect(agentTabTarget('/tasks')).toBe('/tasks');
		expect(agentTabTarget('/c/fit', { channelChatIds: new Set(['fit']) })).toBe('/c/fit');
		expect(agentTabTarget('/c/x', { known: { x: 'agent' } })).toBe('/c/x');
	});

	it('falls back to the main conversation otherwise', () => {
		expect(agentTabTarget(null)).toBeNull();
		// A channel that was deleted, or a chat not known to be the agent's.
		expect(agentTabTarget('/c/gone', { channelChatIds: new Set() })).toBeNull();
		expect(agentTabTarget('/c/x', { known: { x: 'chat' } })).toBeNull();
		expect(agentTabTarget('/notes')).toBeNull();
	});
});

describe('isChatDestination', () => {
	it('accepts conversations, the new-chat page and Chat’s pages only', () => {
		for (const path of ['/', '/c/abc', '/notes', '/workspace/models', '/automations'])
			expect(isChatDestination(path), path).toBe(true);
		for (const path of ['/agent/work', '/tasks', '/admin', '', null, undefined])
			expect(isChatDestination(path), String(path)).toBe(false);
	});
});

describe('chatTabTarget', () => {
	it('returns to the last chat from the agent tab', () => {
		expect(chatTabTarget('agent', '/c/abc')).toBe('/c/abc');
	});

	it('falls back to the new-chat page', () => {
		expect(chatTabTarget('agent', null)).toBe('/');
		expect(chatTabTarget('agent', '/agent/work')).toBe('/');
	});

	it('returns to one of Chat’s pages too', () => {
		expect(chatTabTarget('agent', '/notes/1')).toBe('/notes/1');
	});

	it('starts a new chat when Chat is already showing', () => {
		expect(chatTabTarget('chat', '/c/abc')).toBe('/');
	});
});

describe('isTextEntry', () => {
	const el = (props: Record<string, unknown>) => props as unknown as Element;

	it('is true for text fields, textareas and editable content', () => {
		expect(isTextEntry(el({ tagName: 'TEXTAREA', getAttribute: () => null }))).toBe(true);
		expect(isTextEntry(el({ tagName: 'INPUT', type: 'text', getAttribute: () => null }))).toBe(
			true
		);
		expect(isTextEntry(el({ tagName: 'INPUT', type: 'search', getAttribute: () => null }))).toBe(
			true
		);
		expect(
			isTextEntry(el({ tagName: 'DIV', isContentEditable: true, getAttribute: () => null }))
		).toBe(true);
		expect(isTextEntry(el({ tagName: 'DIV', getAttribute: () => 'true' }))).toBe(true);
	});

	it('is false for buttons, checkboxes and plain elements', () => {
		expect(isTextEntry(el({ tagName: 'BUTTON', getAttribute: () => null }))).toBe(false);
		expect(isTextEntry(el({ tagName: 'INPUT', type: 'checkbox', getAttribute: () => null }))).toBe(
			false
		);
		expect(isTextEntry(el({ tagName: 'DIV', getAttribute: () => null }))).toBe(false);
		expect(isTextEntry(null)).toBe(false);
	});
});

describe('lastRegularChat', () => {
	let data: Record<string, string>;
	beforeEach(() => {
		data = {};
		vi.stubGlobal('sessionStorage', {
			getItem: (key: string) => data[key] ?? null,
			setItem: (key: string, value: string) => {
				data[key] = value;
			},
			removeItem: (key: string) => {
				delete data[key];
			}
		});
	});
	afterEach(() => {
		lastRegularChat.set(null);
		lastAgentDestination.set(null);
		vi.unstubAllGlobals();
	});

	it('remembers the agent’s last place separately', () => {
		lastRegularChat.set('/c/abc');
		lastAgentDestination.set('/agent/memory');
		expect(data[LAST_CHAT_KEY]).toBe('/c/abc');
		expect(data[LAST_AGENT_KEY]).toBe('/agent/memory');
		expect(get(lastRegularChat)).toBe('/c/abc');
		expect(get(lastAgentDestination)).toBe('/agent/memory');
	});

	it('is saved for the tab session and cleared with null', () => {
		lastRegularChat.set('/c/abc');
		expect(data[LAST_CHAT_KEY]).toBe('/c/abc');
		expect(get(lastRegularChat)).toBe('/c/abc');
		lastRegularChat.set(null);
		expect(data[LAST_CHAT_KEY]).toBeUndefined();
	});
});

describe('settledExperience', () => {
	const loaded = { settled: true, available: true };
	const options = {
		primaryChatId: 'main',
		channelChatIds: new Set(['chan']),
		known: {} as Record<string, 'chat' | 'agent' | null | undefined>
	};

	it("shows Chat's own pages at once, before anything has loaded", () => {
		expect(settledExperience('/', options, { settled: false, available: false })).toBe('chat');
		expect(settledExperience('/notes', options, { settled: false, available: false })).toBe('chat');
	});

	it('waits for the agent before deciding agent pages and conversations', () => {
		expect(settledExperience('/tasks', options, { settled: false, available: false })).toBeNull();
		expect(settledExperience('/c/main', options, { settled: false, available: false })).toBeNull();
		expect(settledExperience('/c/other', options, { settled: false, available: false })).toBeNull();
	});

	it('is Chat everywhere for a person without an agent', () => {
		expect(settledExperience('/c/main', options, { settled: true, available: false })).toBe('chat');
		expect(settledExperience('/tasks', options, { settled: true, available: false })).toBe('chat');
	});

	it('knows the main conversation and channels before they load', () => {
		expect(settledExperience('/c/main', options, loaded)).toBe('agent');
		expect(settledExperience('/c/chan', options, loaded)).toBe('agent');
	});

	it('waits for the server to classify any other conversation', () => {
		expect(settledExperience('/c/x', options, loaded)).toBeNull();
		expect(settledExperience('/c/x', { ...options, known: { x: 'agent' } }, loaded)).toBe('agent');
		expect(settledExperience('/c/x', { ...options, known: { x: 'chat' } }, loaded)).toBe('chat');
	});

	it("falls back to the chat's look when classifying failed", () => {
		expect(
			settledExperience('/c/x', { ...options, known: { x: null }, isDana: true }, loaded)
		).toBe('agent');
		expect(
			settledExperience('/c/x', { ...options, known: { x: null }, isDana: false }, loaded)
		).toBe('chat');
	});

	it('never waits for temporary chats', () => {
		expect(settledExperience('/c/local:abc', options, loaded)).toBe('chat');
	});
});

describe('agentEntryTarget', () => {
	it('lands on Overview when the assistant has not been used this session', () => {
		expect(agentEntryTarget(null)).toBe('/agent');
		expect(agentEntryTarget(undefined)).toBe('/agent');
	});

	it('returns to where the assistant was left', () => {
		expect(agentEntryTarget('/agent/attention')).toBe('/agent/attention');
		expect(agentEntryTarget('/tasks')).toBe('/tasks');
		expect(agentEntryTarget('/c/main', { primaryChatId: 'main' })).toBe('/c/main');
	});

	it('does not return to a conversation that is no longer known to be the assistant’s', () => {
		expect(agentEntryTarget('/c/other', { primaryChatId: 'main' })).toBe('/agent');
	});
});
