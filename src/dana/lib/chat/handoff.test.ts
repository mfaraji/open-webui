import { describe, expect, it } from 'vitest';
import type { Delegation } from '$dana/lib/apis/dana';
import { canSendToDana, linkedSource, scopeFiles, scopeMessages } from './handoff';

const history = {
	currentId: 'a2',
	messages: {
		u1: {
			id: 'u1',
			role: 'user',
			parentId: null,
			content: 'hi',
			files: [{ type: 'file', id: 'f1', name: 'a.pdf' }]
		},
		a1: {
			id: 'a1',
			role: 'assistant',
			parentId: 'u1',
			model: 'gemini',
			done: true,
			content: 'hello'
		},
		u2: {
			id: 'u2',
			role: 'user',
			parentId: 'a1',
			content: 'more',
			files: [
				{ type: 'file', id: 'f1', name: 'a.pdf' },
				{ type: 'file', id: 'f2' },
				{ type: 'image', id: 'i1', name: 'x.png' },
				{ type: 'file', id: 'https://x/y' }
			]
		},
		a2: { id: 'a2', role: 'assistant', parentId: 'u2', model: 'gemini', done: true, content: 'ok' },
		other: {
			id: 'other',
			role: 'assistant',
			parentId: 'u2',
			model: 'gemini',
			done: true,
			files: [{ type: 'file', id: 'f9', name: 'z' }]
		}
	}
};

describe('scopeMessages and scopeFiles', () => {
	it('reply scope is the reply and the prompt before it', () => {
		expect(scopeMessages(history, 'a2', 'reply').map((m) => m.id)).toEqual(['u2', 'a2']);
		expect(scopeFiles(history, 'a2', 'reply')).toEqual([
			{ id: 'f1', name: 'a.pdf' },
			{ id: 'f2', name: 'f2' }
		]);
	});

	it('conversation scope walks the branch only, once per file', () => {
		expect(scopeMessages(history, 'a2', 'conversation').map((m) => m.id)).toEqual([
			'u1',
			'a1',
			'u2',
			'a2'
		]);
		expect(scopeFiles(history, 'a2', 'conversation').map((f) => f.id)).toEqual(['f1', 'f2']);
		expect(scopeFiles(history, 'a1', 'reply').map((f) => f.id)).toEqual(['f1']);
	});

	it('copes with a missing anchor and a loop', () => {
		expect(scopeMessages(history, 'nope', 'conversation')).toEqual([]);
		const loop = { messages: { a: { id: 'a', parentId: 'b' }, b: { id: 'b', parentId: 'a' } } };
		expect(scopeMessages(loop, 'a', 'conversation')).toHaveLength(2);
	});
});

describe('canSendToDana', () => {
	const base = {
		chatId: 'c1',
		saved: true,
		temporary: false,
		models: [{ id: 'gemini' }, { id: 'dana' }],
		history,
		messageId: 'a2'
	};

	it('is offered for a saved chat with the dana model', () => {
		expect(canSendToDana(base)).toBe(true);
	});

	it('is hidden for temporary or unsaved chats, read-only views and a missing model', () => {
		expect(canSendToDana({ ...base, temporary: true })).toBe(false);
		expect(canSendToDana({ ...base, saved: false })).toBe(false);
		expect(canSendToDana({ ...base, chatId: '' })).toBe(false);
		expect(canSendToDana({ ...base, readOnly: true })).toBe(false);
		expect(canSendToDana({ ...base, models: [{ id: 'gemini' }] })).toBe(false);
	});

	it('is hidden on Dana’s own replies, Dana chats and unfinished replies', () => {
		const own = {
			...history,
			messages: { ...history.messages, a2: { ...history.messages.a2, model: 'dana' } }
		};
		expect(canSendToDana({ ...base, history: own })).toBe(false);
		expect(canSendToDana({ ...base, linked: true })).toBe(false);
		const running = {
			...history,
			messages: { ...history.messages, a2: { ...history.messages.a2, done: false } }
		};
		expect(canSendToDana({ ...base, history: running })).toBe(false);
	});
});

describe('linkedSource', () => {
	const delegation = {
		dana_chat_id: 'c1',
		source_chat_id: 's1',
		source_title: 'Trip'
	} as Delegation;

	it('prefers chat meta, then the delegation, then the first message', () => {
		expect(
			linkedSource('c1', [], null, { dana: { source_chat_id: 'm', source_title: 'M' } })
		).toEqual({
			chatId: 'm',
			title: 'M'
		});
		expect(linkedSource('c1', [delegation])).toEqual({ chatId: 's1', title: 'Trip' });
		expect(linkedSource('c9', [delegation])).toBeNull();
		const linked = {
			messages: {
				u: {
					id: 'u',
					role: 'user',
					parentId: null,
					content: 'go\n\n<dana-context source="T" chat="s2">\nx\n</dana-context>'
				}
			}
		};
		expect(linkedSource('c1', [], linked)).toEqual({ chatId: 's2', title: 'T' });
	});
});
