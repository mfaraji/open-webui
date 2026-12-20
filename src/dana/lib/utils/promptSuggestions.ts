/**
 * Prompt suggestions with Persian-first starters and translated stock defaults.
 * Replaces upstream's `resolveLocalizedPromptSuggestions` through the localizedContent override.
 */
import {
	getLocaleCandidates,
	type PromptSuggestion
} from '$lib/utils/localizedContent?upstream';

type LocaleEntry = Record<string, any>;
type LocalizedMap = Record<string, LocaleEntry>;

export const resolveLocalizedPromptSuggestions = (
	fallback: PromptSuggestion[] | null | undefined,
	i18n: LocalizedMap | null | undefined,
	locale?: string | null,
	t: (key: string) => string = (key) => key
) => {
	for (const candidate of getLocaleCandidates(locale)) {
		const prompts = i18n?.[candidate]?.suggestion_prompts ?? i18n?.[candidate];
		if (Array.isArray(prompts)) return prompts;
	}

	// Stored/default suggestions are usually English source strings. Run them through the
	// translator so stock defaults follow the UI language; custom text has no key and passes
	// through unchanged (i18next returns the key itself when it is missing).
	if (fallback) {
		return fallback.map((prompt) => ({
			...prompt,
			title: Array.isArray(prompt.title) ? prompt.title.map((part) => (part ? t(part) : part)) : prompt.title,
			content: prompt.content ? t(prompt.content) : prompt.content
		}));
	}

	// Three compact starters in every language: short, ready-to-complete requests that fill the
	// composer for review (never sent on tap). The source strings are English keys, so the
	// translation files stay the single source of truth.
	return DANA_STARTERS.map((key) => {
		const content = t(key);
		return { title: [content, ''], content };
	});
};

export const DANA_STARTERS = [
	"Summarize today's news",
	'Rewrite this text',
	'Help me make a plan'
] as const;

/** How many starters a phone shows: the empty chat must leave room for the composer. */
export const PHONE_SUGGESTION_LIMIT = 2;

/**
 * The prompts to show. With a limit (phones) the first N are taken in the given order, so what the
 * list's author put first is what people see; without one the list is returned as is.
 */
export const pickSuggestions = <T>(prompts: T[] | null | undefined, max: number | null = null): T[] => {
	const list = [...(prompts ?? [])];
	if (max === null || max === undefined || !Number.isFinite(max)) return list;
	return list.slice(0, Math.max(0, Math.floor(max)));
};
