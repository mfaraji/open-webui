import { afterEach, describe, expect, it } from 'vitest';
import { get } from 'svelte/store';

import { composerPrefill, prefillComposer, takeComposerPrefill } from '$dana/lib/stores/composerPrefill';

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
});
