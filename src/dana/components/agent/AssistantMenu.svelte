<script lang="ts">
	// Phone top bar button for Dana's chats: a sheet with the agent's other pages (Ongoing work,
	// Memory, Tasks, Settings) and a way to the agent's other conversations, which live in the
	// drawer's agent group.
	import { getContext } from 'svelte';
	import type { Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';

	import { page } from '$app/stores';
	import { showSidebar } from '$lib/stores';
	import Icon from '$dana/components/ui/Icon.svelte';
	import Sheet from '$dana/components/ui/Sheet.svelte';
	import { agentPages } from '$dana/lib/agentPages';
	import { agentGroupOpen, danaAgent, displayAgentName } from '$dana/lib/stores/agent';

	const i18n = getContext<Writable<i18nType>>('i18n');

	let show = false;

	$: name = displayAgentName($danaAgent, (key) => $i18n.t(key) as string);
	$: path = $page.url.pathname;

	const openConversations = () => {
		show = false;
		agentGroupOpen.set(true);
		showSidebar.set(true);
	};
</script>

<button
	type="button"
	id="dana-assistant-menu-button"
	class="dana-topbar-button"
	aria-haspopup="dialog"
	aria-label={$i18n.t('{{name}} menu', { name })}
	on:click={() => (show = true)}
>
	<Icon name="sparkle" size={20} strokeWidth={1.7} />
</button>

<Sheet bind:show title={name} label={$i18n.t('{{name}} menu', { name })} let:close>
	<div class="dana-sheet-list">
		{#each agentPages as item (item.href)}
			<a
				href={item.href}
				class="dana-sheet-row"
				aria-current={path === item.href ? 'true' : undefined}
				on:click={close}
			>
				<Icon name={item.icon} size={20} strokeWidth={1.6} />
				<span class="dana-sheet-row-text"
					><span class="dana-sheet-row-title">{$i18n.t(item.label)}</span></span
				>
			</a>
		{/each}
		<div class="dana-sheet-rule" role="presentation"></div>
		<button type="button" class="dana-sheet-row" on:click={openConversations}>
			<Icon name="chat" size={20} strokeWidth={1.6} />
			<span class="dana-sheet-row-text"
				><span class="dana-sheet-row-title">{$i18n.t('Other conversations')}</span></span
			>
			<Icon name="chevron-right" size={18} strokeWidth={1.8} directional />
		</button>
	</div>
</Sheet>
