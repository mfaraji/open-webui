/** Behaviour that src/lib/utils/index.ts reaches through its `ashpazi-hook` lines. */
import type dayjs from 'dayjs';
import { localizeDigits } from '$ashpazi/lib/utils/digits';

export { getActiveLocale } from '$ashpazi/lib/i18n/locale';

/** Relative times ("13 hours ago") are UI-generated text, so Persian shows Persian digits. */
export const patchRelativeTimeDigits = (instance: typeof dayjs) => {
	const baseFromNow = instance.prototype.fromNow;
	instance.prototype.fromNow = function (this: dayjs.Dayjs, withoutSuffix?: boolean) {
		return localizeDigits(baseFromNow.call(this, withoutSuffix), this.locale());
	};
};

/**
 * Markdown column alignment is written as left/right; in mixed-direction content that means
 * "start"/"end" of the cell's own text so Persian and English tables both read naturally.
 */
export const logicalAlign = (align: string) =>
	align === 'left' ? 'start' : align === 'right' ? 'end' : align;
