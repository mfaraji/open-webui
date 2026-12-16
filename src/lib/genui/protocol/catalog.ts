// The catalog is shared with the backend (prompt builder + Python validator); keep one source of truth.
import catalogJson from '../../../../backend/open_webui/genui/catalog_v1.json';

export type PropType =
	| 'text'
	| 'markdown'
	| 'string'
	| 'number'
	| 'boolean'
	| 'enum'
	| 'tone'
	| 'format'
	| 'icon'
	| 'url'
	| 'image'
	| 'key'
	| 'id'
	| 'cols'
	| 'date'
	| 'nodes'
	| 'list'
	| 'strings'
	| 'values'
	| 'rows'
	| 'options'
	| 'events'
	| 'json'
	| 'when'
	| 'a11y'
	| 'tool'
	| 'args';

export interface PropDef {
	type: PropType;
	required?: boolean;
	values?: string[];
	min?: number;
	max?: number;
	maxItems?: number;
	fields?: Record<string, PropDef>;
	desc?: string;
}

export interface ComponentDef {
	category: 'layout' | 'data' | 'content' | 'input';
	desc: string;
	children: boolean;
	props: Record<string, PropDef>;
}

export interface ActionDef {
	desc: string;
	props: Record<string, PropDef>;
}

export interface Limits {
	maxBytes: number;
	maxNodes: number;
	maxDepth: number;
	maxString: number;
	maxMarkdown: number;
	maxRows: number;
	maxPoints: number;
	maxListItems: number;
	maxActions: number;
	maxStateKeys: number;
	maxBlocksPerMessage: number;
}

export interface Catalog {
	version: number;
	fence: string;
	limits: Limits;
	tones: string[];
	formats: string[];
	icons: string[];
	common: Record<string, PropDef>;
	components: Record<string, ComponentDef>;
	/** Envelope field for news/status briefings (see GenUIBrief). */
	brief: ActionDef;
	actions: Record<string, ActionDef>;
}

export const catalog = catalogJson as unknown as Catalog;

export const PROTOCOL_VERSION = catalog.version;
export const FENCE_LANG = catalog.fence;
export const COMPONENT_NAMES = Object.keys(catalog.components);
export const ACTION_NAMES = Object.keys(catalog.actions);

/** Keys every node may carry in addition to its component props. */
export const RESERVED_NODE_KEYS = new Set(['type', 'children', ...Object.keys(catalog.common)]);
