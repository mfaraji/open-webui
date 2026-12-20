<script lang="ts">
	// The sidebar's mode switcher: «گفت‌وگو» (Chat) and the agent («دستیار», Assistant) as a compact
	// two-option segmented control, the selected mode filled. It sits above Chat's own actions
	// (New chat, Search) in Chat and at the top of the agent's navigation in the agent (`mode`).
	// The agent entry is AgentShortcut, so it keeps its behaviour (back to where the agent was
	// left). Without an agent there is nothing to switch to and the switcher is not drawn.
	import { getContext } from 'svelte';
	import type { Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';
	import { toast } from 'svelte-sonner';

	import Tooltip from '$lib/components/common/Tooltip.svelte';
	import Icon from '$dana/components/ui/Icon.svelte';
	import AgentShortcut from '$dana/components/agent/AgentShortcut.svelte';
	import { mobile, showSidebar } from '$lib/stores';
	import { goto } from '$app/navigation';
	import { openAgentExperience } from '$dana/lib/openPrimary';
	import { danaAgent, displayAgentName } from '$dana/lib/stores/agent';
	import { experienceOptions } from '$dana/lib/stores/activeExperience';
	import {
		agentTabTarget,
		chatTabTarget,
		lastAgentDestination,
		lastRegularChat
	} from '$dana/lib/stores/phoneNav';

	/** The collapsed rail: icons with tooltips instead of rows. */
	export let rail = false;
	/** The agent is installed for this person. */
	export let agentAvailable = false;
	/** Which mode is open: Chat's sidebar or the agent's. */
	export let mode: 'chat' | 'agent' = 'chat';

	const i18n = getContext<Writable<i18nType>>('i18n');

	$: name = displayAgentName($danaAgent, (key) => $i18n.t(key) as string);
	$: initial = Array.from(name.trim())[0] ?? '';
	// Chat's entry returns to the conversation last read in it.
	$: chatHref = chatTabTarget('agent', $lastRegularChat);
	$: inAgent = mode === 'agent';
	$: primaryId = $danaAgent?.primary_chat_id ?? null;
	$: agentHref =
		agentTabTarget($lastAgentDestination, $experienceOptions) ?? (primaryId ? `/c/${primaryId}` : '/agent');

	const railButton = (current: boolean) =>
		`flex size-[calc(34px*var(--app-text-scale,1))] items-center justify-center rounded-lg transition ${
			current
				? 'bg-black/[0.06] text-(--dana-primary) dark:bg-white/[0.08]'
				: 'group-hover:bg-base-100 dark:group-hover:bg-base-900'
		}`;

	// In the agent, Chat leads back to where it was left; a plain click also closes the phone drawer.
	const backToChat = (event: MouseEvent) => {
		event.stopPropagation();
		if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || event.button !== 0) return;
		event.preventDefault();
		if ($mobile) showSidebar.set(false);
		void goto(chatHref);
	};

	const openAgent = async (event: MouseEvent) => {
		if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || event.button !== 0) return;
		event.preventDefault();
		event.stopPropagation();
		try {
			await openAgentExperience();
		} catch (error) {
			toast.error(error instanceof Error ? error.message : String(error));
		}
	};
</script>

{#if rail}
	<div class="flex flex-col items-center" id="dana-destinations-rail" role="group" aria-label={$i18n.t('Main sections')}>
		<Tooltip content={$i18n.t('Chat')} placement="right">
			<a
				href={chatHref}
				id="dana-chat-destination-rail"
				class="group flex size-9 items-center justify-center rounded-lg focus-ring"
				draggable="false"
				aria-label={$i18n.t('Chat')}
				aria-current={inAgent ? undefined : 'page'}
				on:click={inAgent ? backToChat : (event) => event.stopPropagation()}
			>
				<span class={railButton(!inAgent)}><Icon name="chat" size={17} strokeWidth={1.75} /></span>
			</a>
		</Tooltip>
		{#if agentAvailable}
			<Tooltip content={$i18n.t('Assistant')} placement="right">
				<a
					href={agentHref}
					id="dana-agent-destination-rail"
					class="group flex size-9 items-center justify-center rounded-lg focus-ring"
					draggable="false"
					aria-label={$i18n.t('Assistant')}
					aria-current={inAgent ? 'page' : undefined}
					on:click={openAgent}
				>
					<span class={railButton(inAgent)}>
						<span
							class="flex size-[18px] items-center justify-center rounded-full bg-(--dana-primary) text-[0.625rem] font-semibold text-(--dana-on-primary)"
							aria-hidden="true"
						>
							{#if initial}<bdi dir="auto">{initial}</bdi>{:else}<Icon name="sparkle" size={12} />{/if}
						</span>
					</span>
				</a>
			</Tooltip>
		{/if}
	</div>
{:else if agentAvailable}
	<nav
		class="flex gap-0.5 rounded-lg bg-black/[0.045] p-0.5 dark:bg-white/[0.06]"
		id="dana-destinations"
		aria-label={$i18n.t('Main sections')}
	>
		<a
			href={chatHref}
			id={inAgent ? 'dana-back-to-chat' : 'dana-chat-destination'}
			draggable="false"
			class="flex h-8 min-w-0 flex-1 items-center justify-center gap-1.5 rounded-md px-2 text-center text-[0.8125rem] leading-5 transition pointer-coarse:min-h-10 focus-ring {inAgent
				? 'text-base-600 hover:bg-black/[0.04] dark:text-base-400 dark:hover:bg-white/[0.05]'
				: 'bg-[var(--dana-surface)] font-medium text-(--dana-primary) ring-1 ring-inset ring-[var(--dana-border)]'}"
			aria-current={inAgent ? undefined : 'page'}
			on:click={inAgent ? backToChat : undefined}
		>
			<span class="flex size-4 shrink-0 items-center justify-center" aria-hidden="true"
				><Icon name="chat" size={16} strokeWidth={1.75} /></span
			>
			<span class="truncate">{$i18n.t('Chat')}</span>
		</a>
		<AgentShortcut />
	</nav>
{/if}
