<script lang="ts">
	// The one top bar of every assistant page (Today, Needs attention, Ongoing work, Memory, Settings).
	// On phones it is the conversation's bar: the same menu button (44px), the same centred title in the
	// same type, the same height. On wider screens the sidebar is beside the page, so the title leads.
	// Start/end are logical, so the menu button is on the right in Persian.
	import { getContext } from 'svelte';
	import type { Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';

	import { mobile, showSidebar } from '$lib/stores';
	import Icon from '$dana/components/ui/Icon.svelte';

	/** Already translated. */
	export let title: string;

	const i18n = getContext<Writable<i18nType>>('i18n');
</script>

<nav
	class="flex shrink-0 items-center select-none {$mobile ? 'px-1.5 pt-1.5 pb-1' : 'gap-1 px-3 pb-2'}"
	data-agent-header
>
	{#if $mobile}
		<button
			id="sidebar-toggle-button"
			type="button"
			class="dana-topbar-button focus-ring"
			aria-label={$showSidebar ? $i18n.t('Close Sidebar') : $i18n.t('Open Sidebar')}
			on:click={() => showSidebar.set(!$showSidebar)}
		>
			<Icon name="menu" directional />
		</button>
		<div class="dana-topbar-center">
			<h1 class="dana-topbar-title"><bdi dir="auto" class="truncate">{title}</bdi></h1>
		</div>
		<!-- As wide as the menu button, so the title stays centred; page actions go here. -->
		<div class="flex min-w-11 flex-none items-center justify-end gap-1"><slot name="actions" /></div>
	{:else}
		<h1 class="px-1 text-sm font-medium">{title}</h1>
		<div class="ms-auto flex items-center gap-1"><slot name="actions" /></div>
	{/if}
</nav>
