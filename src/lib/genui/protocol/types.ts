import type { Limits } from './catalog';

export type JsonPrimitive = string | number | boolean | null;
export type JsonValue = JsonPrimitive | JsonValue[] | { [key: string]: JsonValue };

/** A value read at render time instead of written inline by the model. */
export type Binding =
	| { $state: string }
	| { $data: string }
	| { $tool: string; path?: string; call?: number };

/** Bounded show/hide condition; there is deliberately no expression language. */
export interface When {
	$state?: string;
	/** Calculated condition (protocol/expr.ts). */
	$expr?: string;
	eq?: JsonValue;
	neq?: JsonValue;
	in?: JsonValue[];
	not?: boolean;
}

export interface A11y {
	label?: string;
	description?: string;
	live?: 'off' | 'polite';
}

export interface GenUINode {
	type: string;
	id?: string;
	when?: When;
	a11y?: A11y;
	hide?: 'narrow' | 'wide';
	span?: number;
	children?: GenUINode[];
	[prop: string]: unknown;
}

export interface GenUIAction {
	type: string;
	[prop: string]: unknown;
}

/** Scan-first summary of a briefing; the host renders it above the answer (catalog `brief`). */
export interface GenUIBrief {
	updated?: string;
	items: { headline: string; why: string; source?: string }[];
}

export interface GenUISpec {
	v: number;
	title?: string;
	brief?: GenUIBrief;
	state: Record<string, JsonValue>;
	data: Record<string, JsonValue>;
	actions: Record<string, GenUIAction>;
	root: GenUINode;
}

export interface ValidationIssue {
	path: string;
	message: string;
	severity: 'error' | 'warning';
}

export interface ValidationResult {
	ok: boolean;
	spec: GenUISpec | null;
	issues: ValidationIssue[];
	/** Nodes removed or degraded while normalising. */
	degraded: number;
}

export type LinkMode = 'off' | 'allowlist' | 'confirm' | 'allow';
export type ImageMode = 'off' | 'allowlist' | 'https';
export type PromptMode = 'off' | 'fill' | 'fill_or_send';

/** Admin policy as served to clients by GET /api/v1/genui/config. */
export interface GenUIPolicy {
	enabled: boolean;
	/** Allowed component names; null means all catalogued components. */
	components: string[] | null;
	limits: Limits;
	actions: {
		prompt: PromptMode;
		link: LinkMode;
		copy: boolean;
		forms: boolean;
		tools: boolean;
	};
	resources: {
		images: ImageMode;
		domains: string[];
	};
}

export interface ToolResult {
	name: string;
	callId: string;
	value: JsonValue;
}

/**
 * Props after binding resolution and re-validation (see Node.svelte). Values are already
 * sanitised against the catalog, so components read them without further narrowing.
 */
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export type ResolvedProps = Record<string, any>;

/** A Svelte component constructor supplied by the host (legacy and runes components alike). */
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export type HostComponent = any;
