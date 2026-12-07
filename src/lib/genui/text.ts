// Readable text for a whole message: every ```genui block becomes its text projection.
// Loaded lazily (e.g. by the message Copy button), so it stays out of the main bundle.
import { GENUI_FENCE } from './fence';
import { parseSpecText } from './protocol/parse';
import { DEFAULT_POLICY } from './protocol/policy';
import { projectSpec } from './protocol/projection';
import { collectToolResults } from './protocol/refs';
import { validateSpec } from './protocol/validate';

const BLOCK = new RegExp(
	String.raw`(^|\n) {0,3}(\`{3,}|~{3,})[ \t]*${GENUI_FENCE}\b[^\n]*\n([\s\S]*?)(?:\n {0,3}\2[\`~]*[ \t]*(?=\n|$)|$)`,
	'gi'
);

export const genuiToText = (content: string, output?: unknown, locale = 'en-US'): string => {
	const tools = collectToolResults(output);
	return content.replace(BLOCK, (_match, lead: string, _fence: string, body: string) => {
		try {
			const spec = validateSpec(parseSpecText(body, DEFAULT_POLICY.limits.maxBytes), DEFAULT_POLICY).spec;
			if (spec) {
				const text = projectSpec(spec, { state: spec.state, data: spec.data, tools, policy: DEFAULT_POLICY }, locale);
				return `${lead}${text}`;
			}
		} catch {
			// Unreadable blocks are dropped from the copied text.
		}
		return lead;
	});
};
