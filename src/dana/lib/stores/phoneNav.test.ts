import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { get } from 'svelte/store';

import {
	LAST_CHAT_KEY,
	activePhoneTab,
	chatTabTarget,
	isTextEntry,
	lastRegularChat,
	showsPhoneTabBar
} from '$dana/lib/stores/phoneNav';

describe('showsPhoneTabBar', () => {
	it('shows on chats, the agent pages and Tasks', () => {
		for (const path of ['/', '/c/abc', '/agent', '/agent/work', '/agent/settings', '/tasks', '/tasks/1'])
			expect(showsPhoneTabBar(path), path).toBe(true);
	});

	it('hides elsewhere', () => {
		for (const path of ['/c/', '/notes', '/workspace', '/admin/users', '/agentic', '/tasksx', '/calendar'])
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

describe('chatTabTarget', () => {
	it('returns to the last chat from the agent tab', () => {
		expect(chatTabTarget('agent', '/c/abc')).toBe('/c/abc');
	});

	it('falls back to the new-chat page', () => {
		expect(chatTabTarget('agent', null)).toBe('/');
		expect(chatTabTarget('agent', '/agent/work')).toBe('/');
	});

	it('starts a new chat when Chat is already showing', () => {
		expect(chatTabTarget('chat', '/c/abc')).toBe('/');
	});
});

describe('isTextEntry', () => {
	const el = (props: Record<string, unknown>) => props as unknown as Element;

	it('is true for text fields, textareas and editable content', () => {
		expect(isTextEntry(el({ tagName: 'TEXTAREA', getAttribute: () => null }))).toBe(true);
		expect(isTextEntry(el({ tagName: 'INPUT', type: 'text', getAttribute: () => null }))).toBe(true);
		expect(isTextEntry(el({ tagName: 'INPUT', type: 'search', getAttribute: () => null }))).toBe(true);
		expect(isTextEntry(el({ tagName: 'DIV', isContentEditable: true, getAttribute: () => null }))).toBe(true);
		expect(isTextEntry(el({ tagName: 'DIV', getAttribute: () => 'true' }))).toBe(true);
	});

	it('is false for buttons, checkboxes and plain elements', () => {
		expect(isTextEntry(el({ tagName: 'BUTTON', getAttribute: () => null }))).toBe(false);
		expect(isTextEntry(el({ tagName: 'INPUT', type: 'checkbox', getAttribute: () => null }))).toBe(false);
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
		vi.unstubAllGlobals();
	});

	it('is saved for the tab session and cleared with null', () => {
		lastRegularChat.set('/c/abc');
		expect(data[LAST_CHAT_KEY]).toBe('/c/abc');
		expect(get(lastRegularChat)).toBe('/c/abc');
		lastRegularChat.set(null);
		expect(data[LAST_CHAT_KEY]).toBeUndefined();
	});
});
