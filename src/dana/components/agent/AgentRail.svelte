<script lang="ts">
	// The collapsed desktop sidebar inside the agent: only the agent's places (Chat to switch back,
	// Overview, the Conversation, Needs attention, Ongoing work, Tasks, Channels, then Memory and Settings). No New Chat,
	// search, Notes, Workspace or Chat automations. Channels opens the full sidebar, where they are listed.
	import { getContext, onDestroy } from 'svelte';
	import type { Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';
	import { toast } from 'svelte-sonner';

	import { goto } from '$app/navigation';
	import { page } from '$app/stores';
	import Tooltip from '$lib/components/common/Tooltip.svelte';
	import Icon from '$dana/components/ui/Icon.svelte';
	import { agentOperations, agentOverview, agentSecondaryPages, isOnPage } from '$dana/lib/agentPages';
	import { socket } from '$lib/stores';
	import { attentionCount, watchAttention } from '$dana/lib/stores/attention';
	import { openPrimaryConversation } from '$dana/lib/openPrimary';
	import { danaAgent, displayAgentName } from '$dana/lib/stores/agent';
	import { channelChatIds } from '$dana/lib/stores/channels';
	import { chatTabTarget, lastRegularChat } from '$dana/lib/stores/phoneNav';
	import { getActiveLocale } from '$dana/lib/i18n/locale';
	import { localizeDigits } from '$dana/lib/utils/digits';

	const i18n = getContext<Writable<i18nType>>('i18n');

	$: tr = (key: string, options?: Record<string, unknown>) => $i18n.t(key, options) as string;
	$: waiting = $attentionCount.total;
	$: lang = $i18n ? getActiveLocale() : 'en-US';
	$: name = displayAgentName($danaAgent, (key) => $i18n.t(key) as string);
	$: path = $page.url.pathname;
	$: primaryId = $danaAgent?.primary_chat_id ?? null;
	$: inChannel = path.startsWith('/c/') && $channelChatIds.has(path.slice(3));

	// The dot beside Needs attention follows the server's changes while the rail shows.
	let stopAttention = () => {};
	$: {
		stopAttention();
		stopAttention = watchAttention($socket);
	}
	onDestroy(() => stopAttention());

	const plain = (event: MouseEvent) =>
		!(event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || event.button !== 0);

	// Rail links stop the click from reaching the rail, which would open the sidebar.
	const go = (href: string) => (event: MouseEvent) => {
		event.stopPropagation();
		if (!plain(event)) return;
		event.preventDefault();
		void goto(href);
	};
	const openMain = async (event: MouseEvent) => {
		event.stopPropagation();
		if (!plain(event)) return;
		event.preventDefault();
		try {
			await openPrimaryConversation();
		} catch (error) {
			toast.error(error instanceof Error ? error.message : String(error));
		}
	};

	const button = (current: boolean) =>
		`flex size-[calc(30px*var(--app-text-scale,1))] items-center justify-center rounded-lg transition ${
			current ? 'bg-(--dana-accent-soft) text-(--dana-accent)' : 'group-hover:bg-base-100 dark:group-hover:bg-base-900'
		}`;
</script>

<div class="flex flex-col" id="dana-agent-rail" role="group" aria-label={name}>
	<Tooltip content={tr('Chat')} placement="right">
		<a
			href={chatTabTarget('agent', $lastRegularChat)}
			class="group flex size-8 items-center justify-center"
			draggable="false"
			aria-label={tr('Chat')}
			on:click={go(chatTabTarget('agent', $lastRegularChat))}
		>
			<span class={button(false)}><Icon name="chat" size={16} strokeWidth={1.5} /></span>
		</a>
	</Tooltip>
	<Tooltip content={tr(agentOverview.label)} placement="right">
		<a
			href={agentOverview.href}
			class="group flex size-8 items-center justify-center"
			draggable="false"
			aria-label={tr(agentOverview.label)}
			aria-current={isOnPage(path, agentOverview.href) ? 'page' : undefined}
			on:click={go(agentOverview.href)}
		>
			<span class={button(isOnPage(path, agentOverview.href))}
				><Icon name={agentOverview.icon} size={16} strokeWidth={1.5} /></span
			>
		</a>
	</Tooltip>
	<Tooltip content={tr('Conversation')} placement="right">
		<a
			href={primaryId ? `/c/${primaryId}` : '/agent'}
			class="group flex size-8 items-center justify-center"
			draggable="false"
			aria-label={tr('Conversation')}
			aria-current={primaryId && path === `/c/${primaryId}` ? 'page' : undefined}
			on:click={openMain}
		>
			<span class={button(!!primaryId && path === `/c/${primaryId}`)}
				><Icon name="sparkle" size={16} strokeWidth={1.5} /></span
			>
		</a>
	</Tooltip>
	{#each agentOperations as item (item.href)}
		{@const current = isOnPage(path, item.href)}
		<Tooltip content={tr(item.label)} placement="right">
			<a
				href={item.href}
				class="group relative flex size-8 items-center justify-center"
				draggable="false"
				aria-label={item.href === '/agent/attention' && waiting > 0
					? `${tr(item.label)}: ${tr('{{n}} items need your attention', { n: localizeDigits(waiting, lang) })}`
					: tr(item.label)}
				aria-current={current ? 'page' : undefined}
				on:click={go(item.href)}
			>
				<span class={button(current)}><Icon name={item.icon} size={16} strokeWidth={1.5} /></span>
				{#if item.href === '/agent/attention' && waiting > 0}
					<span
						class="absolute end-0.5 top-0.5 size-2 rounded-full bg-(--dana-accent) ring-2 ring-base-50 dark:ring-base-950"
						aria-hidden="true"
					></span>
				{/if}
			</a>
		</Tooltip>
	{/each}
	<!-- Channels are listed in the full sidebar: this one lets the click open it. -->
	<Tooltip content={tr('Channels')} placement="right">
		<button
			type="button"
			class="group flex size-8 items-center justify-center"
			aria-label={tr('Channels')}
			aria-current={inChannel ? 'page' : undefined}
		>
			<span class={button(inChannel)}><Icon name="hash" size={16} strokeWidth={1.5} /></span>
		</button>
	</Tooltip>
	{#each agentSecondaryPages as item (item.href)}
		{@const current = isOnPage(path, item.href)}
		<Tooltip content={tr(item.label)} placement="right">
			<a
				href={item.href}
				class="group flex size-8 items-center justify-center"
				draggable="false"
				aria-label={tr(item.label)}
				aria-current={current ? 'page' : undefined}
				on:click={go(item.href)}
			>
				<span class={button(current)}><Icon name={item.icon} size={16} strokeWidth={1.5} /></span>
			</a>
		</Tooltip>
	{/each}
</div>
