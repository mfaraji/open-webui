<script lang="ts">
	import { danaToken } from '$dana/lib/auth';
	// A compact chip for one memory in Settings > Personalization: Shared or Agent-only. A click
	// flips it. Dispatches `change` once the server has saved, so the list can reload.
	import { createEventDispatcher, getContext } from 'svelte';
	import type { Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';
	import { toast } from 'svelte-sonner';
	import { setMemoryVisibility } from '$dana/lib/apis/dana';
	import { otherVisibility, visibilityOf, type MemoryLike } from '$dana/lib/memory';
	import { danaAgent, danaAgentName, displayAgentName } from '$dana/lib/stores/agent';

	export let memory: MemoryLike & { id: string };

	const i18n = getContext<Writable<i18nType>>('i18n');
	const dispatch = createEventDispatcher<{ change: { id: string; visibility: string } }>();

	let busy = false;
	let override: 'shared' | 'agent_only' | null = null;

	$: name = $danaAgentName || displayAgentName($danaAgent, (key) => $i18n.t(key) as string);
	// The shown value follows the row again once the list reloads.
	$: current = override ?? visibilityOf(memory);
	$: if (override && override === visibilityOf(memory)) override = null;
	$: label =
		current === 'shared'
			? $i18n.t('memory.visibility.shared')
			: $i18n.t('memory.visibility.agent_only', { name });
	$: hint =
		current === 'shared'
			? $i18n.t('Shared with Chat. Press to keep it with {{name}} only.', { name })
			: $i18n.t('Only {{name}} uses this memory. Press to share it with Chat.', { name });

	const toggle = async () => {
		if (busy) return;
		const before = current;
		const next = otherVisibility(before);
		busy = true;
		override = next;
		try {
			await setMemoryVisibility(danaToken(), memory.id, next);
			dispatch('change', { id: memory.id, visibility: next });
		} catch (error) {
			override = null;
			toast.error(error instanceof Error ? error.message : String(error));
		} finally {
			busy = false;
		}
	};
</script>

<button
	type="button"
	class="inline-flex h-5 shrink-0 items-center rounded-full border px-2 text-[0.6875rem] leading-none transition focus-visible:outline-2 focus-visible:outline-(--dana-focus) disabled:opacity-60 {current ===
	'shared'
		? 'border-border text-muted hover:text-content'
		: 'border-(--dana-primary) text-(--dana-primary)'}"
	title={hint}
	aria-label={`${label}. ${hint}`}
	aria-busy={busy}
	disabled={busy}
	on:click={toggle}
>
	<bdi dir="auto">{label}</bdi>
</button>
