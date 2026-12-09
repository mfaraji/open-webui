import { describe, expect, it } from 'vitest';

import type { AgentChat } from '$dana/lib/apis/dana';
import { mergeAgentChats, statusTone } from './agentChats';

const chat = (id: string, updated_at: number): AgentChat => ({
	id,
	title: id,
	updated_at,
	delegation_id: null,
	status: null,
	source_chat_id: null,
	source_title: null
});

describe('mergeAgentChats', () => {
	it('puts fresh chats first, keeps older ones and never lists a chat twice', () => {
		const merged = mergeAgentChats(
			[chat('a', 30), chat('b', 20)],
			[chat('b', 10), chat('c', 5)]
		);
		expect(merged.map((item) => item.id)).toEqual(['a', 'b', 'c']);
		expect(merged[1].updated_at).toBe(20);
	});

	it('orders newest first', () => {
		expect(mergeAgentChats([chat('old', 1)], [chat('new', 9)]).map((item) => item.id)).toEqual([
			'new',
			'old'
		]);
	});
});

describe('statusTone', () => {
	it('groups hand-off states and has none for a plain chat', () => {
		expect(statusTone('queued')).toBe('working');
		expect(statusTone('running')).toBe('working');
		expect(statusTone('needs_approval')).toBe('approval');
		expect(statusTone('done')).toBe('done');
		expect(statusTone('failed')).toBe('failed');
		expect(statusTone(null)).toBeNull();
	});
});
