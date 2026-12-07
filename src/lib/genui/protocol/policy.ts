import { catalog } from './catalog';
import type { GenUIPolicy } from './types';

/** Mirrors genui/settings.py defaults; used until the server policy loads or if it cannot. */
export const DEFAULT_POLICY: GenUIPolicy = {
	enabled: true,
	components: null,
	limits: { ...catalog.limits },
	actions: { prompt: 'fill', link: 'confirm', copy: true, forms: true, tools: true },
	resources: { images: 'https', domains: [] }
};

const clampLimit = (value: unknown, fallback: number, max: number) =>
	typeof value === 'number' && Number.isFinite(value) && value > 0
		? Math.min(Math.floor(value), max)
		: fallback;

/** Normalise an untrusted policy payload; anything malformed falls back to defaults. */
export const normalizePolicy = (raw: unknown): GenUIPolicy => {
	if (!raw || typeof raw !== 'object') return DEFAULT_POLICY;
	// Untrusted payload: every field below is checked before use.
	// eslint-disable-next-line @typescript-eslint/no-explicit-any
	const value = raw as Record<string, any>;
	const limits = { ...catalog.limits };
	for (const key of Object.keys(limits) as (keyof typeof limits)[]) {
		// Admins may tighten limits; they can never exceed the protocol ceilings.
		limits[key] = clampLimit(value.limits?.[key], catalog.limits[key], catalog.limits[key]);
	}
	const pick = <T extends string>(candidate: unknown, allowed: readonly T[], fallback: T): T =>
		allowed.includes(candidate as T) ? (candidate as T) : fallback;
	return {
		enabled: value.enabled !== false,
		components: Array.isArray(value.components)
			? value.components.filter((name: unknown) => typeof name === 'string' && name in catalog.components)
			: null,
		limits,
		actions: {
			prompt: pick(value.actions?.prompt, ['off', 'fill', 'fill_or_send'] as const, 'fill'),
			link: pick(value.actions?.link, ['off', 'allowlist', 'confirm', 'allow'] as const, 'confirm'),
			copy: value.actions?.copy !== false,
			forms: value.actions?.forms !== false,
			tools: value.actions?.tools !== false
		},
		resources: {
			images: pick(value.resources?.images, ['off', 'allowlist', 'https'] as const, 'https'),
			domains: Array.isArray(value.resources?.domains)
				? value.resources.domains
						.filter((domain: unknown) => typeof domain === 'string')
						.map((domain: string) => domain.trim().toLowerCase())
						.filter(Boolean)
				: []
		}
	};
};

export const componentAllowed = (policy: GenUIPolicy, type: string) =>
	type in catalog.components && (policy.components === null || policy.components.includes(type));

/** True when the host matches an allowlisted domain or one of its subdomains. */
export const hostAllowed = (host: string, domains: string[]) => {
	const normalized = host.toLowerCase();
	return domains.some((domain) => normalized === domain || normalized.endsWith(`.${domain}`));
};
