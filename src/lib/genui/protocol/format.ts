const numberFormats = new Map<string, Intl.NumberFormat>();

const numberFormat = (locale: string, options: Intl.NumberFormatOptions) => {
	const key = `${locale}|${JSON.stringify(options)}`;
	let format = numberFormats.get(key);
	if (!format) {
		try {
			format = new Intl.NumberFormat(locale, options);
		} catch {
			format = new Intl.NumberFormat('en-US', options);
		}
		numberFormats.set(key, format);
	}
	return format;
};

const toNumber = (value: unknown) => {
	const number = typeof value === 'string' && value.trim() !== '' ? Number(value) : value;
	return typeof number === 'number' && Number.isFinite(number) ? number : null;
};

const formatDate = (value: unknown, locale: string, options: Intl.DateTimeFormatOptions) => {
	if (typeof value !== 'string' && typeof value !== 'number') return null;
	const date =
		typeof value === 'string' && /^\d{2}:\d{2}(:\d{2})?$/.test(value)
			? new Date(`1970-01-01T${value}`)
			: new Date(value);
	if (Number.isNaN(date.getTime())) return null;
	try {
		return new Intl.DateTimeFormat(locale, options).format(date);
	} catch {
		return new Intl.DateTimeFormat('en-US', options).format(date);
	}
};

const formatDuration = (seconds: number, locale: string) => {
	const units: [number, Intl.NumberFormatOptions['unit']][] = [
		[86400, 'day'],
		[3600, 'hour'],
		[60, 'minute'],
		[1, 'second']
	];
	const parts: string[] = [];
	let remaining = Math.round(Math.abs(seconds));
	for (const [size, unit] of units) {
		const count = Math.floor(remaining / size);
		if (count && parts.length < 2) {
			parts.push(numberFormat(locale, { style: 'unit', unit, unitDisplay: 'short' }).format(count));
			remaining -= count * size;
		}
	}
	return parts.join(' ') || numberFormat(locale, { style: 'unit', unit: 'second', unitDisplay: 'short' }).format(0);
};

/**
 * Locale-aware display of a value. Persian locales get Persian digits from Intl itself.
 * `unit` doubles as the ISO currency code for the currency format (e.g. "EUR").
 */
export const formatValue = (value: unknown, format?: string, locale = 'en-US', unit?: string): string => {
	if (value === null || value === undefined || value === '') return '—';
	const number = toNumber(value);
	switch (format) {
		case 'date':
			return formatDate(value, locale, { dateStyle: 'medium' }) ?? String(value);
		case 'time':
			return formatDate(value, locale, { timeStyle: 'short' }) ?? String(value);
		case 'datetime':
			return formatDate(value, locale, { dateStyle: 'medium', timeStyle: 'short' }) ?? String(value);
	}
	if (number === null) return typeof value === 'object' ? JSON.stringify(value) : String(value);
	switch (format) {
		case 'integer':
			return numberFormat(locale, { maximumFractionDigits: 0 }).format(number);
		case 'percent':
			// Values above 1 are treated as already-scaled percentages (e.g. 42 -> 42%).
			return numberFormat(locale, { style: 'percent', maximumFractionDigits: 1 }).format(
				Math.abs(number) > 1 ? number / 100 : number
			);
		case 'compact':
			return numberFormat(locale, { notation: 'compact', maximumFractionDigits: 1 }).format(number);
		case 'currency': {
			const currency = unit && /^[A-Za-z]{3}$/.test(unit) ? unit.toUpperCase() : 'USD';
			return numberFormat(locale, { style: 'currency', currency }).format(number);
		}
		case 'duration':
			return formatDuration(number, locale);
		default:
			return numberFormat(locale, { maximumFractionDigits: 2 }).format(number);
	}
};

/** The unit is shown separately unless the format already rendered it (currency, percent). */
export const showsUnit = (format?: string) => format !== 'currency' && format !== 'percent' && format !== 'duration';
