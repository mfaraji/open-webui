<script lang="ts">
	// In a Dana chat that was made from a hand-off: a way back to the chat it came from.
	import { getContext } from 'svelte';
	import type { Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';
	import { chatId } from '$lib/stores';
	import ArrowLeft from '$lib/components/icons/ArrowLeft.svelte';
	import { linkedSource, type HistoryLike } from '$dana/lib/chat/handoff';
	import { delegations } from '$dana/lib/stores/delegations';

	export let history: HistoryLike | null | undefined = null;
	export let meta: { dana?: { source_chat_id?: string; source_title?: string } } | null = null;

	const i18n = getContext<Writable<i18nType>>('i18n');

	$: source = $chatId ? linkedSource($chatId, $delegations, history, meta) : null;
</script>

{#if source}
	<a
		href={`/c/${source.chatId}`}
		class="pointer-events-auto mx-auto mt-1 inline-flex max-w-[min(32rem,calc(100%-1.5rem))] items-center gap-1.5 rounded-full border border-border bg-surface px-3 py-1 text-xs text-muted transition hover:bg-elevated hover:text-content focus-visible:outline-2 focus-visible:outline-(--dana-focus)"
	>
		<ArrowLeft className="size-3.5" />
		<bdi dir="auto" class="truncate"
			>{$i18n.t('From “{{title}}”', { title: source.title || $i18n.t('New Chat') })}</bdi
		>
	</a>
{/if}
