// The summary a person reviews before a conversation is handed to Dana. The server drafts it; here it
// is turned into plain text boxes (one line per list item) and back, so editing needs nothing special.
import type { HandoffSummary } from '$dana/lib/apis/dana';

export type SummaryForm = {
	context: string;
	outcome: string;
	decisions: string;
	open_questions: string;
	next_steps: string;
	monitoring: string;
};

export const SUMMARY_FIELDS = [
	{ key: 'context', label: 'What this is about', list: false },
	{ key: 'outcome', label: 'What you want to end up true', list: false },
	{ key: 'decisions', label: 'Decisions made', list: true },
	{ key: 'open_questions', label: 'Still open', list: true },
	{ key: 'next_steps', label: 'Next steps', list: true },
	{ key: 'monitoring', label: 'What to keep an eye on', list: true }
] as const;

export const formFromSummary = (summary: HandoffSummary | null | undefined): SummaryForm => ({
	context: summary?.context ?? '',
	outcome: summary?.outcome ?? '',
	decisions: (summary?.decisions ?? []).join('\n'),
	open_questions: (summary?.open_questions ?? []).join('\n'),
	next_steps: (summary?.next_steps ?? []).join('\n'),
	monitoring: (summary?.monitoring ?? []).join('\n')
});

const lines = (text: string) =>
	text
		.split('\n')
		.map((line) => line.replace(/^\s*[-•*]\s*/, '').trim())
		.filter(Boolean);

/** What is sent: only the parts that have content; null when the person emptied everything. */
export const summaryFromForm = (form: SummaryForm): HandoffSummary | null => {
	const summary: HandoffSummary = {};
	if (form.context.trim()) summary.context = form.context.trim();
	if (form.outcome.trim()) summary.outcome = form.outcome.trim();
	for (const key of ['decisions', 'open_questions', 'next_steps', 'monitoring'] as const) {
		const items = lines(form[key]);
		if (items.length) summary[key] = items;
	}
	return Object.keys(summary).length ? summary : null;
};

/** Whether reviewing a summary is the default: a whole conversation yes, a single reply no. */
export const reviewByDefault = (scope: 'reply' | 'conversation'): boolean =>
	scope === 'conversation';
