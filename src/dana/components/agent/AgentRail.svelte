<script lang="ts">
	// The collapsed desktop sidebar inside the agent: only the agent's places (Chat to switch back,
	// the main conversation, Channels, then Ongoing work, Tasks, Memory and Settings). No New Chat,
	// search, Notes, Workspace or Chat automations. Channels opens the full sidebar, where they are listed.
	import { getContext } from 'svelte';
	import type { Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';
	import { toast } from 'svelte-sonner';

	import { goto } from '$app/navigation';
	import { page } from '$app/stores';
	import Tooltip from '$lib/components/common/Tooltip.svelte';
	import Icon from '$dana/components/ui/Icon.svelte';
	import { agentPages } from '$dana/lib/agentPages';
	import { openPrimaryConversation } from '$dana/lib/openPrimary';
	import { danaAgent, displayAgentName } from '$dana/lib/stores/agent';
	import { channelChatIds } from '$dana/lib/stores/channels';
	import { chatTabTarget, lastRegularChat } from '$dana/lib/stores/phoneNav';

	const i18n = getContext<Writable<i18nType>>('i18n');

	$: tr = (key: string) => $i18n.t(key) as string;
	$: name = displayAgentName($danaAgent, (key) => $i18n.t(key) as string);
	$: initial = Array.from(name.trim())[0] ?? '';
	$: path = $page.url.pathname;
	$: primaryId = $danaAgent?.primary_chat_id ?? null;
	$: inChannel = path.startsWith('/c/') && $channelChatIds.has(path.slice(3));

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
	<Tooltip content={tr('Main conversation')} placement="right">
		<a
			href={primaryId ? `/c/${primaryId}` : '/agent'}
			class="group flex size-8 items-center justify-center"
			draggable="false"
			aria-label={tr('Main conversation')}
			aria-current={primaryId && path === `/c/${primaryId}` ? 'page' : undefined}
			on:click={openMain}
		>
			<span class={button(!!primaryId && path === `/c/${primaryId}`)}>
				<span
					class="flex size-5 items-center justify-center rounded-full bg-(--dana-accent) text-[0.625rem] font-semibold text-(--dana-on-accent)"
					aria-hidden="true"
				>
					{#if initial}<bdi dir="auto">{initial}</bdi>{:else}<Icon name="sparkle" size={12} />{/if}
				</span>
			</span>
		</a>
	</Tooltip>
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
	{#each agentPages as item (item.href)}
		{@const current = path === item.href || path.startsWith(`${item.href}/`)}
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
