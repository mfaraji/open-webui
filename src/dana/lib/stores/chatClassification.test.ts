import { afterEach, describe, expect, it, vi } from 'vitest';
import { get } from 'svelte/store';

vi.mock('$dana/lib/apis/dana', () => ({
	getChatExperience: vi.fn(async (_token: string, id: string) =>
		id.startsWith('agent') ? 'agent' : 'chat'
	)
}));

import { getChatExperience } from '$dana/lib/apis/dana';
import {
	classifyChat,
	knownExperiences,
	resetClassification
} from '$dana/lib/stores/chatClassification';

describe('classifyChat', () => {
	afterEach(() => {
		resetClassification();
		vi.mocked(getChatExperience).mockClear();
	});

	it('asks the server once per chat and remembers the answer', async () => {
		const [a, b] = await Promise.all([classifyChat('agent-1', 't'), classifyChat('agent-1', 't')]);
		expect(a).toBe('agent');
		expect(b).toBe('agent');
		expect(await classifyChat('regular', 't')).toBe('chat');
		expect(await classifyChat('agent-1', 't')).toBe('agent');
		expect(getChatExperience).toHaveBeenCalledTimes(2);
		expect(get(knownExperiences)).toEqual({ 'agent-1': 'agent', regular: 'chat' });
	});

	it('does not ask about temporary chats or nothing', async () => {
		expect(await classifyChat('local:abc', 't')).toBeNull();
		expect(await classifyChat(null, 't')).toBeNull();
		expect(getChatExperience).not.toHaveBeenCalled();
	});

	it('records a failed answer as null, so navigation falls back instead of waiting', async () => {
		vi.mocked(getChatExperience).mockRejectedValueOnce(new Error('offline'));
		expect(await classifyChat('agent-2', 't')).toBeNull();
		expect(get(knownExperiences)['agent-2']).toBeNull();
	});

	it('asks again after a failed answer when asked explicitly', async () => {
		vi.mocked(getChatExperience).mockRejectedValueOnce(new Error('offline'));
		await classifyChat('agent-3', 't');
		vi.mocked(getChatExperience).mockResolvedValueOnce('agent');
		expect(await classifyChat('agent-3', 't')).toBe('agent');
	});
});
