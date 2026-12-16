/**
 * When Dana asks someone to turn on phone notifications.
 *
 * - Welcome: once, the first time the installed app opens (the only moment an iPhone can say yes, and the
 *   moment someone has just shown they want Dana around). Never in a browser tab.
 * - Reply: under a reply that has run for a while, as a safety net for anyone who said "Later". At most
 *   twice, two weeks apart.
 *
 * The phone's own permission prompt only ever opens from a tap on one of these cards.
 */
import { writable } from 'svelte/store';
import type { PushStatus } from '$dana/lib/push';

export const WELCOME_KEY = 'dana-push-welcome-done';
export const REPLY_ASK_KEY = 'dana-push-reply-asks';
export const REPLY_ASK_AFTER_MS = 10_000;
export const REPLY_ASK_GAP_MS = 14 * 24 * 60 * 60 * 1000;
export const REPLY_ASK_MAX = 2;

export type ReplyAskRecord = { count: number; last: number };

/** True while the welcome card is on screen, so the reply card waits its turn. */
export const welcomeOpen = writable(false);

type StorageLike = Pick<Storage, 'getItem' | 'setItem'>;

export const readReplyAsks = (storage: StorageLike): ReplyAskRecord => {
	try {
		const value = JSON.parse(storage.getItem(REPLY_ASK_KEY) ?? 'null');
		if (value && Number.isFinite(value.count) && Number.isFinite(value.last)) {
			return { count: value.count, last: value.last };
		}
	} catch {
		// A damaged record counts as never asked.
	}
	return { count: 0, last: 0 };
};

/** Count one showing of the reply card. */
export const recordReplyAsk = (storage: StorageLike, now: number): ReplyAskRecord => {
	const next = { count: readReplyAsks(storage).count + 1, last: now };
	storage.setItem(REPLY_ASK_KEY, JSON.stringify(next));
	return next;
};

/** Whether the welcome card should open: installed app, first time, and notifications still off. */
export const shouldWelcome = (status: PushStatus, installed: boolean, done: boolean): boolean =>
	installed && !done && status === 'off';

/** Statuses where asking can lead somewhere: turn it on here, or add Dana to the Home Screen first. */
export type ReplyAskKind = 'enable' | 'home-screen';

/** What the reply card should offer, or null when it should stay hidden. */
export const replyAskKind = (
	status: PushStatus,
	record: ReplyAskRecord,
	now: number,
	elapsedMs: number
): ReplyAskKind | null => {
	if (elapsedMs < REPLY_ASK_AFTER_MS) return null;
	if (record.count >= REPLY_ASK_MAX || now - record.last < REPLY_ASK_GAP_MS) return null;
	if (status === 'off') return 'enable';
	if (status === 'ios-needs-home-screen') return 'home-screen';
	return null;
};

/** The installed app (Android or iPhone Home Screen), not a browser tab. */
export const isInstalledApp = (): boolean =>
	typeof window !== 'undefined' &&
	((typeof window.matchMedia === 'function' &&
		window.matchMedia('(display-mode: standalone)').matches) ||
		(window.navigator as Navigator & { standalone?: boolean }).standalone === true);
