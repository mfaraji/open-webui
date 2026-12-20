import { describe, expect, it } from 'vitest';

import type { CallEffects } from '$dana/lib/apis/dana';
import { describeCall, reachesOthers, sharedFields } from '$dana/lib/callEffects';

const t = (key: string, options?: Record<string, unknown>) =>
	Object.entries(options ?? {}).reduce(
		(text, [name, value]) => text.replace(`{{${name}}}`, String(value)),
		key
	);

const mail = (over: Partial<CallEffects> = {}): CallEffects => ({
	kind: 'message',
	verb: 'send',
	recipients: ['a@example.com', 'b@example.com'],
	fields: ['subject', 'body'],
	preview: 'Hi',
	editable: ['subject', 'body'],
	...over
});

describe('describeCall', () => {
	it('says what happens, to whom and what is in it', () => {
		expect(describeCall(mail(), 'Gmail', t)).toEqual({
			what: 'Sends a message through Gmail',
			who: 'a@example.com, b@example.com',
			shared: 'Subject, Message text'
		});
	});

	it('does not invent a recipient when the request names none', () => {
		expect(describeCall(mail({ recipients: [] }), 'Gmail', t)?.who).toBe(
			'The request does not name who receives it'
		);
	});

	it('says a draft reaches nobody', () => {
		const draft = describeCall(mail({ verb: 'draft', recipients: [] }), 'Gmail', t);
		expect(draft?.what).toBe('Saves a draft in Gmail; nothing is sent');
		expect(draft?.who).toBe('Nobody: it is only saved as a draft');
	});

	it('describes calendar changes and their guests', () => {
		const event: CallEffects = {
			kind: 'calendar',
			verb: 'create',
			recipients: [],
			fields: ['title'],
			preview: '',
			editable: ['title']
		};
		expect(describeCall(event, 'Google Calendar', t)).toEqual({
			what: 'Adds an event in Google Calendar',
			who: 'No guests are listed',
			shared: 'Title'
		});
	});

	it('has nothing to say for a call the server did not recognise', () => {
		expect(describeCall(null, 'Apex', t)).toBeNull();
		expect(describeCall(undefined, 'Apex', t)).toBeNull();
	});
});

describe('sharedFields and reachesOthers', () => {
	it('lists each kind of content once', () => {
		expect(sharedFields(['body', 'text', 'attachments', 'weird'], t)).toEqual([
			'Message text',
			'Attachments'
		]);
	});

	it('knows when something leaves for other people', () => {
		expect(reachesOthers(mail())).toBe(true);
		expect(reachesOthers(mail({ verb: 'draft', recipients: [] }))).toBe(false);
		expect(reachesOthers(null)).toBe(false);
	});
});
