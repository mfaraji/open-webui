<script lang="ts">
	// Two-segment tab strip at the top of the sidebar: "Chat" | the agent's name. Shown only when
	// the person has an agent. The markup is shared by the desktop panel and the phone drawer.
	import { createEventDispatcher, getContext } from 'svelte';
	import type { Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';

	import { danaAgent, displayAgentName, tabAfterKey, type SidebarTab } from '$dana/lib/stores/agent';

	/** The tab that is showing. */
	export let selected: SidebarTab = 'chat';
	/** Id of the element the tabs control (the sidebar body). */
	export let controls = 'dana-sidebar-panel';

	const i18n = getContext<Writable<i18nType>>('i18n');
	const dispatch = createEventDispatcher<{ select: SidebarTab }>();

	let tabElements: Record<SidebarTab, HTMLButtonElement | undefined> = {
		chat: undefined,
		agent: undefined
	};

	$: agentLabel = displayAgentName($danaAgent, (key) => $i18n.t(key) as string);
	$: tabs = [
		{ id: 'chat' as SidebarTab, label: $i18n.t('sidebar.tabs.chat') as string },
		{ id: 'agent' as SidebarTab, label: agentLabel }
	];

	const onKeydown = (event: KeyboardEvent) => {
		const rtl = getComputedStyle(event.currentTarget as HTMLElement).direction === 'rtl';
		const next = tabAfterKey(selected, event.key, rtl);
		if (!next) return;
		event.preventDefault();
		if (next !== selected) dispatch('select', next);
		tabElements[next]?.focus();
	};
</script>

{#if $danaAgent?.available}
	<div
		role="tablist"
		tabindex="-1"
		aria-label={$i18n.t('Sidebar sections')}
		class="grid grid-cols-2 gap-0.5 rounded-xl border border-border bg-elevated p-0.5"
		on:keydown={onKeydown}
	>
		{#each tabs as tab (tab.id)}
			{@const active = selected === tab.id}
			<button
				bind:this={tabElements[tab.id]}
				type="button"
				role="tab"
				id="dana-sidebar-tab-{tab.id}"
				aria-selected={active}
				aria-controls={controls}
				tabindex={active ? 0 : -1}
				class="flex min-h-8 min-w-0 items-center justify-center rounded-[0.6rem] px-2 py-1 text-[0.8125rem] font-medium leading-5 transition pointer-coarse:min-h-10 focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-(--dana-focus) {active
					? 'bg-(--dana-primary) text-(--dana-on-primary) shadow-sm'
					: 'text-muted hover:text-content'}"
				on:click={() => dispatch('select', tab.id)}
			>
				<bdi dir="auto" class="truncate">{tab.label}</bdi>
			</button>
		{/each}
	</div>
{/if}
