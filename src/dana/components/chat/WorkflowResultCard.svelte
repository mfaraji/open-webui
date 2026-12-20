<script lang="ts">
	// Header of a message the agent posted for a finished workflow run: which workflow, how it went,
	// when, and a way into the run's own chat. The result text is the message content below it; the
	// header folds it away (the newest result starts open, older ones start closed with a one-line preview).
	import { createEventDispatcher, getContext } from 'svelte';
	import type { Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';

	import Icon from '$dana/components/ui/Icon.svelte';
	import { formatWhen, secondsToDate, type WorkflowResult } from '$dana/lib/agentWork';
	import { getActiveLocale } from '$dana/lib/i18n/locale';
	import { calendarPref } from '$dana/lib/stores/calendar';

	export let result: WorkflowResult;
	/** The message's time, in seconds. */
	export let timestamp: number | null | undefined = null;
	/** Whether the result text below is shown. */
	export let expanded = true;
	/** A one-line preview shown while it is folded. */
	export let preview = '';

	const dispatch = createEventDispatcher<{ toggle: void }>();
	const i18n = getContext<Writable<i18nType>>('i18n');

	$: lang = $i18n ? getActiveLocale() : 'en-US';
	$: failed = result.status === 'error';
	$: when = formatWhen(secondsToDate(timestamp), lang, $calendarPref);
</script>

<section
	class="mb-2 flex w-full min-w-0 flex-col gap-1 rounded-xl border border-border bg-elevated px-3 py-2 text-xs"
	aria-label={$i18n.t('Result of “{{workflow}}”', { workflow: result.name })}
	data-workflow-result={result.run_id}
	data-expanded={expanded}
>
	<div class="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1">
		<button
			type="button"
			class="inline-flex min-w-0 items-center gap-1 rounded-md text-start font-semibold text-content focus-visible:outline-2 focus-visible:outline-(--dana-focus) pointer-coarse:min-h-11"
			aria-expanded={expanded}
			title={expanded ? $i18n.t('Hide result') : $i18n.t('Show result')}
			on:click={() => dispatch('toggle')}
		>
			<span
				class="flex shrink-0 transition-transform {expanded ? '' : 'ltr:-rotate-90 rtl:rotate-90'}"
				><Icon name="chevron-down" size={14} strokeWidth={2} /></span
			>
			<Icon name="calendar" size={14} strokeWidth={1.75} />
			<bdi dir="auto" class="truncate">{result.name}</bdi>
		</button>
		<span
			class="inline-flex items-center rounded-full border border-border px-2 py-0.5 font-medium {failed
				? 'text-danger'
				: 'text-(--dana-success)'}">{failed ? $i18n.t('Run failed') : $i18n.t('Run finished')}</span
		>
		{#if when}<time class="text-muted"><bdi>{when}</bdi></time>{/if}
		{#if result.run_chat_id}
			<a
				href={`/c/${result.run_chat_id}`}
				class="ms-auto inline-flex min-h-6 items-center gap-1 font-medium text-content underline-offset-2 hover:underline focus-visible:outline-2 focus-visible:outline-(--dana-focus) pointer-coarse:min-h-11"
			>
				{$i18n.t('Open full result')}
				<Icon name="chevron-right" size={14} strokeWidth={2} directional />
			</a>
		{/if}
	</div>
	{#if failed && result.error}
		<p class="w-full text-danger" dir="auto">{result.error}</p>
	{:else if !expanded && preview}
		<p class="line-clamp-2 w-full leading-5 text-muted" dir="auto">{preview}</p>
	{/if}
</section>
