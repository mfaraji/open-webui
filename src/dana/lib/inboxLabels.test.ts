import { describe, expect, it } from 'vitest';

import { DANA_INBOX_LABELS, danaInboxKey, danaInboxParams } from '$dana/lib/inboxLabels';

describe('danaInboxKey', () => {
	it('keeps the event type, except a finished proposal with failures', () => {
		expect(danaInboxKey({ event_type: 'dana.approval_needed' })).toBe('dana.approval_needed');
		expect(danaInboxKey({ event_type: 'dana.actions_done', data: { done: 2, failed: 0 } })).toBe(
			'dana.actions_done'
		);
		expect(danaInboxKey({ event_type: 'dana.actions_done', data: { done: 2, failed: 1 } })).toBe(
			'dana.actions_done_failed'
		);
		// A change whose outcome is not confirmed is said first: "Done" is never the whole story then.
		expect(
			danaInboxKey({ event_type: 'dana.actions_done', data: { done: 2, failed: 1, unverified: 1 } })
		).toBe('dana.actions_done_unverified');
		expect(danaInboxKey({ event_type: 'calendar.alert', data: { failed: 3 } })).toBe(
			'calendar.alert'
		);
	});

	it('maps every key it can return to a label', () => {
		for (const key of [
			'dana.approval_needed',
			'dana.actions_done',
			'dana.actions_done_failed',
			'dana.actions_done_unverified'
		]) {
			expect(DANA_INBOX_LABELS[key]).toBeTruthy();
		}
	});
});

describe('danaInboxParams', () => {
	it('fills the title and counts', () => {
		expect(
			danaInboxParams(
				{ event_type: 'dana.actions_done', data: { title: 'Follow-ups', done: 3, failed: 1 } },
				'en-US'
			)
		).toMatchObject({ title: 'Follow-ups', done: '3', failed: '1' });
		expect(
			danaInboxParams(
				{ event_type: 'dana.approval_needed', data: { title: 'T', count: 4 } },
				'en-US'
			)
		).toMatchObject({ count: 4, n: '4' });
	});

	it('uses Persian digits in Persian and falls back to the chat title', () => {
		const params = danaInboxParams(
			{ event_type: 'dana.approval_needed', title: 'Chat title', data: { count: 12 } },
			'fa-IR'
		);
		expect(params.n).toBe('۱۲');
		expect(params.count).toBe(12);
		expect(params.title).toBe('Chat title');
	});

	it('ignores other event types and bad numbers', () => {
		expect(danaInboxParams({ event_type: 'comment.created', data: { count: 3 } })).toEqual({});
		expect(
			danaInboxParams({ event_type: 'dana.actions_done', data: { done: 'x', failed: -2 } }, 'en-US')
		).toMatchObject({ done: '0', failed: '0' });
	});
});
