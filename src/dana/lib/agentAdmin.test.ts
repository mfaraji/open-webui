import { describe, expect, it } from 'vitest';

import { sameSelection, selectableIds } from './agentAdmin';

const candidates = [
	{ id: 'a', name: 'A', compatible: true },
	{ id: 'b', name: 'B', compatible: false },
	{ id: 'c', name: 'C', compatible: true }
];

describe('selectableIds', () => {
	it('keeps allowed ids that are compatible candidates', () => {
		expect(selectableIds(candidates, ['a', 'b', 'gone'])).toEqual(['a']);
		expect(selectableIds(candidates, [])).toEqual([]);
	});
});

describe('sameSelection', () => {
	it('ignores order', () => {
		expect(sameSelection(['a', 'c'], ['c', 'a'])).toBe(true);
		expect(sameSelection(['a'], ['a', 'c'])).toBe(false);
		expect(sameSelection([], [])).toBe(true);
	});
});
