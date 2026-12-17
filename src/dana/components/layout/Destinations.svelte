<script lang="ts">
	// Chat's sidebar: the two destinations, «گفت‌وگو» (Chat, where the person is) and the agent
	// («دانا»), side by side above Chat's own actions (New chat, Search). The agent entry is the
	// existing AgentShortcut, so it keeps its behaviour (back to where the agent was left). In the
	// agent, AgentSidebar/AgentRail carry the same pair with the agent selected.
	import { getContext } from 'svelte';
	import type { Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';
	import { toast } from 'svelte-sonner';

	import Tooltip from '$lib/components/common/Tooltip.svelte';
	import Icon from '$dana/components/ui/Icon.svelte';
	import AgentShortcut from '$dana/components/agent/AgentShortcut.svelte';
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

	const i18n = getContext<Writable<i18nType>>('i18n');

	$: name = displayAgentName($danaAgent, (key) => $i18n.t(key) as string);
	$: initial = Array.from(name.trim())[0] ?? '';
	// Chat is the open section here, so its entry returns to the conversation last read in it.
	$: chatHref = chatTabTarget('agent', $lastRegularChat);
	$: primaryId = $danaAgent?.primary_chat_id ?? null;
	$: agentHref =
		agentTabTarget($lastAgentDestination, $experienceOptions) ?? (primaryId ? `/c/${primaryId}` : '/agent');

	const railButton = (current: boolean) =>
		`flex size-[calc(30px*var(--app-text-scale,1))] items-center justify-center rounded-lg transition ${
			current ? 'bg-black/[0.06] dark:bg-white/[0.08]' : 'group-hover:bg-base-100 dark:group-hover:bg-base-900'
		}`;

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
	<div class="flex flex-col" id="dana-destinations-rail" role="group" aria-label={$i18n.t('Main sections')}>
		<Tooltip content={$i18n.t('Chat')} placement="right">
			<a
				href={chatHref}
				id="dana-chat-destination-rail"
				class="group flex size-8 items-center justify-center"
				draggable="false"
				aria-label={$i18n.t('Chat')}
				aria-current="page"
				on:click|stopPropagation
			>
				<span class={railButton(true)}><Icon name="chat" size={16} strokeWidth={1.75} /></span>
			</a>
		</Tooltip>
		{#if agentAvailable}
			<Tooltip content={name} placement="right">
				<a
					href={agentHref}
					id="dana-agent-destination-rail"
					class="group flex size-8 items-center justify-center"
					draggable="false"
					aria-label={name}
					on:click={openAgent}
				>
					<span class={railButton(false)}>
						<span
							class="flex size-5 items-center justify-center rounded-full bg-(--dana-primary) text-[0.625rem] font-semibold text-(--dana-on-primary)"
							aria-hidden="true"
						>
							{#if initial}<bdi dir="auto">{initial}</bdi>{:else}<Icon name="sparkle" size={12} />{/if}
						</span>
					</span>
				</a>
			</Tooltip>
		{/if}
	</div>
{:else}
	<nav class="flex flex-col gap-0.5 px-1" id="dana-destinations" aria-label={$i18n.t('Main sections')}>
		<a
			href={chatHref}
			id="dana-chat-destination"
			draggable="false"
			class="flex min-h-10 min-w-0 items-center gap-2.5 rounded-xl bg-black/[0.045] px-3 py-1.5 text-start font-medium text-gray-900 transition pointer-coarse:min-h-11 dark:bg-white/[0.06] dark:text-gray-100 focus-ring"
			aria-current="page"
		>
			<span class="flex size-6 shrink-0 items-center justify-center" aria-hidden="true"
				><Icon name="chat" size={18} strokeWidth={1.75} /></span
			>
			<span class="truncate text-sm leading-5">{$i18n.t('Chat')}</span>
		</a>
		{#if agentAvailable}
			<AgentShortcut />
		{/if}
	</nav>
{/if}
