<script lang="ts">
	// The agent's group in the sidebar: its pages and the chats it made. The primary conversation
	// is the pinned shortcut above, not a row here.
	import { getContext } from 'svelte';
	import type { Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';

	import { page } from '$app/stores';
	import { mobile, showSidebar } from '$lib/stores';
	import Icon from '$dana/components/ui/Icon.svelte';
	import AgentChatList from '$dana/components/agent/AgentChatList.svelte';
	import { agentPages } from '$dana/lib/agentPages';

	const i18n = getContext<Writable<i18nType>>('i18n');

	$: path = $page.url.pathname;

	const closeDrawer = () => {
		if ($mobile) showSidebar.set(false);
	};

	const rowClass = (active: boolean) =>
		`grow flex min-w-0 items-center gap-2 rounded-xl px-3 py-1.5 pointer-coarse:min-h-11 text-start transition focus-ring ${
			active
				? 'bg-black/[0.035] dark:bg-white/[0.045]'
				: 'hover:bg-gray-100 dark:hover:bg-gray-900'
		}`;
</script>

<div class="flex flex-col gap-0.5 px-1 text-gray-700 dark:text-gray-300" role="group">
	{#each agentPages as item (item.href)}
		{@const active = path === item.href || path.startsWith(`${item.href}/`)}
		<a
			href={item.href}
			draggable="false"
			class={rowClass(active)}
			aria-current={active ? 'page' : undefined}
			on:click={closeDrawer}
		>
			<span class="flex size-4 shrink-0 items-center justify-center"
				><Icon name={item.icon} size={16} strokeWidth={1.5} /></span
			>
			<span class="truncate text-[0.8125rem] leading-5">{$i18n.t(item.label)}</span>
		</a>
	{/each}
</div>

<AgentChatList />
