import { describe, expect, it } from 'vitest';

import { formFromSummary, reviewByDefault, summaryFromForm } from '$dana/lib/chat/handoffSummary';

describe('handoff summary form', () => {
	it('turns a drafted summary into text boxes and back without loss', () => {
		const draft = {
			context: 'Planning the venue',
			outcome: 'Venue booked by Friday',
			decisions: ['Ali books it'],
			open_questions: ['Budget?', 'Date?'],
			next_steps: ['Call Ali'],
			monitoring: ['Tell me if the price rises']
		};
		const form = formFromSummary(draft);
		expect(form.open_questions).toBe('Budget?\nDate?');
		expect(summaryFromForm(form)).toEqual(draft);
	});

	it('takes bullets and blank lines out of what the person typed', () => {
		const form = { ...formFromSummary(null), next_steps: '- Call Ali\n\n  • Book it  \n' };
		expect(summaryFromForm(form)).toEqual({ next_steps: ['Call Ali', 'Book it'] });
	});

	it('sends nothing when the person cleared the whole summary', () => {
		expect(summaryFromForm(formFromSummary(null))).toBeNull();
		expect(summaryFromForm({ ...formFromSummary(null), context: '   ' })).toBeNull();
	});

	it('reviews a whole conversation by default, not a single reply', () => {
		expect(reviewByDefault('conversation')).toBe(true);
		expect(reviewByDefault('reply')).toBe(false);
	});
});
