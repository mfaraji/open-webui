// News briefings: a finished reply whose ```genui block carries a "brief" (see the catalog and
// backend/open_webui/genui/prompt.py) is shown scan-first: title, updated time and up to five
// developments, with the rest of the reply folded under "More details". Everything else renders
// as before. The model writes the brief in the same pass as the answer; nothing is generated here.
import { hasGenUIFence } from '$lib/genui/fence';
import { parseSpecText } from '$lib/genui/protocol/parse';
import { validateSpec } from '$lib/genui/protocol/validate';
import { verifiedSource, type VerifiedSource } from '$lib/genui/protocol/sources';
import type { GenUIPolicy } from '$lib/genui/protocol/types';

export const MAX_BRIEF_ITEMS = 5;

/** Cheap check, run on every finished message, before anything is parsed or loaded. */
export const mayHaveBrief = (content: unknown): content is string =>
	typeof content === 'string' && content.includes('"brief"') && hasGenUIFence(content);

const FENCE_RE = /(?:^|\n) {0,3}(`{3,}|~{3,})[ \t]*genui\b[^\n]*\n([\s\S]*?)\n {0,3}\1[`~]*[ \t]*(?=\n|$)/gi;

/** Bodies of the closed genui fences in a message, in order. */
export const genuiBodies = (content: string): string[] =>
	[...content.matchAll(FENCE_RE)].map((match) => match[2]);

export interface BriefItem {
	headline: string;
	why: string;
	source: VerifiedSource | null;
}

export interface Briefing {
	title: string;
	updated: string;
	items: BriefItem[];
	/** Sources the model gave that this response never researched (dropped, not shown). */
	dropped: number;
}

// The label is ours; a model that repeats it in the value would show it twice.
const UPDATED_PREFIX = /^\s*(updated|last updated|as of|به[‌\s]?روزرسانی|به[‌\s]?روز شده|آخرین به[‌\s]?روزرسانی)\s*[:：،,]?\s*/iu;

/**
 * The first valid brief in the message, or null (then the message renders as before).
 * `known` holds the URLs this response researched (sources.ts researchUrls).
 */
export const readBriefing = (content: string, policy: GenUIPolicy, known: Set<string>): Briefing | null => {
	for (const body of genuiBodies(content)) {
		let spec;
		try {
			spec = validateSpec(parseSpecText(body, policy.limits.maxBytes), policy).spec;
		} catch {
			continue;
		}
		if (!spec?.brief?.items?.length) continue;
		let dropped = 0;
		const items = spec.brief.items.slice(0, MAX_BRIEF_ITEMS).map((item) => {
			const source = item.source ? verifiedSource(item.source, known) : null;
			if (item.source && !source) dropped++;
			return { headline: String(item.headline), why: String(item.why), source };
		});
		return {
			title: spec.title ?? '',
			updated: String(spec.brief.updated ?? '').replace(UPDATED_PREFIX, ''),
			items,
			dropped
		};
	}
	return null;
};
