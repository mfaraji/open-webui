<script lang="ts">
	// The sidebar's "agent" tab: the primary conversation, Tasks, Settings, and the agent's chats.
	import { getContext } from 'svelte';
	import type { Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';
	import { toast } from 'svelte-sonner';

	import { goto } from '$app/navigation';
	import { page } from '$app/stores';
	import { chatId, mobile, showSidebar } from '$lib/stores';
	import Spinner from '$lib/components/common/Spinner.svelte';
	import Icon from '$dana/components/ui/Icon.svelte';
	import AgentChatList from '$dana/components/agent/AgentChatList.svelte';
	import { ensurePrimaryChat } from '$dana/lib/apis/dana';
	import { danaAgent } from '$dana/lib/stores/agent';

	const i18n = getContext<Writable<i18nType>>('i18n');

	let opening = false;

	$: path = $page.url.pathname;
	$: primaryId = $danaAgent?.primary_chat_id ?? null;
	$: onPrimary = !!primaryId && $chatId === primaryId;

	const closeDrawer = () => {
		if ($mobile) showSidebar.set(false);
	};

	const openPrimary = async () => {
		if (opening) return;
		opening = true;
		try {
			const { chat_id } = await ensurePrimaryChat(localStorage.token);
			closeDrawer();
			await goto(`/c/${chat_id}`);
		} catch (error) {
			toast.error(error instanceof Error ? error.message : String(error));
		} finally {
			opening = false;
		}
	};

	const rowClass = (active: boolean) =>
		`grow flex min-w-0 items-center gap-2 rounded-xl px-3 py-1.5 pointer-coarse:min-h-11 text-start transition focus-ring ${
			active
				? 'bg-black/[0.035] dark:bg-white/[0.045]'
				: 'hover:bg-gray-100 dark:hover:bg-gray-900'
		}`;
</script>

<div class="flex flex-col gap-0.5 px-1 text-gray-700 dark:text-gray-300" role="group">
	<button
		type="button"
		class={rowClass(onPrimary)}
		aria-current={onPrimary ? 'page' : undefined}
		aria-busy={opening}
		disabled={opening}
		on:click={openPrimary}
	>
		<span class="flex size-4 shrink-0 items-center justify-center">
			{#if opening}<Spinner className="size-4" />{:else}<Icon
					name="sparkle"
					size={16}
					strokeWidth={1.5}
				/>{/if}
		</span>
		<span class="truncate text-[0.8125rem] leading-5">{$i18n.t('Primary conversation')}</span>
	</button>

	<a
		href="/tasks"
		draggable="false"
		class={rowClass(path === '/tasks' || path.startsWith('/tasks/'))}
		aria-current={path === '/tasks' ? 'page' : undefined}
		on:click={closeDrawer}
	>
		<span class="flex size-4 shrink-0 items-center justify-center"
			><Icon name="tasks" size={16} strokeWidth={1.5} /></span
		>
		<span class="truncate text-[0.8125rem] leading-5">{$i18n.t('Tasks')}</span>
	</a>

	<a
		href="/agent/workflows"
		draggable="false"
		class={rowClass(path === '/agent/workflows')}
		aria-current={path === '/agent/workflows' ? 'page' : undefined}
		on:click={closeDrawer}
	>
		<span class="flex size-4 shrink-0 items-center justify-center"
			><Icon name="calendar" size={16} strokeWidth={1.5} /></span
		>
		<span class="truncate text-[0.8125rem] leading-5">{$i18n.t('Workflows')}</span>
	</a>

	<a
		href="/agent/memory"
		draggable="false"
		class={rowClass(path === '/agent/memory')}
		aria-current={path === '/agent/memory' ? 'page' : undefined}
		on:click={closeDrawer}
	>
		<span class="flex size-4 shrink-0 items-center justify-center"
			><Icon name="memory" size={16} strokeWidth={1.5} /></span
		>
		<span class="truncate text-[0.8125rem] leading-5">{$i18n.t('Memory')}</span>
	</a>

	<a
		href="/agent"
		draggable="false"
		class={rowClass(path === '/agent')}
		aria-current={path === '/agent' ? 'page' : undefined}
		on:click={closeDrawer}
	>
		<span class="flex size-4 shrink-0 items-center justify-center"
			><Icon name="sliders" size={16} strokeWidth={1.5} /></span
		>
		<span class="truncate text-[0.8125rem] leading-5">{$i18n.t('Agent settings')}</span>
	</a>
</div>

<AgentChatList />
