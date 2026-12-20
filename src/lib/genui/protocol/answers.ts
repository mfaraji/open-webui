/** A follow-up question of the `questions` component (catalog_v1.json). */
export interface Question {
	id: string;
	label: string;
	kind?: 'text' | 'choice';
	options?: { label: string; value: string }[];
	placeholder?: string;
}

/** Duplicate ids keep the first question; a choice without options becomes a text question. */
export const normalizeQuestions = (items: Question[]): Question[] =>
	items
		.filter((question, index, all) => all.findIndex((other) => other.id === question.id) === index)
		.map((question) => ({
			...question,
			kind: question.kind === 'choice' && question.options?.length ? 'choice' : 'text'
		}));

/**
 * The user message a questionnaire sends: one readable line per answered question, with the
 * option's label rather than its value, so what the user sees in the thread is what Dana gets.
 */
export const composeAnswers = (questions: Question[], answers: Record<string, string | undefined>) =>
	questions
		.filter((question) => (answers[question.id] ?? '').trim())
		.map((question) => {
			const value = (answers[question.id] ?? '').trim();
			const shown = question.options?.find((option) => option.value === value)?.label ?? value;
			const label = question.label.trim().replace(/[\s:：?؟]+$/u, '');
			return `- ${label}: ${shown}`;
		})
		.join('\n');
