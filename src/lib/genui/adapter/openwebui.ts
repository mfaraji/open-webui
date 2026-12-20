import { danaToken } from '$dana/lib/auth';
// Binds the self-contained renderer (src/lib/genui) to Open WebUI. This is the only module in
// the renderer that imports application code; replacing it is all a different host needs.
import { get, writable } from 'svelte/store';
import { toast } from 'svelte-sonner';

import { WEBUI_API_BASE_URL } from '$lib/constants';
import ConfirmDialog from '$lib/components/common/ConfirmDialog.svelte';
import Markdown from '$lib/components/chat/Messages/Markdown.svelte';
import { detectTextDirection } from '$dana/lib/utils/messagePreview';
import { getLocaleDirection } from '$dana/lib/i18n/locale';

import { DEFAULT_POLICY, normalizePolicy } from '../protocol/policy';
import type { GenUIPolicy } from '../protocol/types';
import type { GenUIHost } from '../runtime';

import type { Readable } from 'svelte/store';

type I18n = { t: (key: string, vars?: Record<string, unknown>) => string; language?: string };

/** `i18n` is Open WebUI's i18next store from getContext('i18n'). */
export const createOpenWebUIHost = (i18n: Readable<I18n> | undefined): GenUIHost => ({
	t: (key, vars) => (i18n ? get(i18n).t(key, vars) : key),
	locale: () => (i18n ? get(i18n).language : undefined) || document.documentElement.lang || 'en-US',
	// Words decide (the app's shared detector); text with no letters falls back to the UI direction.
	direction: (text) =>
		/\p{L}/u.test(text)
			? detectTextDirection(text)
			: getLocaleDirection((i18n ? get(i18n).language : undefined) || document.documentElement.lang),
	// Chat.svelte's same-origin message handler fills or submits the composer
	// (Chat.svelte onMessageHandler). Submission happens only after our own confirmation.
	fillPrompt: (text) => window.postMessage({ type: 'input:prompt', text }, window.origin),
	submitPrompt: (text) => window.postMessage({ type: 'input:prompt:submit', text }, window.origin),
	// Same handler, with a request id: Chat.svelte answers with input:prompt:result (dana-hook).
	sendMessage: (text) =>
		new Promise((resolve) => {
			const requestId = `genui-${Date.now()}-${Math.random().toString(36).slice(2)}`;
			const finish = (outcome: 'sent' | 'busy' | 'failed') => {
				window.removeEventListener('message', onResult);
				clearTimeout(timer);
				resolve(outcome);
			};
			const onResult = (event: MessageEvent) => {
				const data = event.data;
				if (event.source !== window || data?.type !== 'input:prompt:result' || data.requestId !== requestId) return;
				finish(data.status === 'submitted' ? 'sent' : data.status === 'busy' ? 'busy' : 'failed');
			};
			// Creating the chat and uploading can take a while; a missing answer counts as failed.
			const timer = setTimeout(() => finish('failed'), 60_000);
			window.addEventListener('message', onResult);
			window.postMessage({ type: 'input:prompt:submit', text, requestId }, window.origin);
		}),
	copy: (text) => navigator.clipboard.writeText(text),
	notify: (message, kind = 'info') => {
		if (kind === 'error') toast.error(message);
		else if (kind === 'success') toast.success(message);
		else toast(message);
	},
	openUrl: (url) => {
		window.open(url, '_blank', 'noopener,noreferrer');
	},
	components: { Markdown, ConfirmDialog }
});

/** Admin policy, fetched once per page load and refreshed when an admin saves settings. */
export const genuiPolicy = writable<GenUIPolicy | null>(null);
let pending: Promise<GenUIPolicy> | null = null;

export const loadPolicy = (force = false): Promise<GenUIPolicy> => {
	const current = get(genuiPolicy);
	if (current && !force) return Promise.resolve(current);
	if (pending && !force) return pending;
	pending = fetch(`${WEBUI_API_BASE_URL}/genui/config`, {
		headers: { Authorization: `Bearer ${danaToken()}` }
	})
		.then((response) => (response.ok ? response.json() : null))
		.then((body) => normalizePolicy(body ?? DEFAULT_POLICY))
		.catch(() => DEFAULT_POLICY)
		.then((policy) => {
			genuiPolicy.set(policy);
			pending = null;
			return policy;
		});
	return pending;
};
