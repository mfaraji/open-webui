<script lang="ts">
	// The sidebar's pinned agent entry: avatar and name open the primary conversation in one click;
	// the chevron folds the agent's group (Ongoing work, Memory, Tasks, Settings, other chats).
	import { getContext } from 'svelte';
	import type { Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';
	import { toast } from 'svelte-sonner';

	import { page } from '$app/stores';
	import Spinner from '$lib/components/common/Spinner.svelte';
	import Icon from '$dana/components/ui/Icon.svelte';
	import { openPrimaryConversation } from '$dana/lib/openPrimary';
	import {
		agentGroupOpen,
		danaAgent,
		displayAgentName,
		isAgentRoute,
		openChatIsDana
	} from '$dana/lib/stores/agent';

	/** Id of the group this entry folds. */
	export let controls = 'dana-agent-group';

	const i18n = getContext<Writable<i18nType>>('i18n');

	let opening = false;

	$: name = displayAgentName($danaAgent, (key) => $i18n.t(key) as string);
	$: initial = Array.from(name.trim())[0] ?? '';
	$: primaryId = $danaAgent?.primary_chat_id ?? null;
	$: path = $page.url.pathname;
	$: active = $openChatIsDana || isAgentRoute(path) || (!!primaryId && path === `/c/${primaryId}`);

	const open = async (event: MouseEvent) => {
		// Modified clicks keep the link's own behaviour (new tab).
		if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || event.button !== 0) return;
		event.preventDefault();
		if (opening) return;
		opening = true;
		try {
			await openPrimaryConversation();
		} catch (error) {
			toast.error(error instanceof Error ? error.message : String(error));
		} finally {
			opening = false;
		}
	};
</script>

<div
	class="flex items-center gap-0.5 rounded-xl text-gray-700 transition dark:text-gray-300 {active
		? 'bg-black/[0.045] dark:bg-white/[0.06]'
		: ''}"
	id="dana-agent-shortcut"
>
	<a
		href={primaryId ? `/c/${primaryId}` : '/agent'}
		draggable="false"
		class="flex min-h-10 min-w-0 grow items-center gap-2.5 rounded-xl px-3 py-1.5 text-start font-medium transition hover:bg-gray-100 pointer-coarse:min-h-11 dark:hover:bg-gray-900 focus-ring"
		aria-current={active ? 'page' : undefined}
		aria-busy={opening}
		on:click={open}
	>
		<span
			class="flex size-6 shrink-0 items-center justify-center rounded-full bg-(--dana-primary) text-xs font-semibold text-(--dana-on-primary)"
			aria-hidden="true"
		>
			{#if opening}<Spinner className="size-3.5" />{:else if initial}<bdi dir="auto">{initial}</bdi>{:else}<Icon
					name="sparkle"
					size={14}
					strokeWidth={1.75}
				/>{/if}
		</span>
		<bdi dir="auto" class="truncate text-sm leading-5">{name}</bdi>
	</a>
	<button
		type="button"
		class="me-1 flex size-8 shrink-0 items-center justify-center rounded-lg text-muted transition hover:bg-gray-100 hover:text-content pointer-coarse:size-11 dark:hover:bg-gray-900 focus-ring"
		aria-expanded={$agentGroupOpen}
		aria-controls={controls}
		aria-label={$agentGroupOpen
			? $i18n.t('Hide {{name}}’s pages', { name })
			: $i18n.t('Show {{name}}’s pages', { name })}
		on:click={() => agentGroupOpen.set(!$agentGroupOpen)}
	>
		<span class="flex transition-transform {$agentGroupOpen ? 'rotate-180' : ''}"
			><Icon name="chevron-down" size={16} strokeWidth={2} /></span
		>
	</button>
</div>
