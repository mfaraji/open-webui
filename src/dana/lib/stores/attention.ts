import { danaToken } from '$dana/lib/auth';
/**
 * What waits for the person (see `$dana/lib/attention`), loaded once and shared by the sidebar's
 * count, Overview and Needs attention. Real server data only: pending proposals, the workflows,
 * and the unread inbox items. A source that cannot be read leaves its part empty and is reported
 * in `errors`, so a count is never invented.
 */
import { derived, get, readable, writable } from 'svelte/store';
import type { Socket } from 'socket.io-client';

import {
	dismissAttention,
	getAttentionStates,
	listAgentWorkflows,
	listDanaProposals,
	restoreAttention,
	snoozeAttention,
	type AgentWorkflow,
	type AttentionStateEntry,
	type DanaProposal,
	type SnoozePreset
} from '$dana/lib/apis/dana';
import {
	attentionCounts,
	buildAttention,
	itemKey,
	splitByState,
	type AttentionItem,
	type NoticeLike
} from '$dana/lib/attention';
import { listenDanaEvents } from '$dana/lib/danaEvents';
import { inboxRequest, type InboxPage } from '$lib/apis/notifications/inbox';

export type AttentionState = {
	loaded: boolean;
	proposals: DanaProposal[];
	workflows: AgentWorkflow[];
	notices: NoticeLike[];
	/** What the person snoozed or dismissed (the server forgets old ones). */
	states: AttentionStateEntry[];
	/** Read at all; when it cannot be, nothing is hidden. */
	restoreDays: number;
	errors: { proposals?: string; workflows?: string };
};

const empty = (): AttentionState => ({
	loaded: false,
	proposals: [],
	workflows: [],
	notices: [],
	states: [],
	restoreDays: 30,
	errors: {}
});

export const attentionState = writable<AttentionState>(empty());

/** Every item that exists, before what the person snoozed or dismissed is set aside. */
const allItems = derived(attentionState, ($state) =>
	buildAttention({
		proposals: $state.proposals,
		workflows: $state.workflows,
		notices: $state.notices
	})
);

/** Ticks once a minute so a snooze that ended brings its item back without a reload. */
const clock = readable(Date.now(), (set) => {
	const timer = setInterval(() => set(Date.now()), 60_000);
	return () => clearInterval(timer);
});

const split = derived([allItems, attentionState, clock], ([$items, $state, $now]) =>
	splitByState($items, $state.states, Math.max($now, Date.now()) * 1e6)
);

/** What waits for the person now: snoozed and dismissed items are not here. */
export const attentionItems = derived(split, ($split) => $split.visible);
export const snoozedItems = derived(split, ($split) => $split.snoozed);
export const dismissedItems = derived(split, ($split) => $split.dismissed);

export const attentionCount = derived(attentionItems, ($items) => attentionCounts($items));

const message = (error: unknown) => (error instanceof Error ? error.message : String(error));

let loadNumber = 0;

/** Reads everything again; an older, slower answer never replaces a newer one. */
export const refreshAttention = async (token: string = danaToken()): Promise<void> => {
	const request = ++loadNumber;
	const [pending, partial, workflows, inbox, states] = await Promise.allSettled([
		listDanaProposals(token, 'pending'),
		listDanaProposals(token, 'partial'),
		listAgentWorkflows(token, 'all'),
		inboxRequest<InboxPage>('?limit=50'),
		getAttentionStates(token)
	]);
	if (request !== loadNumber) return;
	const errors: AttentionState['errors'] = {};
	const proposals: DanaProposal[] = [];
	if (pending.status === 'fulfilled') proposals.push(...pending.value);
	else errors.proposals = message(pending.reason);
	if (partial.status === 'fulfilled') proposals.push(...partial.value);
	else errors.proposals ??= message(partial.reason);
	if (workflows.status === 'rejected') errors.workflows = message(workflows.reason);
	attentionState.update((state) => ({
		loaded: true,
		proposals: errors.proposals ? state.proposals : proposals,
		workflows: workflows.status === 'fulfilled' ? workflows.value : state.workflows,
		// The inbox may be switched off for the deployment: then there are simply no notices.
		notices: inbox.status === 'fulfilled' ? inbox.value.items : [],
		// If the choices cannot be read, everything is shown rather than something hidden by mistake.
		states: states.status === 'fulfilled' ? states.value.states : state.states,
		restoreDays: states.status === 'fulfilled' ? states.value.restore_days : state.restoreDays,
		errors
	}));
};

/** Takes a notice off the list at once (it was marked read on the server). */
export const dropNotice = (id: string) =>
	attentionState.update((state) => ({
		...state,
		notices: state.notices.filter((notice) => notice.id !== id)
	}));

export const dismissNotice = async (id: string): Promise<void> => {
	await inboxRequest(`/${encodeURIComponent(id)}`, 'PATCH');
	dropNotice(id);
};

const setState = (key: string, entry: AttentionStateEntry | null) =>
	attentionState.update((state) => ({
		...state,
		states: [
			...state.states.filter((existing) => existing.item_key !== key),
			...(entry ? [entry] : [])
		]
	}));

/** Sets an item aside until the preset ends. The server works out the time in the person's zone. */
export const snoozeItem = async (item: AttentionItem, preset: SnoozePreset): Promise<void> => {
	const key = itemKey(item);
	const result = await snoozeAttention(danaToken(), key, preset);
	setState(key, {
		item_key: key,
		state: 'snoozed',
		until: result.until,
		updated_at: Date.now() * 1e6
	});
};

/** Failures and notices only. */
export const dismissItem = async (item: AttentionItem): Promise<void> => {
	const key = itemKey(item);
	await dismissAttention(danaToken(), key);
	setState(key, { item_key: key, state: 'dismissed', until: null, updated_at: Date.now() * 1e6 });
};

/** Brings back a snoozed or dismissed item. */
export const restoreItem = async (item: AttentionItem): Promise<void> => {
	const key = itemKey(item);
	await restoreAttention(danaToken(), key);
	setState(key, null);
};

const POLL_MS = 60_000;
let watchers = 0;
let poll: ReturnType<typeof setInterval> | undefined;
let debounce: ReturnType<typeof setTimeout> | undefined;

const soon = () => {
	clearTimeout(debounce);
	debounce = setTimeout(() => void refreshAttention(), 250);
};

/**
 * Keeps the shared state fresh while something shows it: reloads on the server's changes and every
 * minute (the inbox has no event of its own here). Returns the function that stops watching.
 */
export const watchAttention = (socket: Socket | null | undefined): (() => void) => {
	watchers += 1;
	if (watchers === 1) {
		void refreshAttention();
		poll = setInterval(() => {
			if (typeof document === 'undefined' || document.visibilityState === 'visible')
				void refreshAttention();
		}, POLL_MS);
	}
	const stop = listenDanaEvents(socket, (event) => {
		if (
			event.type === 'dana:attention:changed' ||
			event.type === 'dana:proposal:changed' ||
			event.type === 'dana:workflows:changed' ||
			event.type === 'dana:delegation:changed'
		)
			soon();
	});
	return () => {
		stop();
		watchers = Math.max(0, watchers - 1);
		if (watchers === 0) {
			clearInterval(poll);
			clearTimeout(debounce);
		}
	};
};

export const resetAttention = () => {
	loadNumber += 1;
	attentionState.set(empty());
};

export const attentionLoaded = () => get(attentionState).loaded;
