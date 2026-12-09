import { describe, expect, it } from 'vitest';
import { withChatMemory } from './chatMemory';

describe('withChatMemory', () => {
	it('records a chat and keeps the others', () => {
		expect(withChatMemory({ a: true }, 'b', true)).toEqual({ a: true, b: true });
		expect(withChatMemory({ a: true }, 'a', false)).toEqual({ a: false });
	});
	it('returns the same object when nothing changes', () => {
		const state = { a: true, b: false };
		expect(withChatMemory(state, 'a', true)).toBe(state);
		expect(withChatMemory(state, 'b', false)).toBe(state);
	});
	it('records memory on for an unknown chat', () => {
		expect(withChatMemory({}, 'a', false)).toEqual({ a: false });
	});
});
