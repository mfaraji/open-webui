import { get, writable, type Writable } from 'svelte/store';

import { interpolate, resolveProp, type BindingContext } from './protocol/bindings';
import { catalog } from './protocol/catalog';
import { hostAllowed } from './protocol/policy';
import type { GenUIAction, GenUIPolicy, GenUISpec, HostComponent, JsonValue, ToolResult } from './protocol/types';

/** Everything the renderer needs from the hosting app; keeps src/lib/genui free of app imports. */
export interface GenUIHost {
	t(key: string, vars?: Record<string, unknown>): string;
	locale(): string;
	/** Put text into the chat composer without sending it. */
	fillPrompt(text: string): void;
	/** Send text as a new user message. Only called after the user confirmed it. */
	submitPrompt(text: string): void;
	copy(text: string): Promise<void>;
	notify(message: string, kind?: 'success' | 'error' | 'info'): void;
	openUrl(url: string): void;
	/** Host components: Markdown renderer and the confirmation dialog. */
	components: { Markdown?: HostComponent; ConfirmDialog?: HostComponent };
}

export interface ConfirmRequest {
	title: string;
	message: string;
	confirmLabel?: string;
}

export interface GenUIRuntime {
	spec: GenUISpec;
	policy: GenUIPolicy;
	host: GenUIHost;
	tools: ToolResult[];
	interactive: boolean;
	state: Writable<Record<string, JsonValue>>;
	/** Node component, provided through context to avoid import cycles in layout components. */
	Node: HostComponent;
	context(state: Record<string, JsonValue>): BindingContext;
	canRun(name: string | undefined): boolean;
	run(name: string | undefined): Promise<void>;
	openLink(url: string): Promise<void>;
	imageAllowed(src: string): boolean;
	setState(key: string, value: JsonValue): void;
}

const MAX_PROMPT = 4000;

/** Show text verbatim inside the Markdown-rendering confirm dialog. */
export const verbatim = (text: string) => {
	const longest = Math.max(2, ...(text.match(/`+/g) ?? []).map((run) => run.length));
	const fence = '`'.repeat(longest + 1);
	return `${fence}text\n${text}\n${fence}`;
};

const clone = <T>(value: T): T => JSON.parse(JSON.stringify(value));

export const createRuntime = (options: {
	spec: GenUISpec;
	policy: GenUIPolicy;
	host: GenUIHost;
	tools: ToolResult[];
	interactive: boolean;
	Node: HostComponent;
	confirm: (request: ConfirmRequest) => Promise<boolean>;
}): GenUIRuntime => {
	const { spec, policy, host, tools, interactive, confirm } = options;
	const initialState = clone(spec.state);
	const state = writable<Record<string, JsonValue>>(clone(initialState));
	const t = host.t.bind(host);

	const context = (current: Record<string, JsonValue>): BindingContext => ({
		state: current,
		data: spec.data,
		tools,
		policy
	});

	const actionText = (action: GenUIAction, key: string) => {
		const def = catalog.actions[action.type]?.props[key];
		if (!def || action[key] === undefined) return '';
		const value = resolveProp(action[key], def, context(get(state)));
		return value === undefined || value === null ? '' : String(value);
	};

	/** Local-only actions stay available in read-only views (shared chats, previews). */
	const LOCAL_ACTIONS = new Set(['setState', 'reset', 'copy']);

	const canRun = (name: string | undefined) => {
		const action = name ? spec.actions[name] : undefined;
		if (!action) return false;
		if (!interactive && !LOCAL_ACTIONS.has(action.type)) return false;
		if (action.type === 'prompt') return policy.actions.prompt !== 'off';
		if (action.type === 'link') return policy.actions.link !== 'off';
		if (action.type === 'copy') return policy.actions.copy;
		return true;
	};

	const linkHostAllowed = (url: string) => {
		try {
			return hostAllowed(new URL(url).hostname, policy.resources.domains);
		} catch {
			return false;
		}
	};

	const openLink = async (url: string) => {
		const mode = policy.actions.link;
		if (!interactive || mode === 'off' || !url.startsWith('https://')) return;
		if (mode === 'allowlist' && !linkHostAllowed(url)) {
			host.notify(t('This link is blocked by the administrator.'), 'error');
			return;
		}
		if (mode === 'confirm' && !linkHostAllowed(url)) {
			const ok = await confirm({
				title: t('Open external link?'),
				message: verbatim(url),
				confirmLabel: t('Open')
			});
			if (!ok) return;
		}
		host.openUrl(url);
	};

	const setState = (key: string, value: JsonValue) => {
		state.update((current) => ({ ...current, [key]: value }));
	};

	const run = async (name: string | undefined) => {
		if (!name || !canRun(name)) return;
		const action = spec.actions[name];

		// Model-declared confirmation for anything the model considers sensitive.
		const confirmText = actionText(action, 'confirm');
		if (confirmText && action.type !== 'prompt') {
			const ok = await confirm({ title: t('Please confirm'), message: confirmText });
			if (!ok) return;
		}

		switch (action.type) {
			case 'prompt': {
				const text = actionText(action, 'text').trim().slice(0, MAX_PROMPT);
				if (!text) return;
				if (action.send === true && policy.actions.prompt === 'fill_or_send') {
					// Sending always shows the exact text first; the button label may not match it.
					const ok = await confirm({
						title: confirmText || t('Send this message?'),
						message: verbatim(text),
						confirmLabel: t('Send')
					});
					if (ok) host.submitPrompt(text);
				} else {
					host.fillPrompt(text);
				}
				return;
			}
			case 'setState': {
				const def = catalog.actions.setState.props.value;
				const value = resolveProp(action.value, def, context(get(state)));
				if (typeof action.key === 'string') setState(action.key, (value ?? null) as JsonValue);
				return;
			}
			case 'reset':
				state.set(clone(initialState));
				return;
			case 'link':
				if (typeof action.url === 'string') await openLink(action.url);
				return;
			case 'copy': {
				const text = actionText(action, 'text');
				if (!text) return;
				try {
					await host.copy(text);
					host.notify(t('Copied to clipboard'), 'success');
				} catch {
					host.notify(t('Could not copy'), 'error');
				}
				return;
			}
		}
	};

	const imageAllowed = (src: string) => {
		const mode = policy.resources.images;
		if (mode === 'off') return false;
		if (src.startsWith('data:image/')) return true;
		if (!src.startsWith('https://')) return false;
		return mode === 'https' || linkHostAllowed(src);
	};

	return {
		spec,
		policy,
		host,
		tools,
		interactive,
		state,
		Node: options.Node,
		context,
		canRun,
		run,
		openLink,
		imageAllowed,
		setState
	};
};

export { interpolate };
