import { catalog, RESERVED_NODE_KEYS, type PropDef } from './catalog';
import { compileExpr, ExprError } from './expr';
import { componentAllowed } from './policy';
import type {
	A11y,
	GenUIAction,
	GenUINode,
	GenUIPolicy,
	GenUIBrief,
	GenUISpec,
	JsonValue,
	ValidationIssue,
	ValidationResult,
	When
} from './types';

export const KEY_RE = /^[A-Za-z_][A-Za-z0-9_]{0,39}$/;
const ID_RE = /^[A-Za-z0-9_-]{1,64}$/;
const TOOL_RE = /^[A-Za-z0-9_.:-]{1,128}$/;
const MAX_ARGS_BYTES = 4096;
const ENUM_ALIASES: Record<string, string> = { left: 'start', right: 'end', middle: 'center', centre: 'center' };
const POINTER_RE = /^(\/([^/~]|~[01])*)*$/;
const DATE_RE =
	/^(\d{4}-\d{2}(-\d{2}([T ]\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:?\d{2})?)?)?|\d{2}:\d{2}(:\d{2})?)$/;
const DATA_IMAGE_RE = /^data:image\/(png|jpeg|gif|webp);base64,[A-Za-z0-9+/=]+$/;
const MAX_SHORT_STRING = 200;
const MAX_OPTIONS = 50;
const MAX_CELLS = 50;

const INVALID = Symbol('invalid');
type Result<T = unknown> = T | typeof INVALID;

const BINDABLE = new Set(['text', 'markdown', 'number', 'boolean', 'strings', 'values', 'rows', 'list', 'options', 'json']);
/** Prop types a calculated ($expr) value may fill: scalars and number/label series. */
const EXPR_TYPES = new Set(['text', 'number', 'boolean', 'strings', 'values']);

const isObject = (value: unknown): value is Record<string, JsonValue> =>
	!!value && typeof value === 'object' && !Array.isArray(value);

export const isBinding = (value: unknown): boolean =>
	isObject(value) && ('$state' in value || '$data' in value || '$tool' in value || '$expr' in value);

/** True for an https URL without embedded credentials. */
export const safeHttpsUrl = (value: unknown): string | null => {
	if (typeof value !== 'string' || value.length > 2048) return null;
	try {
		const url = new URL(value);
		if (url.protocol !== 'https:' || url.username || url.password || !url.hostname) return null;
		return url.toString();
	} catch {
		return null;
	}
};

class Validator {
	issues: ValidationIssue[] = [];
	nodes = 0;
	degraded = 0;
	actionNames = new Set<string>();

	constructor(
		private policy: GenUIPolicy,
		/** Resolved (bound) data must never contain further bindings. */
		private allowBindings = true
	) {}

	get limits() {
		return this.policy.limits;
	}

	error(path: string, message: string) {
		this.issues.push({ path, message, severity: 'error' });
	}

	warn(path: string, message: string) {
		this.issues.push({ path, message, severity: 'warning' });
	}

	expr(source: unknown, path: string): Result<string> {
		try {
			compileExpr(source);
			return source as string;
		} catch (error) {
			this.error(path, error instanceof ExprError ? `Invalid $expr: ${error.message}` : 'Invalid $expr');
			return INVALID;
		}
	}

	binding(value: Record<string, JsonValue>, path: string): Result<Record<string, JsonValue>> {
		const keys = Object.keys(value);
		if ('$expr' in value) {
			if (keys.length !== 1) {
				this.error(path, 'An $expr binding takes no other fields');
				return INVALID;
			}
			const source = this.expr(value.$expr, path);
			return source === INVALID ? INVALID : { $expr: source };
		}
		if ('$state' in value) {
			if (keys.length !== 1 || typeof value.$state !== 'string' || !KEY_RE.test(value.$state)) {
				this.error(path, 'Invalid $state binding');
				return INVALID;
			}
			return { $state: value.$state };
		}
		if ('$data' in value) {
			if (keys.length !== 1 || typeof value.$data !== 'string' || !POINTER_RE.test(value.$data)) {
				this.error(path, 'Invalid $data binding (use a JSON pointer like "/hourly/temp")');
				return INVALID;
			}
			return { $data: value.$data };
		}
		const out: Record<string, JsonValue> = {};
		if (typeof value.$tool !== 'string' || !TOOL_RE.test(value.$tool)) {
			this.error(path, 'Invalid $tool binding');
			return INVALID;
		}
		out.$tool = value.$tool;
		for (const key of keys) {
			if (key === '$tool') continue;
			if (key === 'path' && typeof value.path === 'string' && POINTER_RE.test(value.path)) out.path = value.path;
			else if (key === 'call' && Number.isInteger(value.call)) out.call = value.call;
			else {
				this.error(path, `Invalid $tool binding field "${key}"`);
				return INVALID;
			}
		}
		return out;
	}

	text(value: unknown, path: string, max: number): Result<string | number> {
		if (typeof value === 'number' && Number.isFinite(value)) return value;
		if (typeof value === 'boolean') return String(value);
		if (typeof value !== 'string') {
			this.error(path, 'Expected text');
			return INVALID;
		}
		if (value.length > max) {
			this.warn(path, `Text truncated to ${max} characters`);
			return value.slice(0, max);
		}
		return value;
	}

	number(value: unknown, def: PropDef, path: string): Result<number> {
		const candidate: unknown = typeof value === 'string' && value.trim() !== '' ? Number(value) : value;
		if (typeof candidate !== 'number' || !Number.isFinite(candidate)) {
			this.error(path, 'Expected a number');
			return INVALID;
		}
		let number = candidate;
		if (def.min !== undefined && number < def.min) number = def.min;
		if (def.max !== undefined && number > def.max) number = def.max;
		return number;
	}

	prop(value: unknown, def: PropDef, path: string): Result {
		if (isBinding(value)) {
			if ('$expr' in (value as object) && !EXPR_TYPES.has(def.type)) {
				return this.fail(path, '$expr can only fill text, number, boolean, labels or data values');
			}
			if (this.allowBindings && BINDABLE.has(def.type) && !def.fields?.children) {
				return this.binding(value as Record<string, JsonValue>, path);
			}
			return this.fail(path, 'Binding not allowed here');
		}
		switch (def.type) {
			case 'text':
				return this.text(value, path, this.limits.maxString);
			case 'markdown':
				return this.text(value, path, this.limits.maxMarkdown);
			case 'string':
				return typeof value === 'string' ? value.slice(0, MAX_SHORT_STRING) : this.fail(path, 'Expected a string');
			case 'number':
				return this.number(value, def, path);
			case 'boolean':
				if (typeof value === 'boolean') return value;
				if (value === 'true' || value === 'false') return value === 'true';
				return this.fail(path, 'Expected true or false');
			case 'enum':
				return this.oneOf(value, def.values ?? [], path);
			case 'tone':
				return this.oneOf(value, catalog.tones, path);
			case 'format':
				return this.oneOf(value, catalog.formats, path);
			case 'icon':
				return this.oneOf(value, catalog.icons, path);
			case 'url':
				return safeHttpsUrl(value) ?? this.fail(path, 'Expected an https URL');
			case 'image':
				if (typeof value === 'string' && DATA_IMAGE_RE.test(value) && value.length <= this.limits.maxBytes) {
					return value;
				}
				return safeHttpsUrl(value) ?? this.fail(path, 'Expected an https image URL');
			case 'key':
				return typeof value === 'string' && KEY_RE.test(value) ? value : this.fail(path, 'Invalid state key');
			case 'id':
				return typeof value === 'string' && ID_RE.test(value) ? value : this.fail(path, 'Invalid id');
			case 'date':
				return typeof value === 'string' && DATE_RE.test(value)
					? value
					: this.fail(path, 'Expected an ISO date (YYYY-MM-DD)');
			case 'cols':
				return this.cols(value, path);
			case 'nodes':
				return Array.isArray(value) ? this.nodeList(value, path, 0) : this.fail(path, 'Expected an array of nodes');
			case 'list':
				return this.list(value, def, path);
			case 'strings':
				return this.strings(value, path);
			case 'values':
				return this.values(value, path);
			case 'rows':
				return this.rows(value, path);
			case 'options':
				return this.options(value, path);
			case 'events':
				return this.events(value, def, path);
			case 'json':
				return value as JsonValue;
			case 'tool':
				return typeof value === 'string' && TOOL_RE.test(value) ? value : this.fail(path, 'Invalid tool name');
			case 'args':
				return this.args(value, path);
			default:
				return this.fail(path, `Unsupported prop type ${def.type}`);
		}
	}

	fail(path: string, message: string): typeof INVALID {
		this.error(path, message);
		return INVALID;
	}

	oneOf(value: unknown, allowed: string[], path: string): Result<string> {
		if (typeof value === 'string' && allowed.includes(value)) return value;
		// Physical alignment words models often use for the logical (RTL-safe) values.
		const alias = typeof value === 'string' && Object.prototype.hasOwnProperty.call(ENUM_ALIASES, value) ? ENUM_ALIASES[value] : null;
		if (alias && allowed.includes(alias)) return alias;
		return this.fail(path, `Expected one of: ${allowed.slice(0, 12).join(', ')}`);
	}

	cols(value: unknown, path: string): Result {
		const valid = (n: unknown) => Number.isInteger(n) && (n as number) >= 1 && (n as number) <= 6;
		if (valid(value)) return value;
		if (isObject(value)) {
			const out: Record<string, number> = {};
			for (const [key, n] of Object.entries(value)) {
				if (!['base', 'sm', 'md', 'lg'].includes(key) || !valid(n)) return this.fail(path, 'Invalid cols');
				out[key] = n as number;
			}
			return out;
		}
		return this.fail(path, 'Expected cols 1-6 or {base,sm,md,lg}');
	}

	list(value: unknown, def: PropDef, path: string): Result {
		if (!Array.isArray(value)) return this.fail(path, 'Expected an array');
		const max = Math.min(def.maxItems ?? this.limits.maxListItems, this.limits.maxListItems);
		if (value.length > max) this.warn(path, `Only the first ${max} items are shown`);
		const items: Record<string, unknown>[] = [];
		value.slice(0, max).forEach((item, index) => {
			const itemPath = `${path}[${index}]`;
			if (!isObject(item)) {
				this.error(itemPath, 'Expected an object');
				return;
			}
			const out = this.fields(item, def.fields ?? {}, itemPath);
			if (out !== INVALID) items.push(out);
		});
		return items;
	}

	fields(value: Record<string, unknown>, fields: Record<string, PropDef>, path: string): Result<Record<string, unknown>> {
		const out: Record<string, unknown> = {};
		for (const [key, raw] of Object.entries(value)) {
			const def = fields[key];
			if (!def) {
				this.warn(`${path}.${key}`, 'Unknown field ignored');
				continue;
			}
			const result = this.prop(raw, def, `${path}.${key}`);
			if (result !== INVALID) out[key] = result;
		}
		for (const [key, def] of Object.entries(fields)) {
			if (def.required && !(key in out)) {
				this.error(`${path}.${key}`, 'Required field missing');
				return INVALID;
			}
		}
		return out;
	}

	strings(value: unknown, path: string): Result {
		if (!Array.isArray(value)) return this.fail(path, 'Expected an array of labels');
		if (value.length > this.limits.maxPoints) this.warn(path, 'Labels truncated');
		return value
			.slice(0, this.limits.maxPoints)
			.map((item) => (typeof item === 'string' ? item.slice(0, MAX_SHORT_STRING) : item === null ? '' : String(item)));
	}

	/** Tool arguments: small JSON objects; strings may carry {{key}} templates. */
	args(value: unknown, path: string): Result {
		if (!isObject(value)) return this.fail(path, 'Expected an object of tool arguments');
		const text = JSON.stringify(value);
		if (text.length > MAX_ARGS_BYTES) return this.fail(path, 'Tool arguments are too large');
		const depth = (item: unknown, level: number): number =>
			item && typeof item === 'object'
				? 1 + Math.max(0, ...Object.values(item as object).map((child) => depth(child, level + 1)))
				: 0;
		if (depth(value, 0) > 3) return this.fail(path, 'Tool arguments are nested too deeply');
		return JSON.parse(text) as JsonValue;
	}

	values(value: unknown, path: string): Result {
		if (!Array.isArray(value)) return this.fail(path, 'Expected an array of numbers');
		if (value.length > this.limits.maxPoints) this.warn(path, 'Data points truncated');
		const toNumber = (n: unknown) => {
			const number = typeof n === 'string' && n.trim() !== '' ? Number(n) : n;
			return typeof number === 'number' && Number.isFinite(number) ? number : null;
		};
		return value.slice(0, this.limits.maxPoints).map((item) =>
			Array.isArray(item) && item.length === 2 ? [toNumber(item[0]), toNumber(item[1])] : toNumber(item)
		);
	}

	cell(value: unknown): JsonValue {
		if (value === null || typeof value === 'boolean') return value;
		if (typeof value === 'number') return Number.isFinite(value) ? value : null;
		if (typeof value === 'string') return value.slice(0, this.limits.maxString);
		return JSON.stringify(value).slice(0, MAX_SHORT_STRING);
	}

	rows(value: unknown, path: string): Result {
		if (!Array.isArray(value)) return this.fail(path, 'Expected an array of rows');
		if (value.length > this.limits.maxRows) this.warn(path, `Only the first ${this.limits.maxRows} rows are kept`);
		return value.slice(0, this.limits.maxRows).map((row) => {
			const cells = Array.isArray(row) ? row : isObject(row) ? Object.values(row) : [row];
			return cells.slice(0, MAX_CELLS).map((cell) => this.cell(cell));
		});
	}

	options(value: unknown, path: string): Result {
		if (!Array.isArray(value)) return this.fail(path, 'Expected an array of options');
		const out: { label: string; value: string }[] = [];
		for (const option of value.slice(0, MAX_OPTIONS)) {
			if (typeof option === 'string' || typeof option === 'number') {
				out.push({ label: String(option), value: String(option) });
			} else if (isObject(option) && option.value !== undefined && option.value !== null) {
				const optionValue = String(option.value).slice(0, MAX_SHORT_STRING);
				const label = typeof option.label === 'string' ? option.label.slice(0, MAX_SHORT_STRING) : optionValue;
				out.push({ label, value: optionValue });
			}
		}
		return out.length ? out : this.fail(path, 'No valid options');
	}

	events(value: unknown, def: PropDef, path: string): Result {
		if (!isObject(value)) return this.fail(path, 'Expected {"event": "actionName"}');
		const out: Record<string, string> = {};
		for (const [event, action] of Object.entries(value)) {
			if (!(def.values ?? []).includes(event)) {
				this.warn(`${path}.${event}`, 'Unsupported event ignored');
			} else if (typeof action !== 'string' || !this.actionNames.has(action)) {
				this.warn(`${path}.${event}`, `Unknown or disallowed action "${String(action)}"`);
			} else {
				out[event] = action;
			}
		}
		return out;
	}

	when(value: unknown, path: string): When | null {
		if (isObject(value) && '$expr' in value) {
			const source = this.expr(value.$expr, path);
			if (source === INVALID) return null;
			return value.not === true ? { $expr: source, not: true } : { $expr: source };
		}
		if (!isObject(value) || typeof value.$state !== 'string' || !KEY_RE.test(value.$state)) {
			this.warn(path, 'Invalid when condition ignored');
			return null;
		}
		const out: When = { $state: value.$state };
		if ('eq' in value) out.eq = value.eq;
		if ('neq' in value) out.neq = value.neq;
		if (Array.isArray(value.in)) out.in = value.in.slice(0, MAX_OPTIONS);
		if (value.not === true) out.not = true;
		return out;
	}

	a11y(value: unknown): A11y | null {
		if (!isObject(value)) return null;
		const out: A11y = {};
		if (typeof value.label === 'string') out.label = value.label.slice(0, MAX_SHORT_STRING);
		if (typeof value.description === 'string') out.description = value.description.slice(0, 500);
		if (value.live === 'polite' || value.live === 'off') out.live = value.live;
		return out;
	}

	nodeList(value: unknown[], path: string, depth: number): GenUINode[] {
		const out: GenUINode[] = [];
		value.forEach((child, index) => {
			const node = this.node(child, `${path}[${index}]`, depth);
			if (node) out.push(node);
		});
		return out;
	}

	/** Degrade an unusable node to its valid children or to a text node, so content survives. */
	degrade(value: Record<string, unknown>, path: string, depth: number): GenUINode | null {
		this.degraded++;
		const children = Array.isArray(value.children) ? this.nodeList(value.children, `${path}.children`, depth + 1) : [];
		if (children.length) return { type: 'stack', children };
		for (const key of ['text', 'value', 'label', 'title']) {
			const text = value[key];
			if (typeof text === 'string' || typeof text === 'number') {
				return { type: 'text', value: String(text).slice(0, this.limits.maxString) };
			}
		}
		return null;
	}

	node(value: unknown, path: string, depth: number): GenUINode | null {
		if (!isObject(value) || typeof value.type !== 'string') {
			this.error(path, 'Expected a node with a "type"');
			this.degraded++;
			return null;
		}
		if (depth >= this.limits.maxDepth) {
			this.error(path, `Nesting deeper than ${this.limits.maxDepth} levels`);
			this.degraded++;
			return null;
		}
		if (++this.nodes > this.limits.maxNodes) {
			if (this.nodes === this.limits.maxNodes + 1) this.error(path, `More than ${this.limits.maxNodes} nodes`);
			this.degraded++;
			return null;
		}
		const type = value.type.trim();
		const def = catalog.components[type];
		const allowed =
			!!def && componentAllowed(this.policy, type) && ((type !== 'form' && type !== 'questions') || this.policy.actions.forms);
		if (!allowed) {
			this.warn(path, def ? `Component "${type}" is disabled` : `Unknown component "${type}"`);
			return this.degrade(value, path, depth);
		}

		const node: GenUINode = { type };
		if (value.id !== undefined) {
			if (typeof value.id === 'string' && ID_RE.test(value.id)) node.id = value.id;
			else this.warn(`${path}.id`, 'Invalid id ignored');
		}
		if (value.when !== undefined) {
			const when = this.when(value.when, `${path}.when`);
			if (when) node.when = when;
		}
		if (value.a11y !== undefined) {
			const a11y = this.a11y(value.a11y);
			if (a11y) node.a11y = a11y;
		}
		if (value.hide === 'narrow' || value.hide === 'wide') node.hide = value.hide;
		if (Number.isInteger(value.span) && (value.span as number) >= 1 && (value.span as number) <= 6) {
			node.span = value.span as number;
		}
		if (def.children) {
			node.children = Array.isArray(value.children)
				? this.nodeList(value.children, `${path}.children`, depth + 1)
				: [];
		} else if (value.children !== undefined) {
			this.warn(`${path}.children`, `"${type}" does not take children`);
		}

		let missing = false;
		for (const [key, raw] of Object.entries(value)) {
			if (RESERVED_NODE_KEYS.has(key)) continue;
			const propDef = def.props[key];
			if (!propDef) {
				this.warn(`${path}.${key}`, `Unknown prop "${key}" ignored`);
				continue;
			}
			// Nested node lists (tabs) count toward depth like children do.
			const result =
				propDef.type === 'list' && propDef.fields?.children
					? this.panels(raw, propDef, `${path}.${key}`, depth + 1)
					: this.prop(raw, propDef, `${path}.${key}`);
			if (result !== INVALID) node[key] = result;
		}
		for (const [key, propDef] of Object.entries(def.props)) {
			if (propDef.required && !(key in node)) {
				if (propDef.type === 'events') continue; // controls without a usable action render disabled
				this.error(`${path}.${key}`, `Required prop "${key}" missing or invalid`);
				missing = true;
			}
		}
		return missing ? this.degrade(value, path, depth) : node;
	}

	panels(value: unknown, def: PropDef, path: string, depth: number): Result {
		if (!Array.isArray(value)) return this.fail(path, 'Expected an array');
		const max = def.maxItems ?? this.limits.maxListItems;
		const panels: Record<string, unknown>[] = [];
		value.slice(0, max).forEach((item, index) => {
			const itemPath = `${path}[${index}]`;
			if (!isObject(item)) return this.error(itemPath, 'Expected an object');
			const { children, ...rest } = item;
			const fields = { ...(def.fields ?? {}) };
			delete fields.children;
			const out = this.fields(rest, fields, itemPath);
			if (out === INVALID) return;
			out.children = Array.isArray(children) ? this.nodeList(children, `${itemPath}.children`, depth + 1) : [];
			panels.push(out);
		});
		return panels.length ? panels : this.fail(path, 'No valid panels');
	}

	action(value: unknown, path: string): GenUIAction | null {
		if (!isObject(value) || typeof value.type !== 'string' || !(value.type in catalog.actions)) {
			this.warn(path, 'Unknown action type');
			return null;
		}
		const { actions } = this.policy;
		const disabled =
			(value.type === 'prompt' && actions.prompt === 'off') ||
			(value.type === 'link' && actions.link === 'off') ||
			(value.type === 'copy' && !actions.copy) ||
			(value.type === 'tool' && (!actions.tools || actions.prompt === 'off'));
		if (disabled) {
			this.warn(path, `Action type "${value.type}" is disabled`);
			return null;
		}
		const { type, ...props } = value;
		const out = this.fields(props, catalog.actions[type as string].props, path);
		if (out === INVALID) return null;
		// A tool request whose arguments were dropped would ask for something else entirely.
		if (type === 'tool' && props.args !== undefined && out.args === undefined) return null;
		return { type, ...out } as GenUIAction;
	}

	spec(raw: JsonValue): GenUISpec | null {
		if (!isObject(raw)) {
			this.error('', 'UI block must be a JSON object');
			return null;
		}
		if (raw.v === undefined) {
			this.error('v', 'Missing protocol version "v"');
			return null;
		}
		if (raw.v !== catalog.version) {
			this.error('v', `Unsupported protocol version ${JSON.stringify(raw.v)}`);
			return null;
		}

		const state: Record<string, JsonValue> = {};
		if (isObject(raw.state)) {
			for (const [key, value] of Object.entries(raw.state).slice(0, this.limits.maxStateKeys)) {
				if (KEY_RE.test(key)) state[key] = value;
				else this.warn(`state.${key}`, 'Invalid state key ignored');
			}
		}
		const data = isObject(raw.data) ? raw.data : {};

		const actions: Record<string, GenUIAction> = {};
		if (isObject(raw.actions)) {
			for (const [name, value] of Object.entries(raw.actions).slice(0, this.limits.maxActions)) {
				if (!KEY_RE.test(name)) {
					this.warn(`actions.${name}`, 'Invalid action name ignored');
					continue;
				}
				const action = this.action(value, `actions.${name}`);
				if (action) {
					actions[name] = action;
					this.actionNames.add(name);
				}
			}
		}

		// Lenient envelope: a top-level node with "v" is accepted as its own root.
		let rootValue: unknown = raw.root;
		if (rootValue === undefined && typeof raw.type === 'string') {
			const node: Record<string, JsonValue> = {};
			for (const [key, value] of Object.entries(raw)) {
				if (!['v', 'title', 'brief', 'state', 'data', 'actions'].includes(key)) node[key] = value;
			}
			rootValue = node;
		}
		const root = this.node(rootValue, 'root', 0);
		if (!root) {
			this.error('root', 'No renderable root node');
			return null;
		}
		const spec: GenUISpec = { v: catalog.version, state, data, actions, root };
		if (typeof raw.title === 'string') spec.title = raw.title.slice(0, MAX_SHORT_STRING);
		const brief = this.brief(raw.brief);
		if (brief) spec.brief = brief;
		return spec;
	}

	/** The optional briefing summary: plain values only, since the host renders it outside the view. */
	brief(value: unknown): GenUIBrief | null {
		if (value === undefined) return null;
		if (!isObject(value)) {
			this.warn('brief', 'Expected an object; brief ignored');
			return null;
		}
		const plain = new Validator(this.policy, false);
		const brief = plain.fields(value, catalog.brief.props, 'brief');
		this.issues.push(...plain.issues.map((issue) => ({ ...issue, severity: 'warning' as const })));
		const items = brief === INVALID ? [] : ((brief.items as GenUIBrief['items'] | undefined) ?? []);
		if (!items.length) return null;
		return { ...(brief as Omit<GenUIBrief, 'items'>), items };
	}
}

/**
 * Sanitise a value produced by a binding (state, spec data or tool output) against the prop it
 * fills. Bound data is untrusted, so it goes through the same checks as inline values.
 */
export const sanitizeBound = (value: unknown, def: PropDef, policy: GenUIPolicy): unknown => {
	const result = new Validator(policy, false).prop(value, def, '');
	return result === INVALID ? undefined : result;
};

/** Validate and normalise a parsed spec into fresh, policy-conformant objects. */
export const validateSpec = (raw: JsonValue, policy: GenUIPolicy): ValidationResult => {
	const validator = new Validator(policy);
	const spec = validator.spec(raw);
	return { ok: spec !== null, spec, issues: validator.issues, degraded: validator.degraded };
};
