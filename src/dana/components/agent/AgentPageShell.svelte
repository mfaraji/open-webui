<script lang="ts">
	// The frame every assistant page shares: a slim top bar (the phone's sidebar button and the page
	// title) above one scrolling column. It keeps the width beside the sidebar when that is open.
	import { getContext } from 'svelte';
	import type { Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';

	import { WEBUI_NAME, mobile, showSidebar } from '$lib/stores';
	import PageTitle from '$lib/components/common/PageTitle.svelte';
	import SidebarIcon from '$lib/components/icons/Sidebar.svelte';

	/** Already translated. */
	export let title: string;
	/** The column's widest size: "2xl" for lists, "3xl" for Overview. */
	export let width: 'max-w-2xl' | 'max-w-3xl' = 'max-w-2xl';

	const i18n = getContext<Writable<i18nType>>('i18n');
</script>

<PageTitle title={`${title} / ${$WEBUI_NAME}`} />

<div
	class="@container flex h-full max-h-full w-full max-w-full flex-col transition-width duration-200 ease-in-out {$showSidebar
		? 'md:max-w-[calc(100%-var(--sidebar-width))]'
		: ''}"
>
	<nav class="flex shrink-0 items-center gap-1 px-1.5 pb-2 md:px-3 select-none">
		{#if $mobile}
			<button
				id="sidebar-toggle-button"
				type="button"
				class="flex cursor-pointer rounded-lg transition hover:bg-base-100 dark:hover:bg-base-850 focus-ring"
				aria-label={$showSidebar ? $i18n.t('Close Sidebar') : $i18n.t('Open Sidebar')}
				on:click={() => showSidebar.set(!$showSidebar)}
			>
				<span class="self-center p-1.5"><SidebarIcon className="size-4" /></span>
			</button>
		{/if}
		<h1 class="px-1 text-sm font-medium">{title}</h1>
		<div class="ms-auto flex items-center gap-1"><slot name="actions" /></div>
	</nav>

	<div class="min-h-0 flex-1 overflow-y-auto overscroll-contain px-3 pb-8 md:px-4">
		<div class="mx-auto flex w-full {width} flex-col gap-5">
			<slot />
		</div>
	</div>
</div>
