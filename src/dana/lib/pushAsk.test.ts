import { describe, expect, it } from 'vitest';

import {
	readReplyAsks,
	recordReplyAsk,
	replyAskKind,
	REPLY_ASK_AFTER_MS,
	REPLY_ASK_GAP_MS,
	REPLY_ASK_KEY,
	shouldWelcome
} from '$dana/lib/pushAsk';

const memory = (initial: Record<string, string> = {}) => {
	const data = { ...initial };
	return {
		data,
		getItem: (key: string) => data[key] ?? null,
		setItem: (key: string, value: string) => {
			data[key] = value;
		}
	};
};

const NEVER = { count: 0, last: 0 };
const NOW = 1_800_000_000_000;

describe('shouldWelcome', () => {
	it('asks once, in the installed app, while notifications are off', () => {
		expect(shouldWelcome('off', true, false)).toBe(true);
		expect(shouldWelcome('off', false, false)).toBe(false); // browser tab
		expect(shouldWelcome('off', true, true)).toBe(false); // already asked
		expect(shouldWelcome('on', true, false)).toBe(false);
		expect(shouldWelcome('blocked', true, false)).toBe(false);
		expect(shouldWelcome('unsupported', true, false)).toBe(false);
	});
});

describe('replyAskKind', () => {
	it('waits until the reply has run a while', () => {
		expect(replyAskKind('off', NEVER, NOW, REPLY_ASK_AFTER_MS - 1)).toBeNull();
		expect(replyAskKind('off', NEVER, NOW, REPLY_ASK_AFTER_MS)).toBe('enable');
	});

	it('points an iPhone browser tab at the Home Screen, and stays quiet when nothing would help', () => {
		expect(replyAskKind('ios-needs-home-screen', NEVER, NOW, 60_000)).toBe('home-screen');
		for (const status of ['on', 'blocked', 'unsupported', 'disabled-by-server'] as const) {
			expect(replyAskKind(status, NEVER, NOW, 60_000)).toBeNull();
		}
	});

	it('asks at most twice, two weeks apart', () => {
		expect(
			replyAskKind('off', { count: 1, last: NOW - REPLY_ASK_GAP_MS + 1 }, NOW, 60_000)
		).toBeNull();
		expect(replyAskKind('off', { count: 1, last: NOW - REPLY_ASK_GAP_MS }, NOW, 60_000)).toBe(
			'enable'
		);
		expect(replyAskKind('off', { count: 2, last: 0 }, NOW, 60_000)).toBeNull();
	});
});

describe('reply ask record', () => {
	it('counts each showing and survives damaged storage', () => {
		const storage = memory({ [REPLY_ASK_KEY]: '{broken' });
		expect(readReplyAsks(storage)).toEqual(NEVER);
		recordReplyAsk(storage, NOW);
		expect(recordReplyAsk(storage, NOW + 5)).toEqual({ count: 2, last: NOW + 5 });
		expect(readReplyAsks(storage)).toEqual({ count: 2, last: NOW + 5 });
	});
});
