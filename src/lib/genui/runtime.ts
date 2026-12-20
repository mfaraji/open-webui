import { get, writable, type Writable } from 'svelte/store';

import { interpolate, resolveProp, type BindingContext } from './protocol/bindings';
import { catalog } from './protocol/catalog';
import { hostAllowed } from './protocol/policy';
import type { GenUIAction, GenUIPolicy, GenUISpec, HostComponent, JsonValue, ToolResult } from './protocol/types';

/** Everything the renderer needs from the hosting app; keeps src/lib/genui free of app imports. */
export interface GenUIHost {
	t(key: string, vars?: Record<string, unknown>): string;
	locale(): string;
	/** Reading direction of a piece of text; the host's own direction when it has no letters. Optional: unset means "auto". */
	direction?(text: string): 'ltr' | 'rtl';
	/** Put text into the chat composer without sending it. */
	fillPrompt(text: string): void;
	/** Send text as a new user message. Only called after the user confirmed it. */
	submitPrompt(text: string): void;
	/**
	 * Send the user's own answers as a new user message and report the outcome: 'sent', 'busy'
	 * (a reply is still being written) or 'failed'. Optional: without it answers are sent unconfirmed.
	 */
	sendMessage?(text: string): Promise<'sent' | 'busy' | 'failed'>;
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
	/** Whether a questionnaire may send its answers from this view. */
	canSendAnswers(): boolean;
	sendAnswers(text: string): Promise<'sent' | 'busy' | 'failed'>;
}

const MAX_PROMPT = 4000;

/** Show text verbatim inside the Markdown-rendering confirm dialog. */
export const verbatim = (text: string) => {
	const longest = Math.max(2, ...(text.match(/`+/g) ?? []).map((run) => run.length));
	const fence = '`'.repeat(longest + 1);
	return `${fence}text\n${text}\n${fence}`;
};

const clone = <T>(value: T): T => JSON.parse(JSON.stringify(value));

/** The machine-readable line a tool request appends to its chat message (see genui/prompt.py). */
export const toolDirective = (tool: string, args: JsonValue) => `[tool: ${tool} ${JSON.stringify(args)}]`;

/** Fill {{key}} templates in tool arguments; a value that is exactly "{{key}}" keeps the state type. */
export const fillArgs = (value: JsonValue, state: Record<string, JsonValue>): JsonValue => {
	if (typeof value === 'string') {
		const whole = /^\{\{\s*([A-Za-z_][A-Za-z0-9_]{0,39})\s*\}\}$/.exec(value);
		if (whole) return Object.prototype.hasOwnProperty.call(state, whole[1]) ? state[whole[1]] : null;
		return interpolate(value, state);
	}
	if (Array.isArray(value)) return value.map((item) => fillArgs(item, state));
	if (value && typeof value === 'object') {
		return Object.fromEntries(Object.entries(value).map(([key, item]) => [key, fillArgs(item, state)]));
	}
	return value;
};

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
		if (action.type === 'tool') return policy.actions.tools && policy.actions.prompt !== 'off';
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

	/**
	 * Prompts and tool requests only ever reach the model as an ordinary chat message: filled
	 * into the composer, or (when the admin allows it) sent after the user confirms the exact text.
	 */
	const sendOrFill = async (text: string, send: boolean, confirmText: string) => {
		if (!text) return;
		if (send && policy.actions.prompt === 'fill_or_send') {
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
	};

	const run = async (name: string | undefined) => {
		if (!name || !canRun(name)) return;
		const action = spec.actions[name];

		// Model-declared confirmation for anything the model considers sensitive.
		const confirmText = actionText(action, 'confirm');
		if (confirmText && action.type !== 'prompt' && action.type !== 'tool') {
			const ok = await confirm({ title: t('Please confirm'), message: confirmText });
			if (!ok) return;
		}

		switch (action.type) {
			case 'prompt':
				await sendOrFill(actionText(action, 'text').trim().slice(0, MAX_PROMPT), action.send === true, confirmText);
				return;
			case 'tool': {
				const text = actionText(action, 'text').trim();
				if (!text || typeof action.tool !== 'string') return;
				const args = fillArgs((action.args ?? {}) as JsonValue, get(state));
				const message = `${text}\n\n${toolDirective(action.tool, args)}`.slice(0, MAX_PROMPT);
				await sendOrFill(message, action.send === true, confirmText);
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

	// A questionnaire sends only what the user chose or typed, so it needs no confirmation; the
	// admin can still turn it off with forms or prompt actions.
	const canSendAnswers = () => interactive && policy.actions.forms && policy.actions.prompt !== 'off';

	const sendAnswers = async (text: string): Promise<'sent' | 'busy' | 'failed'> => {
		const message = text.trim().slice(0, MAX_PROMPT);
		if (!message || !canSendAnswers()) return 'failed';
		if (!host.sendMessage) {
			host.submitPrompt(message);
			return 'sent';
		}
		try {
			return await host.sendMessage(message);
		} catch {
			return 'failed';
		}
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
		setState,
		canSendAnswers,
		sendAnswers
	};
};

export { interpolate };
