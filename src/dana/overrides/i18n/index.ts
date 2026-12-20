import i18next from 'i18next';
import resourcesToBackend from 'i18next-resources-to-backend';
import LanguageDetector from 'i18next-browser-languagedetector';
import type { i18n as i18nType } from 'i18next';
import { writable } from 'svelte/store';
import dayjs, { loadDayjsLocale } from '$lib/dayjs';
import type { I18nOverrides } from '$lib/utils/translationDictionary';

import { assembleSettingsTranslations } from '$lib/i18n/settings-translations';
import languages from '$lib/i18n/locales/languages.json';

let overrides: I18nOverrides = {};
let dayjsLocale: Promise<void> = Promise.resolve();
// Resolve language switches only once dates can be localized too.
const withDayjsLocale = async <T>(value: T) => {
	await dayjsLocale;
	return value;
};

import danaEnUS from '$dana/i18n/en-US.json';
import danaFaIR from '$dana/i18n/fa-IR.json';

// Dana strings and Persian rewordings of upstream keys; they sit on top of the bundled
// catalogue, below any per-deployment overrides. Not in upstream's JSON so `i18n:parse` and
// merges never touch them.
const danaBundles: Record<string, Record<string, string>> = {
	'en-US': danaEnUS,
	'fa-IR': danaFaIR
};

export const loadBundledResource = async (language: string): Promise<Record<string, string>> => ({
	...(await import(`../../../lib/i18n/locales/${language}/translation.json`)).default,
	...danaBundles[language]
});

const loadResource = async (language: string) => {
	const [resource, english] = await Promise.all([
		loadBundledResource(language),
		language === 'en-US' ? undefined : loadBundledResource('en-US')
	]);
	return assembleSettingsTranslations(
		resource,
		english ?? resource,
		overrides[language],
		overrides['en-US']
	);
};

export const updateI18n = async (value: I18nOverrides = {}) => {
	overrides = value;
	const resources = await Promise.all(
		Object.keys(i18next.store?.data ?? {}).map(async (language) => ({
			language,
			resource: await loadResource(language)
		}))
	);
	for (const { language, resource } of resources) {
		i18next.removeResourceBundle(language, 'translation');
		i18next.addResourceBundle(language, 'translation', resource);
	}
	i18n.set(i18next);
};

import { applyDocumentLocale, saveExplicitLocale } from '$dana/lib/i18n/locale';

// Upstream's Settings > General calls this after changing the saved layout direction. Dana
// derives direction from the locale alone (see applyDocumentLocale), so it re-applies that.
export const applyDirection = (lang: string = i18next.language) => applyDocumentLocale(lang);

const createI18nStore = (i18n: i18nType) => {
	const i18nWritable = writable(i18n);

	i18n.on('initialized', () => {
		i18nWritable.set(i18n);
	});
	i18n.on('loaded', () => {
		i18nWritable.set(i18n);
	});
	i18n.on('added', () => i18nWritable.set(i18n));
	i18n.on('languageChanged', (lang) => {
		// The locale file loads on demand; update the store again once dates can be localized.
		dayjsLocale = loadDayjsLocale(lang).then((locale) => {
			if (i18n.language !== lang) return;
			dayjs.locale(locale);
			i18nWritable.set(i18n);
		});
		i18nWritable.set(i18n);
		applyDocumentLocale(lang);
	});
	return i18nWritable;
};

const createIsLoadingStore = (i18n: i18nType) => {
	const isLoading = writable(false);

	// if loaded resources are empty || {}, set loading to true
	i18n.on('loaded', (resources) => {
		// console.log('loaded:', resources);
		isLoading.set(Object.keys(resources).length === 0);
	});

	// if resources failed loading, set loading to true
	i18n.on('failedLoading', () => {
		isLoading.set(true);
	});

	return isLoading;
};

const languageCodes = languages.map(({ code }) => code);

const toBundleCode = (value: string) => {
	// POSIX locales like fr_FR.UTF-8 or de_DE@euro become BCP 47 tags (fr-FR, de-DE)
	const code = value.split(/[.@]/)[0].replace(/_/g, '-');
	try {
		Intl.getCanonicalLocales(code);
	} catch {
		return 'en-US';
	}
	const ownBundle = languageCodes.find((bundle) => bundle.toLowerCase() === code.toLowerCase());
	if (ownBundle) return ownBundle;
	const baseLanguage = code.split('-')[0].toLowerCase();
	const primaryBundle = `${baseLanguage}-${baseLanguage.toUpperCase()}`;
	if (languageCodes.includes(primaryBundle)) return primaryBundle;
	// the first sibling of a regional code can be another script (zh-HK would get zh-CN)
	if (code.includes('-')) return code;
	return languageCodes.find((bundle) => bundle.startsWith(`${baseLanguage}-`)) ?? code;
};

export const initI18n = (defaultLocale?: string, value: I18nOverrides = {}) => {
	overrides = value;
	const detector = new LanguageDetector();
	detector.addDetector({ name: 'defaultLocale', lookup: () => defaultLocale });

	return i18next
		.use(resourcesToBackend(loadResource))
		.use(detector)
		.init({
			debug: false,
			detection: {
				// resolveLocale() has already applied URL, saved choice, deployment
				// default and browser order. Do not cache: only explicit choices persist.
				order: ['defaultLocale'],
				caches: [],
				convertDetectedLanguage: toBundleCode
			},
			fallbackLng: {
				fr: ['fr-FR'],
				default: ['en-US']
			},
			ns: 'translation',
			keySeparator: false,
			nsSeparator: false,
			returnEmptyString: false,
			interpolation: {
				escapeValue: false // not needed for svelte as it escapes by default
			}
		})
		.then(withDayjsLocale);
};

const i18n = createI18nStore(i18next);
const isLoadingStore = createIsLoadingStore(i18next);

export const getLanguages = async () => languages;
// Serialize switches so a slower download cannot overwrite a newer selection.
let languageChange = Promise.resolve();
export const changeLanguage = (lang: string) => {
	saveExplicitLocale(lang);
	const change = languageChange
		.then(() => i18next.changeLanguage(toBundleCode(lang)))
		.then(withDayjsLocale);
	languageChange = change.then(
		() => {},
		() => {}
	);
	return change;
};

export default i18n;
export const isLoading = isLoadingStore;
