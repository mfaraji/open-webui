import type { JsonValue } from './types';

export const FORBIDDEN_KEYS = new Set(['__proto__', 'constructor', 'prototype']);

export class GenUIParseError extends Error {}

/** UTF-8 byte length without allocating an encoder per call. */
export const byteLength = (text: string) => {
	let bytes = 0;
	for (let i = 0; i < text.length; i++) {
		const code = text.charCodeAt(i);
		if (code < 0x80) bytes += 1;
		else if (code < 0x800) bytes += 2;
		else if (code >= 0xd800 && code <= 0xdbff) {
			bytes += 4;
			i++;
		} else bytes += 3;
	}
	return bytes;
};

/**
 * Parse model output as JSON and rebuild it into fresh plain objects, rejecting prototype keys.
 * Throws GenUIParseError with a readable message on any failure.
 */
export const parseSpecText = (text: string, maxBytes: number): JsonValue => {
	const trimmed = text.trim();
	if (!trimmed) throw new GenUIParseError('Empty UI block');
	if (byteLength(trimmed) > maxBytes) throw new GenUIParseError(`UI block exceeds ${maxBytes} bytes`);
	let parsed: unknown;
	try {
		parsed = JSON.parse(trimmed);
	} catch (error) {
		throw new GenUIParseError(`Invalid JSON: ${(error as Error).message}`);
	}
	return rebuild(parsed, 0);
};

const MAX_JSON_DEPTH = 64;

const rebuild = (value: unknown, depth: number): JsonValue => {
	if (depth > MAX_JSON_DEPTH) throw new GenUIParseError('UI block is nested too deeply');
	if (value === null || typeof value === 'string' || typeof value === 'boolean') return value;
	if (typeof value === 'number') {
		if (!Number.isFinite(value)) throw new GenUIParseError('Non-finite number');
		return value;
	}
	if (Array.isArray(value)) return value.map((item) => rebuild(item, depth + 1));
	if (typeof value === 'object') {
		const out: Record<string, JsonValue> = {};
		for (const key of Object.keys(value as object)) {
			if (FORBIDDEN_KEYS.has(key)) throw new GenUIParseError(`Forbidden key "${key}"`);
			out[key] = rebuild((value as Record<string, unknown>)[key], depth + 1);
		}
		return out;
	}
	throw new GenUIParseError('Unsupported JSON value');
};
