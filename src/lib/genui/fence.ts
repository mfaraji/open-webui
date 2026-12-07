// Kept dependency-free: MarkdownTokens imports this eagerly, the renderer itself is lazy.
export const GENUI_FENCE = 'genui';

export const isGenUILang = (lang: string | undefined | null) =>
	(lang ?? '').trim().split(/\s+/)[0]?.toLowerCase() === GENUI_FENCE;

/**
 * A fenced block is complete once its closing fence has streamed in. marked keeps an unclosed
 * fence as a growing code token, so the raw text is the only reliable signal mid-stream.
 */
export const isFenceClosed = (raw: string | undefined | null) => {
	const text = (raw ?? '').replace(/\s+$/, '');
	const open = text.match(/^ {0,3}(`{3,}|~{3,})/);
	if (!open) return false;
	const lines = text.split('\n');
	if (lines.length < 2) return false;
	const last = lines[lines.length - 1].trim();
	const marker = open[1];
	return last.length >= marker.length && /^(`+|~+)$/.test(last) && last[0] === marker[0];
};

/** Remove genui fences from text, e.g. Markdown nested inside a UI block or text for copying. */
export const stripGenUIFences = (text: string, replacement = '') =>
	text.replace(/(^|\n) {0,3}(`{3,}|~{3,})[ \t]*genui\b[^\n]*\n[\s\S]*?(\n {0,3}\2[`~]*[ \t]*(?=\n|$)|$)/gi, (_m, lead) => `${lead}${replacement}`);

export const hasGenUIFence = (text: string) => /(^|\n) {0,3}(`{3,}|~{3,})[ \t]*genui\b/i.test(text);
