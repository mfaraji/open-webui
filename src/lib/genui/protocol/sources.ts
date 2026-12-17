// Claim-level sources. A model may only link a headline or figure to a page this response actually
// researched: its tool results (search hits, fetched pages) or its citations. Anything else (a
// guessed or remembered URL) is dropped rather than shown as evidence.

import { safeHttpsUrl } from './validate';

const URL_RE = /https:\/\/[^\s"'<>\\`]+/g;
const MAX_STRINGS = 20_000;

/** Comparable form: no fragment, lower-case host, no trailing slash or sentence punctuation. */
export const sourceKey = (url: string, withQuery = true): string | null => {
	const safe = safeHttpsUrl(url.replace(/[.,;:!?)\]}»”]+$/u, ''));
	if (!safe) return null;
	const parsed = new URL(safe);
	const path = parsed.pathname.replace(/\/+$/, '') || '/';
	return `${parsed.hostname.toLowerCase().replace(/^www\./, '')}${path}${withQuery ? parsed.search : ''}`;
};

/** Every https URL in the given values (tool output items, citations), as lookup keys with and without query. */
export const researchUrls = (...values: unknown[]): Set<string> => {
	const keys = new Set<string>();
	let budget = MAX_STRINGS;
	const visit = (value: unknown, depth: number) => {
		if (budget <= 0 || depth > 12) return;
		if (typeof value === 'string') {
			budget--;
			if (!value.includes('https://')) return;
			for (const match of value.match(URL_RE) ?? []) {
				const exact = sourceKey(match);
				if (!exact) continue;
				keys.add(exact);
				keys.add(sourceKey(match, false)!);
			}
		} else if (Array.isArray(value)) {
			for (const item of value) visit(item, depth + 1);
		} else if (value && typeof value === 'object') {
			for (const item of Object.values(value)) visit(item, depth + 1);
		}
	};
	for (const value of values) visit(value, 0);
	return keys;
};

/** Tool results of a Responses-style output list (search results and fetched pages). */
export const toolResults = (output: unknown): unknown[] =>
	Array.isArray(output)
		? output.filter(
				(item) => item && typeof item === 'object' && (item as { type?: string }).type === 'function_call_output'
			)
		: [];

export interface VerifiedSource {
	url: string;
	/** Publisher host shown as the link text, e.g. "aljazeera.com". */
	host: string;
}

/**
 * The source if this response researched it. A URL that differs only by tracking query matches
 * too, so "…/article" is accepted when the search result was "…/article?ref=rss".
 */
export const verifiedSource = (url: unknown, known: Set<string>): VerifiedSource | null => {
	if (typeof url !== 'string' || !known.size) return null;
	const exact = sourceKey(url);
	const bare = sourceKey(url, false);
	if (!exact || !bare || !(known.has(exact) || known.has(bare))) return null;
	// A bare homepage is never evidence for a specific claim.
	if (bare.endsWith('/')) return null;
	const parsed = new URL(safeHttpsUrl(url)!);
	parsed.hash = '';
	// Only the researched form is linked: a query the research never had is not carried over.
	if (!known.has(exact)) parsed.search = '';
	return { url: parsed.toString(), host: parsed.hostname.replace(/^www\./, '') };
};

const cache = new WeakMap<object, Set<string>>();

/** researchUrls for one message, computed once per tool-result list. */
export const knownSources = (tools: object, citations: unknown = []): Set<string> => {
	let known = cache.get(tools);
	if (!known) {
		known = researchUrls(tools, citations);
		cache.set(tools, known);
	}
	return known;
};
