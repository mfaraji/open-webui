<script lang="ts">
	// The choices that go with every item in Needs attention: remind me later, dismiss (failures and
	// notices only: something waiting for a decision cannot be dismissed) and "why am I seeing this".
	import { getContext } from 'svelte';
	import type { Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';
	import { toast } from 'svelte-sonner';

	import Spinner from '$lib/components/common/Spinner.svelte';
	import SnoozeMenu from '$dana/components/agent/SnoozeMenu.svelte';
	import { canDismiss, whyText, type AttentionItem } from '$dana/lib/attention';
	import { dismissItem, snoozeItem } from '$dana/lib/stores/attention';
	import type { SnoozePreset } from '$dana/lib/apis/dana';
	import { danaAgent, displayAgentName } from '$dana/lib/stores/agent';

	export let item: AttentionItem;
	/** Extra controls (Run again, Open...) shown first. */
	export let flush = false;

	const i18n = getContext<Writable<i18nType>>('i18n');
	$: tr = (key: string, options?: Record<string, unknown>) => $i18n.t(key, options) as string;

	$: name = displayAgentName($danaAgent, (key) => $i18n.t(key) as string);

	let dismissing = false;
	let showWhy = false;

	const snooze = (preset: SnoozePreset) => snoozeItem(item, preset);

	const dismiss = async () => {
		if (dismissing) return;
		dismissing = true;
		try {
			await dismissItem(item);
		} catch (error) {
			toast.error(error instanceof Error ? error.message : String(error));
		} finally {
			dismissing = false;
		}
	};

	const buttonClass =
		'inline-flex min-h-9 items-center justify-center gap-1.5 rounded-lg border border-border px-3 text-xs font-medium transition hover:bg-black/[0.035] disabled:opacity-60 dark:hover:bg-white/[0.045] pointer-coarse:min-h-11 focus-ring';
</script>

<div class="flex flex-col gap-1.5 {flush ? '' : 'px-1'}" data-actions>
	<div class="flex flex-wrap items-center gap-2">
		<SnoozeMenu onSnooze={snooze} label={tr('Remind me later')} />
		{#if canDismiss(item)}
			<button type="button" class={buttonClass} disabled={dismissing} on:click={dismiss}>
				{#if dismissing}<Spinner className="size-3.5" />{/if}
				{tr('Dismiss')}
			</button>
		{/if}
		<button
			type="button"
			class="inline-flex min-h-8 items-center text-xs font-medium text-muted underline-offset-2 hover:text-content hover:underline pointer-coarse:min-h-11 focus-ring"
			aria-expanded={showWhy}
			on:click={() => (showWhy = !showWhy)}
		>
			{tr('Why am I seeing this?')}
		</button>
	</div>
	{#if showWhy}
		<p class="text-xs leading-5 text-muted" dir="auto" data-why>{whyText(item, tr, name)}</p>
	{/if}
</div>
