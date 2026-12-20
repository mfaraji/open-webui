import { afterEach, describe, expect, it } from 'vitest';
import { get } from 'svelte/store';

import {
	composerPrefill,
	prefillComposer,
	takeComposerPrefill,
	takeComposerRequest
} from '$dana/lib/stores/composerPrefill';

afterEach(() => composerPrefill.set(null));

describe('composer prefill', () => {
	it('hands the text to the chat it was asked for, once', () => {
		prefillComposer('p1', 'Change "Digest": ');
		expect(takeComposerPrefill('p1')).toBe('Change "Digest": ');
		expect(takeComposerPrefill('p1')).toBeNull();
		expect(get(composerPrefill)).toBeNull();
	});

	it('keeps the text for another chat untouched', () => {
		prefillComposer('p1', 'x');
		expect(takeComposerPrefill('other')).toBeNull();
		expect(takeComposerPrefill('')).toBeNull();
		expect(takeComposerPrefill(null)).toBeNull();
		expect(takeComposerPrefill('p1')).toBe('x');
	});

	it('says whether the text is to be sent, and only when asked', () => {
		prefillComposer('p1', 'Plan my week');
		expect(takeComposerRequest('p1')).toEqual({ text: 'Plan my week', send: false });
		prefillComposer('p1', 'Plan my week', true);
		expect(takeComposerRequest('p1')).toEqual({ text: 'Plan my week', send: true });
		expect(takeComposerRequest('p1')).toBeNull();
	});
});
