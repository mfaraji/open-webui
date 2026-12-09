<script lang="ts">
	// Header of a message the agent posted for a finished workflow run: which workflow, how it went,
	// when, and a way into the run's own chat. The result text is the message content below it.
	import { getContext } from 'svelte';
	import type { Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';

	import Icon from '$dana/components/ui/Icon.svelte';
	import { formatWhen, secondsToDate, type WorkflowResult } from '$dana/lib/agentWork';
	import { getActiveLocale } from '$dana/lib/i18n/locale';

	export let result: WorkflowResult;
	/** The message's time, in seconds. */
	export let timestamp: number | null | undefined = null;

	const i18n = getContext<Writable<i18nType>>('i18n');

	$: lang = $i18n ? getActiveLocale() : 'en-US';
	$: failed = result.status === 'error';
	$: when = formatWhen(secondsToDate(timestamp), lang);
</script>

<section
	class="mb-2 flex w-full min-w-0 flex-wrap items-center gap-x-2 gap-y-1 rounded-xl border border-border bg-elevated px-3 py-2 text-xs"
	aria-label={$i18n.t('Result of “{{workflow}}”', { workflow: result.name })}
	data-workflow-result={result.run_id}
>
	<span class="inline-flex min-w-0 items-center gap-1 font-semibold text-content">
		<Icon name="calendar" size={14} strokeWidth={1.75} />
		<bdi dir="auto" class="truncate">{result.name}</bdi>
	</span>
	<span
		class="inline-flex items-center rounded-full border border-border px-2 py-0.5 font-medium {failed
			? 'text-danger'
			: 'text-(--dana-success)'}"
		>{failed ? $i18n.t('Failed') : $i18n.t('Done')}</span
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
	{#if failed && result.error}
		<p class="w-full text-danger" dir="auto">{result.error}</p>
	{/if}
</section>
