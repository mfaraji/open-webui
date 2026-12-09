<script lang="ts">
	// "Turn off memory for this chat" / "Turn memory back on" in the chat's ⋯ menu
	// (Navbar/Menu.svelte hooks it in). Only for saved chats; a temporary chat has nothing to switch.
	import { getContext } from 'svelte';
	import type { Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';
	import { toast } from 'svelte-sonner';
	import { temporaryChat } from '$lib/stores';
	import { isSavedChatId } from '$lib/utils/chatId';
	import Icon from '$dana/components/ui/Icon.svelte';
	import { chatMemoryOff, loadChatMemory, switchChatMemory } from '$dana/lib/stores/chatMemory';

	/** The `chat` object the menu was given. */
	export let chat: { id?: string } | null;
	export let readOnly = false;
	export let temporary: boolean | null = null;

	const i18n = getContext<Writable<i18nType>>('i18n');

	let busy = false;

	$: id = chat?.id ?? '';
	$: offered = isSavedChatId(id) && !(temporary ?? $temporaryChat) && !readOnly;
	$: off = !!$chatMemoryOff[id];
	$: if (offered && !(id in $chatMemoryOff)) void loadChatMemory(id);

	const toggle = async () => {
		if (busy || !id) return;
		busy = true;
		try {
			await switchChatMemory(id, !off);
		} catch (error) {
			toast.error(error instanceof Error ? error.message : String(error));
		} finally {
			busy = false;
		}
	};
</script>

{#if offered}
	<button
		type="button"
		draggable="false"
		class="flex h-[1.6875rem] w-full items-center gap-2 rounded-xl px-2 text-[0.8125rem] cursor-pointer select-none hover:bg-base-50/40 dark:hover:bg-base-800/40 disabled:opacity-60"
		id="chat-memory-toggle-button"
		disabled={busy}
		on:click={toggle}
	>
		<Icon name={off ? 'memory' : 'memory-off'} size={14} strokeWidth={1.5} />
		<div class="flex items-center">
			{off ? $i18n.t('Turn memory back on') : $i18n.t('Turn off memory for this chat')}
		</div>
	</button>
{/if}
