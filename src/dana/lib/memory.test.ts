import { describe, expect, it } from 'vitest';
import {
	countByVisibility,
	filterAfterKey,
	filterMemories,
	groupByVisibility,
	memorySource,
	otherVisibility,
	visibilityOf
} from './memory';

const rows = [
	{ id: '1', content: 'Likes green tea', path: 'prefs/drinks', visibility: 'shared' },
	{ id: '2', content: 'Wife’s birthday is in Mehr', path: '', visibility: 'agent_only' },
	{ id: '3', content: 'Works at Acme', meta: { dana_visibility: 'agent_only' } },
	{ id: '4', content: 'دوست دارد چای سبز بخورد' }
];

describe('visibilityOf', () => {
	it('reads the Dana row field', () => {
		expect(visibilityOf({ visibility: 'agent_only' })).toBe('agent_only');
		expect(visibilityOf({ visibility: 'shared' })).toBe('shared');
	});
	it('reads upstream meta', () => {
		expect(visibilityOf({ meta: { dana_visibility: 'agent_only' } })).toBe('agent_only');
	});
	it('prefers the row field over meta', () => {
		expect(visibilityOf({ visibility: 'shared', meta: { dana_visibility: 'agent_only' } })).toBe('shared');
	});
	it('treats missing or unknown values as shared', () => {
		expect(visibilityOf({})).toBe('shared');
		expect(visibilityOf({ meta: null })).toBe('shared');
		expect(visibilityOf({ visibility: 'private' })).toBe('shared');
		expect(visibilityOf(null)).toBe('shared');
		expect(visibilityOf(undefined)).toBe('shared');
	});
});

describe('filterMemories', () => {
	it('returns every row for all and an empty query', () => {
		expect(filterMemories(rows, 'all', '')).toHaveLength(4);
		expect(filterMemories(rows, 'all', '   ')).toHaveLength(4);
	});
	it('filters by visibility, counting missing as shared', () => {
		expect(filterMemories(rows, 'shared', '').map((r) => r.id)).toEqual(['1', '4']);
		expect(filterMemories(rows, 'agent_only', '').map((r) => r.id)).toEqual(['2', '3']);
	});
	it('matches content and path, case-insensitively and trimmed', () => {
		expect(filterMemories(rows, 'all', '  GREEN ').map((r) => r.id)).toEqual(['1']);
		expect(filterMemories(rows, 'all', 'PREFS/').map((r) => r.id)).toEqual(['1']);
		expect(filterMemories(rows, 'all', 'چای').map((r) => r.id)).toEqual(['4']);
	});
	it('combines visibility and query', () => {
		expect(filterMemories(rows, 'agent_only', 'acme').map((r) => r.id)).toEqual(['3']);
		expect(filterMemories(rows, 'shared', 'acme')).toEqual([]);
	});
	it('does not mutate the input', () => {
		const copy = [...rows];
		filterMemories(rows, 'shared', 'x');
		expect(rows).toEqual(copy);
	});
});

describe('countByVisibility', () => {
	it('counts each visibility and the total', () => {
		expect(countByVisibility(rows)).toEqual({ all: 4, shared: 2, agent_only: 2 });
		expect(countByVisibility([])).toEqual({ all: 0, shared: 0, agent_only: 0 });
	});
});

describe('otherVisibility', () => {
	it('flips', () => {
		expect(otherVisibility('shared')).toBe('agent_only');
		expect(otherVisibility('agent_only')).toBe('shared');
	});
});

describe('filterAfterKey', () => {
	it('follows the reading direction', () => {
		expect(filterAfterKey('all', 'ArrowRight', false)).toBe('shared');
		expect(filterAfterKey('all', 'ArrowLeft', true)).toBe('shared');
		expect(filterAfterKey('shared', 'ArrowRight', true)).toBe('all');
		expect(filterAfterKey('agent_only', 'ArrowRight', false)).toBe('agent_only');
	});
	it('supports Home and End and ignores other keys', () => {
		expect(filterAfterKey('shared', 'Home', true)).toBe('all');
		expect(filterAfterKey('shared', 'End', false)).toBe('agent_only');
		expect(filterAfterKey('shared', 'Enter', false)).toBeNull();
	});
});

describe('memorySource', () => {
	it('names where a memory came from and says nothing for unknown ones', () => {
		expect(memorySource('manual')).toBe('manual');
		expect(memorySource('tool')).toBe('conversation');
		expect(memorySource('background_review')).toBe('noticed');
		expect(memorySource(null)).toBeNull();
		expect(memorySource('something-else')).toBeNull();
	});
});

describe('groupByVisibility', () => {
	it('separates shared from assistant-only, shared first, skipping empty groups', () => {
		const groups = groupByVisibility(rows, 'all');
		expect(groups.map((group) => group.id)).toEqual(['shared', 'agent_only']);
		expect(groups[0].rows.map((row) => row.id)).toEqual(['1', '4']);
		expect(groups[1].rows.map((row) => row.id)).toEqual(['2', '3']);
		expect(groupByVisibility(rows.filter((row) => row.id === '1'), 'all').map((group) => group.id)).toEqual(['shared']);
	});
	it('shows one scope alone while it is filtered', () => {
		expect(groupByVisibility(rows, 'agent_only').map((group) => group.id)).toEqual(['agent_only']);
		expect(groupByVisibility(rows, 'shared').map((group) => group.id)).toEqual(['shared']);
	});
});
