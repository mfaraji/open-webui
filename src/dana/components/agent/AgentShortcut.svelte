<script lang="ts">
	// Chat's sidebar entry for the agent: avatar and name switch to the agent in one click (back to
	// where it was left, else its main conversation), where the sidebar becomes the agent's.
	import { getContext } from 'svelte';
	import type { Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';
	import { toast } from 'svelte-sonner';

	import Spinner from '$lib/components/common/Spinner.svelte';
	import Icon from '$dana/components/ui/Icon.svelte';
	import { openAgentExperience } from '$dana/lib/openPrimary';
	import { activeExperience, experienceOptions } from '$dana/lib/stores/activeExperience';
	import { agentTabTarget, lastAgentDestination } from '$dana/lib/stores/phoneNav';
	import { danaAgent, displayAgentName } from '$dana/lib/stores/agent';

	const i18n = getContext<Writable<i18nType>>('i18n');

	let opening = false;

	$: name = displayAgentName($danaAgent, (key) => $i18n.t(key) as string);
	$: initial = Array.from(name.trim())[0] ?? '';
	$: primaryId = $danaAgent?.primary_chat_id ?? null;
	$: active = $activeExperience === 'agent';
	// Back to where the agent was left this session, else its main conversation.
	$: href = agentTabTarget($lastAgentDestination, $experienceOptions) ?? (primaryId ? `/c/${primaryId}` : '/agent');

	const open = async (event: MouseEvent) => {
		// Modified clicks keep the link's own behaviour (new tab).
		if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || event.button !== 0) return;
		event.preventDefault();
		if (opening) return;
		opening = true;
		try {
			await openAgentExperience();
		} catch (error) {
			toast.error(error instanceof Error ? error.message : String(error));
		} finally {
			opening = false;
		}
	};
</script>

<!-- The Assistant option of the mode switcher (Destinations): filled while the agent is open. -->
<div class="flex min-w-0 flex-1" id="dana-agent-shortcut">
	<a
		{href}
		draggable="false"
		class="flex h-8 min-w-0 flex-1 items-center justify-center gap-1.5 rounded-md px-2 text-center text-[0.8125rem] leading-5 transition pointer-coarse:min-h-10 focus-ring {active
			? 'bg-[var(--dana-surface)] font-medium text-(--dana-primary) ring-1 ring-inset ring-[var(--dana-border)]'
			: 'text-base-600 hover:bg-black/[0.04] dark:text-base-400 dark:hover:bg-white/[0.05]'}"
		aria-current={active ? 'page' : undefined}
		aria-busy={opening}
		title={name}
		on:click={open}
	>
		<span
			class="flex size-4 shrink-0 items-center justify-center rounded-full bg-(--dana-primary) text-[0.625rem] font-semibold text-(--dana-on-primary)"
			aria-hidden="true"
		>
			{#if opening}<Spinner className="size-3" />{:else if initial}<bdi dir="auto">{initial}</bdi>{:else}<Icon
					name="sparkle"
					size={11}
					strokeWidth={1.75}
				/>{/if}
		</span>
		<span class="truncate">{$i18n.t('Assistant')}</span>
	</a>
</div>
