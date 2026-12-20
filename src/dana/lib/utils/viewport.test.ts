import { describe, expect, it } from 'vitest';
import { keyboardInset, KEYBOARD_MIN_INSET } from './viewport';

describe('keyboardInset', () => {
	it('is 0 without a visual viewport or with bad numbers', () => {
		expect(keyboardInset(800, null)).toBe(0);
		expect(keyboardInset(NaN, { height: 500 })).toBe(0);
		expect(keyboardInset(800, { height: NaN })).toBe(0);
	});
	it('is 0 when the page resized with the keyboard (both heights shrank)', () => {
		expect(keyboardInset(520, { height: 520 })).toBe(0);
	});
	it('ignores address-bar sized differences', () => {
		expect(keyboardInset(800, { height: 800 - (KEYBOARD_MIN_INSET - 1) })).toBe(0);
	});
	it('is the height the keyboard covers', () => {
		expect(keyboardInset(800, { height: 500 })).toBe(300);
		expect(keyboardInset(800, { height: 500, offsetTop: 0 })).toBe(300);
	});
	it('is 0 while pinch-zoomed', () => {
		expect(keyboardInset(800, { height: 400, scale: 2 })).toBe(0);
	});
	it('does not count the part the page has scrolled up by', () => {
		expect(keyboardInset(800, { height: 500, offsetTop: 100 })).toBe(200);
	});
});
