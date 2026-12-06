import { getLanguages, initI18n } from '$lib/i18n';
import {
	applyDocumentLocale,
	loadSavedLocale,
	rememberDeploymentLocale,
	resolveLocale
} from '$ashpazi/lib/i18n/locale';

/**
 * Start i18n with the locale Ashpazi wants: URL (`?lang=`), then an explicit saved choice,
 * then the deployment default, then the browser. Called from the root layout's hook line in
 * place of upstream's "detect, then changeLanguage" sequence.
 */
export const initAshpaziI18n = async (backendConfig: any) => {
	const languages = await getLanguages();
	const browserLanguages: string[] = navigator.languages
		? Array.from(navigator.languages)
		: [navigator.language || (navigator as any).userLanguage];
	const lang = resolveLocale({
		queryLocale: new URLSearchParams(window.location.search).get('lang'),
		savedLocale: loadSavedLocale(browserLanguages, languages),
		browserLocales: browserLanguages,
		supportedLocales: languages,
		deploymentLocale: backendConfig?.default_locale
	});
	rememberDeploymentLocale(backendConfig?.default_locale);
	applyDocumentLocale(lang);
	await initI18n(lang, backendConfig?.i18n ?? {});
};
