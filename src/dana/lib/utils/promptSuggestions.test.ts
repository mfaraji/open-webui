import { describe, expect, it } from 'vitest';
import { pickSuggestions, PHONE_SUGGESTION_LIMIT } from './promptSuggestions';

const six = ['a', 'b', 'c', 'd', 'e', 'f'];

describe('pickSuggestions', () => {
	it('keeps the list as is without a limit', () => {
		expect(pickSuggestions(six)).toEqual(six);
		expect(pickSuggestions(six, null)).toEqual(six);
	});
	it('takes the first N in order on phones', () => {
		expect(pickSuggestions(six, PHONE_SUGGESTION_LIMIT)).toEqual(['a', 'b']);
	});
	it('handles short, empty and odd input', () => {
		expect(pickSuggestions(['a'], 2)).toEqual(['a']);
		expect(pickSuggestions(null, 2)).toEqual([]);
		expect(pickSuggestions(six, 0)).toEqual([]);
		expect(pickSuggestions(six, -3)).toEqual([]);
		expect(pickSuggestions(six, 2.9)).toEqual(['a', 'b']);
	});
	it('does not change its input', () => {
		const input = [...six];
		pickSuggestions(input, 2);
		expect(input).toEqual(six);
	});
});
