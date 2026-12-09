<script lang="ts">
	// The agent's linked chats (made by "Send to Dana" / "Continue with Dana"), newest first, in
	// pages of 30. Refreshes when a hand-off changes.
	import { getContext, onDestroy, onMount } from 'svelte';
	import type { Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';

	import { chatId, mobile, onSocketRestored, showSidebar, socket } from '$lib/stores';
	import Spinner from '$lib/components/common/Spinner.svelte';
	import { listAgentChats, type AgentChat } from '$dana/lib/apis/dana';
	import { statusLabel } from '$dana/lib/chat/danaContext';
	import { listenDanaEvents } from '$dana/lib/danaEvents';
	import { getActiveLocale } from '$dana/lib/i18n/locale';
	import { danaAgent, displayAgentName } from '$dana/lib/stores/agent';
	import { mergeAgentChats, statusTone, PAGE_SIZE } from '$dana/lib/agentChats';
	import { relativeTime } from '$dana/lib/utils/persian';

	const i18n = getContext<Writable<i18nType>>('i18n');

	let chats: AgentChat[] = [];
	let loaded = false;
	let loadError = '';
	let loadingMore = false;
	let hasMore = false;
	let page = 1;
	let requestNumber = 0;
	let timer: ReturnType<typeof setTimeout>;

	// `$i18n` is referenced so times and labels follow the UI language.
	$: lang = $i18n ? getActiveLocale() : 'en-US';
	$: tr = (key: string, options?: Record<string, unknown>) => $i18n.t(key, options) as string;
	$: name = displayAgentName($danaAgent, (key) => $i18n.t(key) as string);

	/** Page 1 replaces the head of the list (keeping older pages already loaded). */
	const refresh = async (quiet = false) => {
		const request = ++requestNumber;
		try {
			const fresh = await listAgentChats(localStorage.token, 1);
			if (request !== requestNumber) return;
			if (page === 1 || !chats.length) hasMore = fresh.length >= PAGE_SIZE;
			chats = mergeAgentChats(fresh, chats);
			loadError = '';
		} catch (error) {
			if (request !== requestNumber) return;
			if (!quiet || !loaded) loadError = error instanceof Error ? error.message : String(error);
		} finally {
			if (request === requestNumber) loaded = true;
		}
	};

	const loadMore = async () => {
		if (loadingMore || !hasMore) return;
		loadingMore = true;
		try {
			const next = await listAgentChats(localStorage.token, page + 1);
			page += 1;
			hasMore = next.length >= PAGE_SIZE;
			chats = mergeAgentChats(chats, next);
			loadError = '';
		} catch (error) {
			loadError = error instanceof Error ? error.message : String(error);
		} finally {
			loadingMore = false;
		}
	};

	const changed = () => {
		clearTimeout(timer);
		timer = setTimeout(() => void refresh(true), 200);
	};

	let stopListening = () => {};
	const listen = (connection: typeof $socket) => {
		stopListening();
		stopListening = listenDanaEvents(connection, (event) => {
			if (event.type === 'dana:delegation:changed') changed();
		});
	};
	$: listen($socket);

	let stopRestored = () => {};
	onMount(() => {
		void refresh();
		stopRestored = onSocketRestored(changed);
	});
	onDestroy(() => {
		clearTimeout(timer);
		stopListening();
		stopRestored();
	});

	const TONES: Record<string, string> = {
		working: 'text-muted',
		approval: 'text-warning',
		done: 'text-(--dana-success)',
		failed: 'text-danger'
	};
</script>

<section aria-labelledby="dana-agent-chats-heading" class="px-1">
	<h2
		id="dana-agent-chats-heading"
		class="px-3 pt-2 pb-1 text-[0.6875rem] font-medium text-gray-500 dark:text-gray-400"
	>
		{tr('{{name}}’s chats', { name })}
	</h2>

	{#if !loaded}
		<div class="flex justify-center py-4 text-muted" role="status">
			<Spinner className="size-4" />
		</div>
	{:else if loadError && !chats.length}
		<div class="px-3 py-2 text-xs" role="alert">
			<p class="text-danger">{tr('Could not load chats.')}</p>
			<button
				type="button"
				class="mt-1.5 rounded-lg border border-border px-2.5 py-1 text-xs font-medium transition hover:bg-elevated pointer-coarse:min-h-10"
				on:click={() => refresh()}>{tr('Retry')}</button
			>
		</div>
	{:else if !chats.length}
		<p class="px-3 py-2 text-xs leading-5 text-muted">
			{tr('Chats you send to {{name}} will show up here.', { name })}
		</p>
	{:else}
		<ul class="flex flex-col gap-px">
			{#each chats as chat (chat.id)}
				{@const current = $chatId === chat.id}
				{@const tone = statusTone(chat.status)}
				<li>
					<a
						href={`/c/${chat.id}`}
						draggable="false"
						aria-current={current ? 'page' : undefined}
						title={chat.source_title ? tr('From “{{title}}”', { title: chat.source_title }) : undefined}
						class="flex min-w-0 flex-col gap-0.5 rounded-xl px-3 py-1.5 pointer-coarse:min-h-11 transition focus-ring {current
							? 'bg-black/[0.035] dark:bg-white/[0.045]'
							: 'hover:bg-gray-100 dark:hover:bg-gray-900'}"
						on:click={() => {
							if ($mobile) showSidebar.set(false);
						}}
					>
						<bdi dir="auto" class="truncate text-[0.8125rem] leading-5"
							>{chat.title || tr('New Chat')}</bdi
						>
						<span class="flex min-w-0 items-center gap-1.5 text-[0.6875rem] leading-4 text-muted">
							{#if chat.status && tone}
								<span class="truncate font-medium {TONES[tone]}"
									>{statusLabel(chat.status, tr, name)}</span
								>
								<span aria-hidden="true">·</span>
							{/if}
							<time class="shrink-0" datetime={new Date(chat.updated_at * 1000).toISOString()}
								>{relativeTime(chat.updated_at * 1000, lang)}</time
							>
						</span>
					</a>
				</li>
			{/each}
		</ul>

		{#if loadError}
			<p class="px-3 pt-1 text-xs text-danger" role="alert" dir="auto">{loadError}</p>
		{/if}
		{#if hasMore}
			<button
				type="button"
				class="mt-1 flex w-full items-center justify-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-medium text-muted transition hover:bg-gray-100 hover:text-content disabled:opacity-50 dark:hover:bg-gray-900 pointer-coarse:min-h-11"
				disabled={loadingMore}
				on:click={loadMore}
			>
				{#if loadingMore}<Spinner className="size-3.5" />{/if}
				{tr('Load more')}
			</button>
		{/if}
	{/if}
</section>
