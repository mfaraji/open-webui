<script lang="ts">
	// Header of a note the agent posted in a channel for work sent to it from another chat: what was
	// asked, from where, and links to the conversation the work was done in and to the source chat.
	// The outcome is the message content below it.
	import { getContext } from 'svelte';
	import type { Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';

	import Icon from '$dana/components/ui/Icon.svelte';
	import type { HandoffNote } from '$dana/lib/agentWork';

	export let note: HandoffNote;

	const i18n = getContext<Writable<i18nType>>('i18n');

	$: failed = note.status === 'failed';
	$: waiting = note.status === 'needs_approval';
</script>

<section
	class="mb-2 flex w-full min-w-0 flex-wrap items-center gap-x-2 gap-y-1 rounded-xl border border-border bg-elevated px-3 py-2 text-xs"
	aria-label={$i18n.t('Work sent from “{{chat}}”', { chat: note.source_title })}
	data-handoff-note={note.delegation_id}
>
	<span class="inline-flex min-w-0 items-center gap-1 font-semibold text-content">
		<Icon name="handoff" size={14} strokeWidth={1.75} />
		<bdi dir="auto" class="truncate">{note.instruction}</bdi>
	</span>
	<span
		class="inline-flex items-center rounded-full border border-border px-2 py-0.5 font-medium {failed
			? 'text-danger'
			: waiting
				? 'text-content'
				: 'text-(--dana-success)'}"
		>{failed ? $i18n.t('Failed') : waiting ? $i18n.t('Needs your approval') : $i18n.t('Done')}</span
	>
	{#if note.source_chat_id && note.source_title}
		<a
			href={`/c/${note.source_chat_id}`}
			class="inline-flex min-w-0 items-center gap-1 text-muted underline-offset-2 hover:underline pointer-coarse:min-h-11"
			>{$i18n.t('From')} <bdi dir="auto" class="truncate">“{note.source_title}”</bdi></a
		>
	{/if}
	{#if note.dana_chat_id}
		<a
			href={`/c/${note.dana_chat_id}`}
			class="ms-auto inline-flex min-h-6 items-center gap-1 font-medium text-content underline-offset-2 hover:underline focus-visible:outline-2 focus-visible:outline-(--dana-focus) pointer-coarse:min-h-11"
		>
			{$i18n.t('Open the work')}
			<Icon name="chevron-right" size={14} strokeWidth={2} directional />
		</a>
	{/if}
</section>
