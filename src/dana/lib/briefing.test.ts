import { describe, expect, it } from 'vitest';

import { DEFAULT_POLICY } from '$lib/genui/protocol/policy';
import { researchUrls, toolResults, verifiedSource } from '$lib/genui/protocol/sources';

import { genuiBodies, mayHaveBrief, readBriefing } from './briefing';
import { researchGroupLabel, researchKind } from './researchTrace';

const ARTICLE = 'https://www.aljazeera.com/news/2026/12/16/un-peacekeepers-killed-in-south-syria';
const output = [
	{ type: 'function_call', call_id: 'c1', name: 'mcp-web_web_search', status: 'completed' },
	{
		type: 'function_call_output',
		call_id: 'c1',
		output: [
			{
				type: 'input_text',
				text: JSON.stringify({ results: [{ title: 'UN peacekeepers killed', url: `${ARTICLE}?ref=rss` }] })
			}
		]
	}
];

const fence = (spec: object) => `Intro.\n\n\`\`\`genui\n${JSON.stringify(spec)}\n\`\`\`\n\nMore text.`;
const spec = (brief: object) => ({
	v: 1,
	title: 'ایران و خاورمیانه در یک نگاه',
	brief,
	root: { type: 'text', value: 'details' }
});

describe('briefing detection', () => {
	it('only considers messages with a genui fence and a brief', () => {
		expect(mayHaveBrief(fence(spec({ items: [] })))).toBe(true);
		expect(mayHaveBrief('"brief": in prose without a view')).toBe(false);
		expect(mayHaveBrief(fence({ v: 1, root: { type: 'text', value: 'x' } }))).toBe(false);
		expect(mayHaveBrief(undefined)).toBe(false);
	});

	it('reads closed fences only', () => {
		expect(genuiBodies(fence({ v: 1 }))).toEqual(['{"v":1}']);
		expect(genuiBodies('```genui\n{"v":1}')).toEqual([]);
	});
});

describe('readBriefing', () => {
	const known = researchUrls(toolResults(output));

	it('keeps up to five items and links only researched sources', () => {
		const items = Array.from({ length: 7 }, (_, i) => ({
			headline: `H${i}`,
			why: `W${i}`,
			source: i === 0 ? ARTICLE : i === 1 ? 'https://bbc.com/made-up-story' : undefined
		}));
		const briefing = readBriefing(fence(spec({ updated: 'به‌روزرسانی: ۲۵ آذر', items })), DEFAULT_POLICY, known)!;
		expect(briefing.title).toBe('ایران و خاورمیانه در یک نگاه');
		expect(briefing.updated).toBe('۲۵ آذر');
		expect(briefing.items).toHaveLength(5);
		expect(briefing.items[0].source).toEqual({ url: ARTICLE, host: 'aljazeera.com' });
		expect(briefing.items[1].source).toBeNull();
		expect(briefing.dropped).toBe(1);
	});

	it('returns null without a usable brief, so the reply renders as before', () => {
		expect(readBriefing(fence(spec({ items: [] })), DEFAULT_POLICY, known)).toBeNull();
		expect(readBriefing(fence(spec({ items: [{ headline: 'no why' }] })), DEFAULT_POLICY, known)).toBeNull();
		expect(readBriefing('```genui\n{not json\n```', DEFAULT_POLICY, known)).toBeNull();
	});

	it('drops bindings in the brief and never fails the view', () => {
		const briefing = readBriefing(
			fence(spec({ items: [{ headline: { $state: 'x' }, why: 'w' }, { headline: 'ok', why: 'w' }] })),
			DEFAULT_POLICY,
			known
		)!;
		expect(briefing.items.map((item) => item.headline)).toEqual(['ok']);
	});
});

describe('verifiedSource', () => {
	const known = researchUrls(toolResults(output), [{ source: { url: 'https://example.org/report/42' } }]);

	it('accepts researched pages and citations, not homepages or other pages', () => {
		expect(verifiedSource(ARTICLE, known)?.host).toBe('aljazeera.com');
		expect(verifiedSource(`${ARTICLE}?ref=rss`, known)?.url).toBe(`${ARTICLE}?ref=rss`);
		// A query the research never had is not carried over.
		expect(verifiedSource(`${ARTICLE}?utm=x`, known)?.url).toBe(ARTICLE);
		expect(verifiedSource('https://example.org/report/42/', known)?.host).toBe('example.org');
		expect(verifiedSource('https://www.aljazeera.com/', known)).toBeNull();
		expect(verifiedSource('https://aljazeera.com/other', known)).toBeNull();
		expect(verifiedSource('http://aljazeera.com/news', known)).toBeNull();
		expect(verifiedSource(ARTICLE, new Set())).toBeNull();
	});
});

describe('research trace', () => {
	const call = (name: string, done = true) => ({ attributes: { type: 'tool_calls', name, done: String(done) } });
	const t = (key: string) => key;

	it('classifies MCP research tools by their own name', () => {
		expect(researchKind('mcp-web_web_search')).toBe('search');
		expect(researchKind('mcp-web_fetch_page')).toBe('page');
		expect(researchKind('mcp-web_system_get_current_time')).toBe('time');
		expect(researchKind('mcp-crm_create_contact')).toBeNull();
	});

	it('reads as one localized line', () => {
		const tokens = [call('mcp-web_system_get_current_time'), call('mcp-web_web_search'), call('mcp-web_fetch_page')];
		expect(researchGroupLabel(tokens, t)).toBe('Search details');
		expect(researchGroupLabel([...tokens, call('mcp-web_fetch_page', false)], t)).toBe('Reading web page');
		expect(researchGroupLabel([call('mcp-web_system_get_current_time')], t)).toBe('');
		expect(researchGroupLabel([call('mcp-web_web_search'), call('mcp-crm_create_contact')], t)).toBe('');
	});
});
