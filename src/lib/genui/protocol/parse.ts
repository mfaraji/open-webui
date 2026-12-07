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
		const repaired = repairClosers(trimmed);
		try {
			if (repaired === null) throw error;
			parsed = JSON.parse(repaired);
		} catch {
			throw new GenUIParseError(`Invalid JSON: ${(error as Error).message}`);
		}
	}
	return rebuild(parsed, 0);
};

/**
 * Rebuild the trailing run of closing brackets from the bracket stack. Long generated specs
 * sometimes end with one bracket too many, too few or misordered. Mirrors repair_closers in
 * genui/validator.py; the result is validated like any input, so a wrong guess can only fail.
 */
export const repairClosers = (text: string): string | null => {
	let core = text.trimEnd();
	// Only when the model finished the block: a truncated body is never "completed".
	if (!core.endsWith('}') && !core.endsWith(']')) return null;
	while (core && ']} \n\r\t'.includes(core[core.length - 1])) core = core.slice(0, -1);
	const stack: string[] = [];
	let inString = false;
	let escaped = false;
	for (const ch of core) {
		if (inString) {
			if (escaped) escaped = false;
			else if (ch === '\\') escaped = true;
			else if (ch === '"') inString = false;
		} else if (ch === '"') inString = true;
		else if (ch === '{' || ch === '[') stack.push(ch === '{' ? '}' : ']');
		else if (ch === '}' || ch === ']') {
			if (stack.pop() !== ch) return null;
		}
	}
	if (inString || !stack.length) return null;
	const repaired = core + stack.reverse().join('');
	return repaired === text.trim() ? null : repaired;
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
