// Inbox wording for the assistant's proposals (`dana.*` event types; `object_type` is `dana_proposal`).
import { localizeDigits } from '$dana/lib/utils/digits';

type InboxLike = {
	event_type: string;
	title?: string | null;
	data?: Record<string, unknown> | null;
};

// Keys the inbox panel looks labels up by; `dana.actions_done_failed` is `dana.actions_done` with failures.
// t('Approval needed · {{title}} ({{n}} items)')
// t('Done: {{done}} · {{title}}')
// t('Done: {{done}} · Failed: {{failed}} · {{title}}')
// t('Not confirmed: {{unverified}} · Done: {{done}} · {{title}}')
export const DANA_INBOX_LABELS: Record<string, string> = {
	'dana.approval_needed': 'Approval needed · {{title}} ({{n}} items)',
	'dana.actions_done': 'Done: {{done}} · {{title}}',
	'dana.actions_done_failed': 'Done: {{done}} · Failed: {{failed}} · {{title}}',
	// Some changes may or may not have happened: said first, so "Done" is never the whole story.
	'dana.actions_done_unverified': 'Not confirmed: {{unverified}} · Done: {{done}} · {{title}}'
};

const whole = (value: unknown) => {
	const number = Number(value);
	return Number.isFinite(number) && number > 0 ? Math.floor(number) : 0;
};

/** The key into the label map: a finished proposal with failures gets its own wording. */
export const danaInboxKey = (item: InboxLike): string =>
	item.event_type === 'dana.actions_done' && whole(item.data?.unverified) > 0
		? 'dana.actions_done_unverified'
		: item.event_type === 'dana.actions_done' && whole(item.data?.failed) > 0
			? 'dana.actions_done_failed'
			: item.event_type;

/** Values for the label's placeholders; counts follow the UI language's digits. */
export const danaInboxParams = (
	item: InboxLike,
	lang?: string | null
): Record<string, string | number> => {
	if (!item.event_type.startsWith('dana.')) return {};
	const data = item.data ?? {};
	const count = whole(data.count);
	return {
		title: typeof data.title === 'string' && data.title.trim() ? data.title : (item.title ?? ''),
		count,
		n: localizeDigits(count, lang),
		done: localizeDigits(whole(data.done), lang),
		failed: localizeDigits(whole(data.failed), lang),
		unverified: localizeDigits(whole(data.unverified), lang)
	};
};
