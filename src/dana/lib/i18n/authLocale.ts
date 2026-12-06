import i18next from 'i18next';

export const AUTH_LOCALE = 'en-US';

/**
 * The login page is always English: we don't know the visitor's preferences yet. Nothing is
 * persisted; the previous language is restored on leaving the page.
 */
export const holdAuthLocale = () => {
	let previous: string | null = null;
	return {
		async hold() {
			if (i18next.language && i18next.language !== AUTH_LOCALE) {
				previous = i18next.language;
				await i18next.changeLanguage(AUTH_LOCALE);
			}
		},
		restore() {
			if (previous) i18next.changeLanguage(previous);
		}
	};
};
