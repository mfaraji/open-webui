import type { PropDef } from './catalog';
import { FORBIDDEN_KEYS } from './parse';
import { exprTruthy, safeEvaluate } from './expr';
import { lookupTool } from './refs';
import { isBinding, KEY_RE, sanitizeBound } from './validate';
import type { GenUIPolicy, JsonValue, ToolResult, When } from './types';

export interface BindingContext {
	state: Record<string, JsonValue>;
	data: Record<string, JsonValue>;
	tools: ToolResult[];
	policy: GenUIPolicy;
}

/** RFC 6901 JSON pointer lookup over own properties only. */
export const resolvePointer = (root: unknown, pointer: string | undefined): unknown => {
	if (!pointer) return root;
	let current: unknown = root;
	for (const rawToken of pointer.split('/').slice(1)) {
		const token = rawToken.replace(/~1/g, '/').replace(/~0/g, '~');
		if (FORBIDDEN_KEYS.has(token)) return undefined;
		if (Array.isArray(current)) {
			const index = token === '-' ? current.length - 1 : Number(token);
			if (!Number.isInteger(index)) return undefined;
			current = current.at(index);
		} else if (current && typeof current === 'object' && Object.prototype.hasOwnProperty.call(current, token)) {
			current = (current as Record<string, unknown>)[token];
		} else {
			return undefined;
		}
	}
	return current;
};

export const readBinding = (binding: Record<string, unknown>, ctx: BindingContext): unknown => {
	// Names resolve against state first, then the block's data, so an expression can switch between
	// datasets (unit == 1 ? highF : highC) without the author copying them into state.
	if (typeof binding.$expr === 'string') return safeEvaluate(binding.$expr, { ...ctx.data, ...ctx.state });
	if (typeof binding.$state === 'string') {
		return Object.prototype.hasOwnProperty.call(ctx.state, binding.$state) ? ctx.state[binding.$state] : undefined;
	}
	if (typeof binding.$data === 'string') return resolvePointer(ctx.data, binding.$data);
	if (typeof binding.$tool === 'string') {
		const result = lookupTool(ctx.tools, binding.$tool, typeof binding.call === 'number' ? binding.call : -1);
		return result === undefined ? undefined : resolvePointer(result, binding.path as string | undefined);
	}
	return undefined;
};

const stateText = (value: JsonValue | undefined) => {
	if (value === undefined || value === null) return '';
	if (typeof value === 'object') return JSON.stringify(value);
	return String(value);
};

/** Replace {{key}} with local state values. Only plain state keys are allowed; no expressions. */
export const interpolate = (text: string, state: Record<string, JsonValue>) =>
	text.includes('{{')
		? text.replace(/\{\{\s*([A-Za-z_][A-Za-z0-9_]{0,39})\s*\}\}/g, (_, key: string) =>
				Object.prototype.hasOwnProperty.call(state, key) ? stateText(state[key]) : ''
			)
		: text;

const sameValue = (a: unknown, b: unknown) =>
	a === b || (a !== null && b !== null && typeof a === 'object' && JSON.stringify(a) === JSON.stringify(b));

export const evaluateWhen = (when: When | undefined, state: Record<string, JsonValue>): boolean => {
	if (!when) return true;
	if (typeof when.$expr === 'string') {
		const result = exprTruthy(safeEvaluate(when.$expr, state));
		return when.not ? !result : result;
	}
	if (!when.$state || !KEY_RE.test(when.$state)) return true;
	const value = state[when.$state];
	let result: boolean;
	if ('eq' in when) result = sameValue(value, when.eq);
	else if ('neq' in when) result = !sameValue(value, when.neq);
	else if (when.in) result = when.in.some((candidate) => sameValue(value, candidate));
	else result = Array.isArray(value) ? value.length > 0 : !!value;
	return when.not ? !result : result;
};

/** Resolve one prop: bindings are looked up and re-sanitised, text is interpolated. */
export const resolveProp = (value: unknown, def: PropDef, ctx: BindingContext): unknown => {
	let resolved = value;
	if (isBinding(value)) {
		resolved = sanitizeBound(readBinding(value as Record<string, unknown>, ctx), def, ctx.policy);
	} else if (def.type === 'list' && Array.isArray(value) && def.fields) {
		resolved = value.map((item) => resolveFields(item as Record<string, unknown>, def.fields!, ctx));
	}
	if (def.type === 'text' && typeof resolved === 'string') return interpolate(resolved, ctx.state);
	return resolved;
};

export const resolveFields = (
	item: Record<string, unknown>,
	fields: Record<string, PropDef>,
	ctx: BindingContext
): Record<string, unknown> => {
	const out: Record<string, unknown> = {};
	for (const [key, value] of Object.entries(item)) {
		const def = fields[key];
		// Panel children are rendered (and resolved) by their own Node components.
		out[key] = def && def.type !== 'nodes' ? resolveProp(value, def, ctx) : value;
	}
	return out;
};
