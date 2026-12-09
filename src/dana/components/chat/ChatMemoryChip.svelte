<script lang="ts">
	// A small "Memory off" mark in the chat's top bar while memory is switched off for the open
	// chat. Always mounted by the Navbar so it loads the switch when the chat changes and follows
	// `dana:chat:memory`.
	import { getContext, onDestroy } from 'svelte';
	import type { Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';
	import { socket, temporaryChat } from '$lib/stores';
	import { isSavedChatId } from '$lib/utils/chatId';
	import Tooltip from '$lib/components/common/Tooltip.svelte';
	import Icon from '$dana/components/ui/Icon.svelte';
	import { chatMemoryOff, loadChatMemory, watchChatMemory } from '$dana/lib/stores/chatMemory';

	export let chatId: string | null | undefined = null;

	const i18n = getContext<Writable<i18nType>>('i18n');

	$: id = chatId ?? '';
	$: saved = isSavedChatId(id) && !$temporaryChat;
	$: if (saved) void loadChatMemory(id);
	$: off = saved && !!$chatMemoryOff[id];

	let stopListening = () => {};
	const listen = (connection: typeof $socket) => {
		stopListening();
		stopListening = watchChatMemory(connection);
	};
	$: listen($socket);
	onDestroy(() => stopListening());
</script>

{#if off}
	<Tooltip content={$i18n.t('Memory is off for this chat')} className="flex">
		<span
			id="chat-memory-off-chip"
			class="inline-flex h-6 shrink-0 items-center gap-1 rounded-full border border-border px-2 text-xs text-muted"
			role="status"
		>
			<Icon name="memory-off" size={14} strokeWidth={1.75} />
			<span class="whitespace-nowrap">{$i18n.t('Memory off')}</span>
		</span>
	</Tooltip>
{/if}
