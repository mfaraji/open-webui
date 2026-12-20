// Plain words for what an external call will do, from the server's reading of the request
// (`ProposalShow.effects`). Nothing here is guessed: a call the server did not recognise has no
// effects, and the card shows the exact request instead.
import type { CallEffects } from '$dana/lib/apis/dana';

type Translate = (key: string, options?: Record<string, unknown>) => string;

export type CallDescription = {
	/** What will happen. */
	what: string;
	/** Who receives it, or why nobody does. */
	who: string;
	/** What information is in it. */
	shared: string;
};

const WHAT: Record<CallEffects['kind'], Partial<Record<CallEffects['verb'], string>>> = {
	message: {
		send: 'Sends a message through {{integration}}',
		reply: 'Sends a reply through {{integration}}',
		forward: 'Forwards a message through {{integration}}',
		draft: 'Saves a draft in {{integration}}; nothing is sent'
	},
	calendar: {
		create: 'Adds an event in {{integration}}',
		update: 'Changes an event in {{integration}}',
		delete: 'Removes an event in {{integration}}',
		respond: 'Answers an invitation in {{integration}}'
	}
};

const FIELD_LABEL: Record<string, string> = {
	subject: 'Subject',
	body: 'Message text',
	message: 'Message text',
	text: 'Message text',
	content: 'Message text',
	title: 'Title',
	summary: 'Title',
	description: 'Description',
	attachments: 'Attachments',
	files: 'Attachments'
};

/** The distinct, readable names of the parts of the request that carry content. */
export const sharedFields = (fields: string[], t: Translate): string[] => {
	const labels = fields.map((field) => FIELD_LABEL[field]).filter(Boolean);
	return [...new Set(labels)].map((label) => t(label));
};

export const describeCall = (
	effects: CallEffects | null | undefined,
	integration: string,
	t: Translate
): CallDescription | null => {
	if (!effects) return null;
	const sentence = WHAT[effects.kind]?.[effects.verb];
	if (!sentence) return null;
	const sends = effects.kind === 'message' && effects.verb !== 'draft';
	let who: string;
	if (effects.recipients.length) who = effects.recipients.join(', ');
	else if (effects.kind === 'message' && effects.verb === 'draft')
		who = t('Nobody: it is only saved as a draft');
	else if (sends) who = t('The request does not name who receives it');
	else who = t('No guests are listed');
	const fields = sharedFields(effects.fields, t);
	return {
		what: t(sentence, { integration }),
		who,
		shared: fields.length ? fields.join(', ') : t('Nothing beyond the request itself')
	};
};

/** Whether a message goes out to the people listed (so the card says who and when). */
export const reachesOthers = (effects: CallEffects | null | undefined): boolean =>
	!!effects &&
	((effects.kind === 'message' && effects.verb !== 'draft') || effects.recipients.length > 0);
