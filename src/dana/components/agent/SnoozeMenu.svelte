<script lang="ts">
	// "Remind me later": three presets (later today, tomorrow morning, next week). The server works
	// out the time in the person's own time zone. The choices open in place, so it works the same with
	// a keyboard, on a phone and in right-to-left layouts.
	import { getContext } from 'svelte';
	import type { Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';

	import Icon from '$dana/components/ui/Icon.svelte';
	import Spinner from '$lib/components/common/Spinner.svelte';
	import type { SnoozePreset } from '$dana/lib/apis/dana';

	/** Sets the item aside; rejects with a message to show. */
	export let onSnooze: (preset: SnoozePreset) => Promise<void>;
	export let label = '';
	export let disabled = false;

	const i18n = getContext<Writable<i18nType>>('i18n');
	$: tr = (key: string) => $i18n.t(key) as string;

	const PRESETS: { id: SnoozePreset; label: string }[] = [
		{ id: 'later_today', label: 'Later today' },
		{ id: 'tomorrow_morning', label: 'Tomorrow morning' },
		{ id: 'next_week', label: 'Next week' }
	];

	let open = false;
	let busy: SnoozePreset | null = null;
	let error = '';

	const choose = async (preset: SnoozePreset) => {
		if (busy) return;
		busy = preset;
		error = '';
		try {
			await onSnooze(preset);
			open = false;
		} catch (e) {
			error = e instanceof Error ? e.message : String(e);
		} finally {
			busy = null;
		}
	};

	const onKeydown = (event: KeyboardEvent) => {
		if (event.key === 'Escape' && open) {
			event.stopPropagation();
			open = false;
		}
	};

	const buttonClass =
		'inline-flex min-h-9 items-center justify-center gap-1.5 rounded-lg border border-border px-3 text-xs font-medium transition hover:bg-black/[0.035] disabled:opacity-60 dark:hover:bg-white/[0.045] pointer-coarse:min-h-11 focus-ring';
</script>

<!-- svelte-ignore a11y_no_noninteractive_element_interactions -->
<div
	class="flex flex-wrap items-center gap-2"
	role="group"
	aria-label={label || tr('Remind me later')}
	on:keydown={onKeydown}
>
	<button
		type="button"
		class={buttonClass}
		aria-expanded={open}
		{disabled}
		on:click={() => (open = !open)}
	>
		<Icon name="clock" size={14} strokeWidth={1.75} />
		{tr('Remind me later')}
	</button>
	{#if open}
		{#each PRESETS as preset (preset.id)}
			<button
				type="button"
				class={buttonClass}
				disabled={!!busy || disabled}
				on:click={() => choose(preset.id)}
			>
				{#if busy === preset.id}<Spinner className="size-3.5" />{/if}
				{tr(preset.label)}
			</button>
		{/each}
	{/if}
	{#if error}
		<p class="w-full text-xs text-danger" role="alert" dir="auto">{error}</p>
	{/if}
</div>
