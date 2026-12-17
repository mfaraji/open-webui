<script lang="ts">
	// "Continue in Dana" in the chat's ⋯ menu (Navbar/Menu.svelte hooks it in): the whole
	// conversation goes to Dana, which then opens (the sheet shows that scope first).
	import { getContext } from 'svelte';
	import type { Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';
	import { chatId, models, temporaryChat } from '$lib/stores';
	import { isSavedChatId } from '$lib/utils/chatId';
	import Icon from '$dana/components/ui/Icon.svelte';
	import { canSendToDana, linkedContext, type HistoryLike } from '$dana/lib/chat/handoff';
	import { danaAgent, displayAgentName } from '$dana/lib/stores/agent';
	import { requestSendToDana } from '$dana/lib/stores/delegations';

	/** The `chat` object the menu was given. */
	export let chat: {
		id?: string;
		meta?: { dana?: unknown } | null;
		chat?: { history?: HistoryLike };
	} | null;
	export let readOnly = false;
	export let temporary: boolean | null = null;

	const i18n = getContext<Writable<i18nType>>('i18n');

	$: name = displayAgentName($danaAgent, (key) => $i18n.t(key) as string);
	$: anchor = chat?.chat?.history?.currentId ?? null;
	// Side chats have their own id; the sheet belongs to the main chat.
	$: offered =
		chat?.id === $chatId &&
		canSendToDana({
			chatId: chat?.id,
			saved: isSavedChatId(chat?.id),
			temporary: temporary ?? $temporaryChat,
			models: $models,
			history: chat?.chat?.history,
			messageId: anchor,
			linked: !!chat?.meta?.dana || !!linkedContext(chat?.chat?.history),
			readOnly
		});
</script>

{#if offered}
	<button
		type="button"
		draggable="false"
		class="flex h-[1.6875rem] w-full items-center gap-2 rounded-xl px-2 text-[0.8125rem] cursor-pointer select-none hover:bg-base-50/40 dark:hover:bg-base-800/40"
		id="chat-send-to-dana-button"
		on:click={() => {
			if (chat?.id && anchor)
				requestSendToDana({ chatId: chat.id, messageId: anchor, scope: 'conversation' });
		}}
	>
		<Icon name="handoff" size={14} strokeWidth={1.5} directional />
		<div class="flex items-center">{$i18n.t('Continue in {{name}}', { name })}</div>
	</button>
	<hr class="border-base-50/30 dark:border-base-800/30 mx-1 my-0.5" />
{/if}
