import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

/**
 * Reads the real tokens out of tokens.css and the generated ds-tokens.css so the palette has
 * one source of truth, resolves `var()` references, then checks WCAG contrast for the
 * text/background pairs the UI relies on.
 */
const read = (name: string) => readFileSync(new URL(`./${name}`, import.meta.url), 'utf8');
const css = `${read('ds-tokens.css')}\n${read('tokens.css')}`;

const declarations = (selector: string) => {
	const out: Record<string, string> = {};
	let from = 0;
	for (;;) {
		const start = css.indexOf(`\n${selector} {`, from);
		if (start === -1) break;
		const end = css.indexOf('\n}', start + 1);
		for (const m of css
			.slice(start, end)
			.matchAll(/--([a-z0-9-]+):\s*([^;]+?)\s*(?:!important)?;/g)) {
			out[m[1]] = m[2];
		}
		from = end;
	}
	return out;
};

const resolveAll = (vars: Record<string, string>) => {
	const resolve = (value: string, depth = 0): string => {
		const ref = value.match(/^var\(--([a-z0-9-]+)\)$/);
		if (!ref) return value;
		if (depth > 8 || !(ref[1] in vars)) throw new Error(`Cannot resolve ${value}`);
		return resolve(vars[ref[1]], depth + 1);
	};
	return Object.fromEntries(
		Object.entries(vars)
			.filter(([key]) => key.startsWith('dana-'))
			.map(([key, value]) => [key.slice(5), resolve(value)])
	) as Record<string, string>;
};

const tokens = (...selectors: string[]) =>
	resolveAll(Object.assign({}, ...selectors.map((selector) => declarations(selector))));

const expand = (hex: string) =>
	hex.length === 4 ? `#${[...hex.slice(1)].map((c) => c + c).join('')}` : hex;

const luminance = (hex: string) => {
	const [r, g, b] = [1, 3, 5]
		.map((i) => parseInt(expand(hex).slice(i, i + 2), 16) / 255)
		.map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
	return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};

export const contrast = (a: string, b: string) => {
	const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
	return (hi + 0.05) / (lo + 0.05);
};

const themes = {
	light: tokens(':root'),
	dark: tokens(':root', '.dark'),
	oled: tokens(':root', '.dark', ".dark[data-theme='oled']")
};

describe.each(Object.entries(themes))('%s theme contrast', (_name, t) => {
	it('defines the spec palette tokens', () => {
		for (const key of [
			'canvas',
			'surface',
			'text',
			'muted',
			'primary',
			'on-primary',
			'focus',
			'accent',
			'accent-soft',
			'on-accent'
		]) {
			expect(t[key], key).toBeTruthy();
		}
	});

	it.each([
		['text', 'canvas'],
		['text', 'surface'],
		['text', 'elevated'],
		['muted', 'canvas'],
		['muted', 'surface'],
		['primary', 'canvas'],
		['primary', 'surface'],
		['on-primary', 'primary'],
		['text', 'selected'],
		['text', 'sidebar'],
		['muted', 'sidebar'],
		['accent', 'canvas'],
		['accent', 'surface'],
		['accent', 'sidebar'],
		['accent', 'selected'],
		['accent', 'accent-soft'],
		['on-accent', 'accent'],
		['danger', 'surface'],
		['warning', 'surface']
	])('%s on %s meets 4.5:1', (fg, bg) => {
		expect(contrast(t[fg], t[bg]), `${fg} ${t[fg]} on ${bg} ${t[bg]}`).toBeGreaterThanOrEqual(4.5);
	});

	it('gives the composer outline 3:1 against the canvas and the surface', () => {
		expect(contrast(t.outline, t.canvas)).toBeGreaterThanOrEqual(3);
		expect(contrast(t.outline, t.surface)).toBeGreaterThanOrEqual(3);
	});

	it('keeps the focus ring and borders perceivable (3:1 for focus)', () => {
		expect(contrast(t.focus, t.canvas)).toBeGreaterThanOrEqual(3);
		expect(contrast(t.focus, t.surface)).toBeGreaterThanOrEqual(3);
	});
});

it('uses the design system light palette', () => {
	expect(themes.light).toMatchObject({
		canvas: '#ffffff',
		sidebar: '#f7f7f8',
		elevated: '#f4f4f5',
		border: '#e4e4e7',
		text: '#18181b',
		muted: '#71717a',
		primary: '#0d0d0d',
		'on-primary': '#ffffff',
		accent: '#5b468c',
		focus: '#5b468c'
	});
});

it('uses a lighter brand purple on the dark themes, and the same one on OLED', () => {
	expect(themes.dark.accent).toBe('#b7a6e0');
	expect(themes.oled.accent).toBe(themes.dark.accent);
	expect(themes.dark.focus).toBe(themes.dark.accent);
});

it('registers JetBrains Mono as the code face next to Inter and Vazirmatn', () => {
	const type = JSON.parse(read('../design/tokens.json')).type;
	expect(type.fonts.map((font: { family: string }) => font.family)).toEqual(
		expect.arrayContaining(['Inter', 'Vazirmatn', 'JetBrains Mono'])
	);
	expect(type.families.mono.startsWith('"JetBrains Mono"')).toBe(true);
	expect(read('base.css')).toContain("font-family: 'JetBrains Mono'");
});
