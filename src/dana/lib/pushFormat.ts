import { isPersian } from '$dana/lib/utils/digits';

/** Short device label from a user agent: "Safari · iPhone", "Chrome · Windows". Pure; never throws. */
export const describeUserAgent = (
	ua: string | null | undefined
): { browser: string; os: string } => {
	const text = ua ?? '';

	const os = /iPhone/.test(text)
		? 'iPhone'
		: /iPad/.test(text)
			? 'iPad'
			: /Android/.test(text)
				? 'Android'
				: /Windows/.test(text)
					? 'Windows'
					: /Mac OS X|Macintosh/.test(text)
						? 'Mac'
						: /CrOS/.test(text)
							? 'ChromeOS'
							: /Linux/.test(text)
								? 'Linux'
								: '';

	const browser = /Edg(e|A|iOS)?\//.test(text)
		? 'Edge'
		: /OPR\/|Opera/.test(text)
			? 'Opera'
			: /SamsungBrowser\//.test(text)
				? 'Samsung Internet'
				: /Firefox\/|FxiOS\//.test(text)
					? 'Firefox'
					: /Chrome\/|CriOS\//.test(text)
						? 'Chrome'
						: /Safari\//.test(text)
							? 'Safari'
							: '';

	return { browser, os };
};

/** Locale-aware date and time for a unix-seconds timestamp: Jalali with Persian digits in Persian. */
export const formatPushTime = (
	seconds: number | null | undefined,
	lang?: string | null
): string => {
	if (!seconds) return '';
	const date = new Date(seconds * 1000);
	if (Number.isNaN(date.getTime())) return '';
	const locale = isPersian(lang) ? 'fa-IR-u-ca-persian' : (lang ?? 'en-US');
	try {
		return new Intl.DateTimeFormat(locale, {
			day: 'numeric',
			month: 'short',
			year: 'numeric',
			hour: '2-digit',
			minute: '2-digit'
		}).format(date);
	} catch {
		return date.toLocaleString();
	}
};
