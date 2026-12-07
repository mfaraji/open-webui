import { describe, expect, it } from 'vitest';

import { isFenceClosed, isGenUILang, stripGenUIFences } from '../fence';
import { evaluateWhen, interpolate, resolvePointer, resolveProp } from '../protocol/bindings';
import { catalog } from '../protocol/catalog';
import { formatValue } from '../protocol/format';
import { GenUIParseError, parseSpecText, repairClosers } from '../protocol/parse';
import { DEFAULT_POLICY, normalizePolicy } from '../protocol/policy';
import { projectSpec } from '../protocol/projection';
import { collectToolResults, lookupTool } from '../protocol/refs';
import type { GenUIPolicy, JsonValue } from '../protocol/types';
import { validateSpec } from '../protocol/validate';
import weather from './fixtures/weather.json';

const policy = (overrides: Partial<GenUIPolicy> = {}): GenUIPolicy => ({ ...DEFAULT_POLICY, ...overrides });
const validate = (raw: unknown, active = policy()) => validateSpec(raw as JsonValue, active);
const errors = (raw: unknown, active = policy()) =>
	validate(raw, active).issues.filter((issue) => issue.severity === 'error');

describe('catalog', () => {
	it('only uses known prop types and keeps limits positive', () => {
		const known = new Set([
			'text', 'markdown', 'string', 'number', 'boolean', 'enum', 'tone', 'format', 'icon', 'url',
			'image', 'key', 'id', 'cols', 'date', 'nodes', 'list', 'strings', 'values', 'rows',
			'options', 'events', 'json', 'when', 'a11y', 'tool', 'args'
		]);
		const walk = (props: Record<string, { type: string; fields?: Record<string, unknown> }>) => {
			for (const def of Object.values(props)) {
				expect(known.has(def.type)).toBe(true);
				if (def.fields) walk(def.fields as Record<string, { type: string }>);
			}
		};
		for (const component of Object.values(catalog.components)) walk(component.props);
		for (const action of Object.values(catalog.actions)) walk(action.props);
		for (const value of Object.values(catalog.limits)) expect(value).toBeGreaterThan(0);
	});
});

describe('fences', () => {
	it('recognises the genui language', () => {
		expect(isGenUILang('genui')).toBe(true);
		expect(isGenUILang('GenUI extra')).toBe(true);
		expect(isGenUILang('json')).toBe(false);
		expect(isGenUILang(undefined)).toBe(false);
	});

	it('detects a closed fence only after the closing marker streams in', () => {
		expect(isFenceClosed('```genui\n{"v":1')).toBe(false);
		expect(isFenceClosed('```genui\n{"v":1}\n``')).toBe(false);
		expect(isFenceClosed('```genui\n{"v":1}\n```')).toBe(true);
		expect(isFenceClosed('````genui\n{}\n```')).toBe(false);
		expect(isFenceClosed('~~~genui\n{}\n~~~\n')).toBe(true);
	});

	it('strips genui blocks from text', () => {
		const text = 'Lead\n```genui\n{"v":1}\n```\nAfter';
		expect(stripGenUIFences(text, '[ui]')).toBe('Lead\n[ui]\nAfter');
		expect(stripGenUIFences('```genui\n{"v":1')).toBe('');
	});
});

describe('parse', () => {
	it('parses JSON into fresh objects', () => {
		expect(parseSpecText(' {"v":1,"root":{"type":"text","value":"x"}} ', 1000)).toEqual({
			v: 1,
			root: { type: 'text', value: 'x' }
		});
	});

	it('rejects invalid JSON, oversized input and prototype keys', () => {
		expect(() => parseSpecText('{"v":1,', 1000)).toThrow(GenUIParseError);
		expect(() => parseSpecText(`{"t":"${'x'.repeat(200)}"}`, 100)).toThrow(/exceeds/);
		expect(() => parseSpecText('{"__proto__":{"polluted":true}}', 1000)).toThrow(/Forbidden/);
		expect(() => parseSpecText('{"a":{"constructor":{}}}', 1000)).toThrow(/Forbidden/);
		expect(({} as Record<string, unknown>).polluted).toBeUndefined();
	});
});

describe('validate', () => {
	it('accepts a composed dashboard without errors', () => {
		const result = validate(weather);
		expect(result.ok).toBe(true);
		expect(result.issues.filter((issue) => issue.severity === 'error')).toEqual([]);
		expect(result.degraded).toBe(0);
		expect(result.spec?.root.type).toBe('card');
	});

	it('requires a supported protocol version', () => {
		expect(validate({ root: { type: 'text', value: 'x' } }).ok).toBe(false);
		expect(validate({ v: 2, root: { type: 'text', value: 'x' } }).ok).toBe(false);
	});

	it('accepts a top-level node as its own root', () => {
		const result = validate({ v: 1, type: 'metric', label: 'A', value: 1 });
		expect(result.spec?.root).toEqual({ type: 'metric', label: 'A', value: 1 });
	});

	it('degrades unknown components to their children or text', () => {
		const result = validate({
			v: 1,
			root: {
				type: 'stack',
				children: [
					{ type: 'weather-widget', children: [{ type: 'text', value: 'kept' }] },
					{ type: 'sparkle', title: 'Fallback title' },
					{ type: 'mystery' }
				]
			}
		});
		expect(result.spec?.root.children).toEqual([
			{ type: 'stack', children: [{ type: 'text', value: 'kept' }] },
			{ type: 'text', value: 'Fallback title' }
		]);
		expect(result.degraded).toBe(3);
	});

	it('degrades a node with a missing required prop', () => {
		const result = validate({ v: 1, root: { type: 'stack', children: [{ type: 'metric', label: 'Only label' }] } });
		expect(result.spec?.root.children).toEqual([{ type: 'text', value: 'Only label' }]);
	});

	it('honours disabled components and forms', () => {
		const restricted = policy({ components: ['stack', 'text'] });
		const result = validate({ v: 1, root: { type: 'stack', children: [{ type: 'chart', kind: 'bar', series: [] }] } }, restricted);
		expect(result.spec?.root.children).toEqual([]);
		const noForms = policy({ actions: { ...DEFAULT_POLICY.actions, forms: false } });
		expect(validate({ v: 1, root: { type: 'form', children: [{ type: 'text', value: 'x' }] } }, noForms).spec?.root.type).toBe('stack');
	});

	it('enforces node, depth and size limits', () => {
		const many = { v: 1, root: { type: 'stack', children: Array.from({ length: 400 }, () => ({ type: 'divider' })) } };
		const result = validate(many);
		expect(result.spec?.root.children?.length).toBe(catalog.limits.maxNodes - 1);
		expect(errors(many).some((issue) => issue.message.includes('nodes'))).toBe(true);

		let deep: Record<string, unknown> = { type: 'text', value: 'leaf' };
		for (let i = 0; i < 20; i++) deep = { type: 'stack', children: [deep] };
		expect(errors({ v: 1, root: deep }).some((issue) => issue.message.includes('Nesting'))).toBe(true);

		const long = validate({ v: 1, root: { type: 'text', value: 'x'.repeat(5000) } });
		expect((long.spec?.root.value as string).length).toBe(catalog.limits.maxString);
	});

	it('only allows https URLs and safe data images', () => {
		const link = (url: string) => validate({ v: 1, root: { type: 'link', text: 'x', url } }).spec?.root;
		expect(link('https://example.com/a')?.type).toBe('link');
		expect(link('javascript:alert(1)')?.type).toBe('text');
		expect(link('http://example.com')?.type).toBe('text');
		expect(link('https://user:pass@example.com')?.type).toBe('text');
		const image = (src: string) => validate({ v: 1, root: { type: 'image', src } }).spec;
		expect(image('data:image/png;base64,iVBORw0KGgo=')?.root.type).toBe('image');
		expect(image('data:image/svg+xml;base64,PHN2Zz4=')).toBeNull();
	});

	it('keeps only events that reference registered, allowed actions', () => {
		const spec = {
			v: 1,
			actions: { go: { type: 'prompt', text: 'Hi' }, open: { type: 'link', url: 'https://example.com' } },
			root: { type: 'button', label: 'Go', on: { click: 'go', hover: 'go' } }
		};
		expect(validate(spec).spec?.root.on).toEqual({ click: 'go' });
		const noPrompts = policy({ actions: { ...DEFAULT_POLICY.actions, prompt: 'off' } });
		const restricted = validate(spec, noPrompts).spec!;
		expect(Object.keys(restricted.actions)).toEqual(['open']);
		expect(restricted.root.on).toEqual({});
	});

	it('validates bindings, conditions and enums', () => {
		const result = validate({
			v: 1,
			root: {
				type: 'metric',
				label: { $state: 'name' },
				value: { $tool: 'get_weather', path: '/now/temp' },
				tone: 'neon',
				when: { $state: 'show' }
			}
		});
		expect(result.spec?.root).toMatchObject({
			label: { $state: 'name' },
			value: { $tool: 'get_weather', path: '/now/temp' },
			when: { $state: 'show' }
		});
		expect(result.spec?.root.tone).toBeUndefined();
		expect(errors({ v: 1, root: { type: 'text', value: { $state: 'bad key!' } } }).length).toBeGreaterThan(0);
		expect(errors({ v: 1, root: { type: 'text', value: { $tool: 'x', extra: 1 } } }).length).toBeGreaterThan(0);
	});

	it('validates tab panels recursively', () => {
		const result = validate({
			v: 1,
			root: {
				type: 'tabs',
				tabs: [
					{ label: 'A', children: [{ type: 'text', value: 'a' }, { type: 'nope' }] },
					{ label: 'B' }
				]
			}
		});
		expect(result.spec?.root.tabs).toEqual([
			{ label: 'A', children: [{ type: 'text', value: 'a' }] },
			{ label: 'B', children: [] }
		]);
	});

	it('coerces chart values and table rows', () => {
		const result = validate({
			v: 1,
			root: {
				type: 'stack',
				children: [
					{ type: 'chart', kind: 'line', series: [{ data: [1, '2', 'x', null, [1, 2]] }] },
					{ type: 'table', columns: [{ label: 'A' }], rows: [[1, { nested: true }], { a: 'obj' }] }
				]
			}
		});
		const [chart, table] = result.spec!.root.children!;
		expect((chart.series as { data: unknown }[])[0].data).toEqual([1, 2, null, null, [1, 2]]);
		expect(table.rows).toEqual([[1, '{"nested":true}'], ['obj']]);
	});
});

describe('bindings', () => {
	const ctx = (state: Record<string, JsonValue> = {}) => ({
		state,
		data: { list: [1, 2, 3], nested: { 'a/b': 'slash' } },
		tools: collectToolResults([
			{ type: 'function_call', call_id: 'c1', name: 'weather_get_forecast' },
			{ type: 'function_call_output', call_id: 'c1', output: [{ type: 'input_text', text: '{"now":{"temp":21,"tone":"x"}}' }] }
		]),
		policy: DEFAULT_POLICY
	});

	it('resolves JSON pointers safely', () => {
		expect(resolvePointer({ a: [10, 20] }, '/a/1')).toBe(20);
		expect(resolvePointer({ a: [10, 20] }, '/a/-')).toBe(20);
		expect(resolvePointer({ 'a/b': 1 }, '/a~1b')).toBe(1);
		expect(resolvePointer({}, '/__proto__')).toBeUndefined();
		expect(resolvePointer({}, '/constructor')).toBeUndefined();
	});

	it('interpolates only plain state keys', () => {
		expect(interpolate('Book {{date}} for {{ guests }}', { date: '2026-12-01', guests: 2 })).toBe('Book 2026-12-01 for 2');
		expect(interpolate('{{missing}}{{a.b}}', {})).toBe('{{a.b}}');
	});

	it('evaluates bounded conditions', () => {
		expect(evaluateWhen({ $state: 'v', eq: 'a' }, { v: 'a' })).toBe(true);
		expect(evaluateWhen({ $state: 'v', neq: 'a' }, { v: 'a' })).toBe(false);
		expect(evaluateWhen({ $state: 'v', in: ['x', 'y'] }, { v: 'y' })).toBe(true);
		expect(evaluateWhen({ $state: 'v', not: true }, { v: '' })).toBe(true);
	});

	it('resolves state, data and tool bindings and re-sanitises the result', () => {
		const text = catalog.components.text.props.value;
		const tone = catalog.components.text.props.tone;
		const values = catalog.components.chart.props.series.fields!.data;
		expect(resolveProp({ $state: 'x' }, text, ctx({ x: 'hi' }))).toBe('hi');
		expect(resolveProp({ $data: '/list' }, values, ctx())).toEqual([1, 2, 3]);
		// $expr names resolve against state first, then data (switching datasets by a state value).
		expect(resolveProp({ $expr: 'unit == 1 ? list : nested' }, values, ctx({ unit: 1 }))).toEqual([1, 2, 3]);
		expect(resolveProp({ $expr: 'list' }, values, ctx({ list: [9] }))).toEqual([9]);
		expect(resolveProp({ $tool: 'get_forecast', path: '/now/temp' }, text, ctx())).toBe(21);
		// Tool data cannot inject invalid enum values or further bindings.
		expect(resolveProp({ $tool: 'get_forecast', path: '/now/tone' }, tone, ctx())).toBeUndefined();
		expect(resolveProp({ $state: 'b' }, text, ctx({ b: { $state: 'x' } }))).toBeUndefined();
		expect(resolveProp('Hello {{name}}', text, ctx({ name: 'Sara' }))).toBe('Hello Sara');
	});

	it('looks tools up by exact name, then by MCP suffix, newest first', () => {
		const results = [
			{ name: 'srv_search', callId: '1', value: 'first' },
			{ name: 'srv_search', callId: '2', value: 'second' }
		];
		expect(lookupTool(results, 'search')).toBe('second');
		expect(lookupTool(results, 'search', 0)).toBe('first');
		expect(lookupTool(results, 'other')).toBeUndefined();
	});
});

describe('projection', () => {
	it('produces a readable text version of a dashboard', () => {
		const spec = validate(weather).spec!;
		const text = projectSpec(spec, { state: spec.state, data: spec.data, tools: [], policy: DEFAULT_POLICY });
		expect(text).toContain('**Tehran weather today**');
		expect(text).toContain('- Now: 19 °C (+3° vs yesterday)');
		expect(text).toContain('- Humidity: 42%');
		expect(text).toContain('09: 14');
		expect(text).toContain('[Source](https://example.org/weather/tehran)');
		// Hidden (when) branches are left out.
		expect(text).not.toContain('Rain chance');
	});
});

describe('policy and formatting', () => {
	it('normalises untrusted policy payloads and never raises limits', () => {
		const normalized = normalizePolicy({
			enabled: false,
			components: ['chart', 'bogus'],
			limits: { maxNodes: 99999, maxDepth: 4 },
			actions: { prompt: 'shout', link: 'allow' },
			resources: { images: 'off', domains: [' Example.COM ', 5] }
		});
		expect(normalized.enabled).toBe(false);
		expect(normalized.components).toEqual(['chart']);
		expect(normalized.limits.maxNodes).toBe(catalog.limits.maxNodes);
		expect(normalized.limits.maxDepth).toBe(4);
		expect(normalized.actions.prompt).toBe('fill');
		expect(normalized.actions.link).toBe('allow');
		expect(normalized.resources).toEqual({ images: 'off', domains: ['example.com'] });
		expect(normalizePolicy(null)).toBe(DEFAULT_POLICY);
	});

	it('formats values for the locale', () => {
		expect(formatValue(0.42, 'percent', 'en-US')).toBe('42%');
		expect(formatValue(42, 'percent', 'en-US')).toBe('42%');
		expect(formatValue(1234.5, 'currency', 'en-US', 'eur')).toBe('€1,234.50');
		expect(formatValue(1500000, 'compact', 'en-US')).toBe('1.5M');
		expect(formatValue(3725, 'duration', 'en-US')).toBe('1 hr 2 min');
		expect(formatValue(12, undefined, 'fa-IR')).toBe('۱۲');
		expect(formatValue(null)).toBe('—');
	});
});

describe('message text', () => {
	it('detects genui fences and turns them into readable text for copying', async () => {
		const { genuiToText } = await import('../text');
		const { hasGenUIFence } = await import('../fence');
		const message = [
			'Lead sentence.',
			'```genui',
			JSON.stringify({ v: 1, root: { type: 'metric', label: 'High', value: { $tool: 'forecast', path: '/high' }, unit: '°C' } }),
			'```',
			'```genui',
			'{"v":1,',
			'```',
			'Tail.'
		].join('\n');
		const output = [
			{ type: 'function_call', call_id: 'a', name: 'weather_forecast' },
			{ type: 'function_call_output', call_id: 'a', output: [{ type: 'input_text', text: '{"high":31}' }] }
		];
		expect(hasGenUIFence(message)).toBe(true);
		expect(hasGenUIFence('```json\n{}\n```')).toBe(false);
		expect(genuiToText(message, output)).toBe('Lead sentence.\n- High: 31 °C\n\nTail.');
	});
});

describe('lenient recovery of common model slips', () => {
	it('repairs misnested closing brackets at the end of a block', () => {
		const good = '{"v":1,"root":{"type":"stack","children":[{"type":"text","value":"a"}]}}';
		expect(parseSpecText('{"v":1,"root":{"type":"stack","children":[{"type":"text","value":"a"}]}]}', 65536)).toEqual(JSON.parse(good));
		expect(parseSpecText('{"v":1,"root":{"type":"stack","children":[{"type":"text","value":"a"}]}', 65536)).toEqual(JSON.parse(good));
		expect(() => parseSpecText('{"v":1,"root":{"type":"stack","children":[{"type":"text","value":"a"},', 65536)).toThrow(GenUIParseError);
		expect(repairClosers('{"a":"}]"')).toBeNull();
		expect(repairClosers('{"a":{"b":1}]')).toBe('{"a":{"b":1}}');
		expect(repairClosers('{"a":1}')).toBeNull();
		expect(() => parseSpecText('{"v":1,"root":{"type":"text","value":"unterminated', 65536)).toThrow(GenUIParseError);
	});

	it('maps physical alignment words and trims component types', () => {
		const result = validateSpec(
			{ v: 1, root: { type: ' table', columns: [{ label: 'A', align: 'right' }, { label: 'B', align: 'left' }], rows: [[1, 2]] } } as JsonValue,
			DEFAULT_POLICY
		);
		expect(result.issues.filter((issue) => issue.severity === 'error')).toEqual([]);
		expect(result.spec!.root.type).toBe('table');
		expect((result.spec!.root.columns as { align: string }[]).map((c) => c.align)).toEqual(['end', 'start']);
	});
});
