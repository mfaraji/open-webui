<script lang="ts">
	import { danaToken } from '$dana/lib/auth';
	// What an external action will do, before it is approved: what happens, who receives it and what is
	// in it (read by the server from the request, never guessed), and a way to change the text first.
	// A call the server did not recognise shows no summary here; the card's exact request stays.
	import { getContext } from 'svelte';
	import type { Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';

	import Spinner from '$lib/components/common/Spinner.svelte';
	import { editProposalItem, type DanaProposal, type ProposalItem } from '$dana/lib/apis/dana';
	import { describeCall } from '$dana/lib/callEffects';

	export let proposalId: string;
	export let item: ProposalItem;
	/** The proposal is waiting for approval, so the text can still be changed. */
	export let pending = false;
	/** Called with the saved proposal after the text was changed. */
	export let onSaved: (proposal: DanaProposal) => void = () => {};

	const i18n = getContext<Writable<i18nType>>('i18n');

	let editing = false;
	let saving = false;
	let error = '';
	let draft: Record<string, string> = {};

	$: tr = (key: string, options?: Record<string, unknown>) => $i18n.t(key, options) as string;
	$: effects = item.show.effects ?? null;
	$: described = describeCall(effects, item.show.integration ?? '', tr);
	$: editable = pending && item.status === 'proposed' ? (effects?.editable ?? []) : [];

	const FIELD_NAMES: Record<string, string> = {
		subject: 'Subject',
		body: 'Message text',
		message: 'Message text',
		text: 'Message text',
		content: 'Message text',
		title: 'Title',
		summary: 'Title',
		description: 'Description'
	};

	/** The current value of each editable field, from the exact request the server holds. */
	const currentValue = (field: string): string => {
		try {
			const parsed = JSON.parse(item.show.details ?? '{}');
			return typeof parsed?.[field] === 'string' ? parsed[field] : '';
		} catch {
			return '';
		}
	};

	const startEditing = () => {
		draft = Object.fromEntries(
			editable.map((field) => [field, field in draft ? draft[field] : currentValue(field)])
		);
		error = '';
		editing = true;
	};

	const save = async () => {
		if (saving) return;
		saving = true;
		error = '';
		try {
			const changed = Object.fromEntries(
				Object.entries(draft).filter(([field, value]) => value !== currentValue(field))
			);
			if (Object.keys(changed).length)
				onSaved(await editProposalItem(danaToken(), proposalId, item.id, changed));
			editing = false;
			draft = {};
		} catch (e) {
			error = e instanceof Error ? e.message : String(e);
		} finally {
			saving = false;
		}
	};

	const stop = (event: Event) => event.stopPropagation();
</script>

{#if described}
	<dl class="mt-1.5 space-y-0.5 rounded-lg bg-elevated px-2.5 py-2 text-xs leading-5" data-effects>
		<div class="flex flex-wrap gap-x-1.5">
			<dt class="shrink-0 text-muted">{tr('What will happen')}</dt>
			<dd class="min-w-0 break-words" dir="auto">{described.what}</dd>
		</div>
		<div class="flex flex-wrap gap-x-1.5">
			<dt class="shrink-0 text-muted">{tr('Who receives it')}</dt>
			<dd class="min-w-0 break-words"><bdi dir="auto">{described.who}</bdi></dd>
		</div>
		<div class="flex flex-wrap gap-x-1.5">
			<dt class="shrink-0 text-muted">{tr('What is shared')}</dt>
			<dd class="min-w-0 break-words" dir="auto">{described.shared}</dd>
		</div>
		{#if effects?.preview && !editing}
			<div class="pt-1">
				<p class="line-clamp-4 whitespace-pre-line break-words text-muted" dir="auto">
					{effects.preview}
				</p>
			</div>
		{/if}
		{#if item.edited}
			<p class="pt-0.5 text-muted">{tr('You changed the text.')}</p>
		{/if}
	</dl>
{/if}

{#if editable.length}
	{#if editing}
		<div class="mt-2 flex flex-col gap-2" role="presentation" on:click={stop} on:keydown={stop}>
			{#each editable as field (field)}
				<label class="flex flex-col gap-1 text-xs">
					<span class="font-medium">{tr(FIELD_NAMES[field] ?? field)}</span>
					<textarea
						class="min-h-16 w-full resize-y rounded-lg border border-border bg-surface px-2.5 py-2 text-sm leading-6 focus-visible:outline-2 focus-visible:outline-offset-0 focus-visible:outline-(--dana-focus)"
						dir="auto"
						rows={field === 'subject' || field === 'title' ? 1 : 5}
						maxlength="20000"
						disabled={saving}
						bind:value={draft[field]}
					></textarea>
				</label>
			{/each}
			{#if error}<p class="text-xs text-danger" role="alert" dir="auto">{error}</p>{/if}
			<div class="flex flex-wrap gap-2">
				<button
					type="button"
					class="dana-proposal-settle"
					disabled={saving}
					on:click|preventDefault|stopPropagation={save}
				>
					{#if saving}<Spinner className="size-3.5" />{/if}
					{tr('Save changes')}
				</button>
				<button
					type="button"
					class="dana-proposal-settle"
					disabled={saving}
					on:click|preventDefault|stopPropagation={() => (editing = false)}>{tr('Cancel')}</button
				>
			</div>
		</div>
	{:else}
		<button
			type="button"
			class="dana-proposal-settle mt-1.5"
			on:click|preventDefault|stopPropagation={startEditing}
			>{tr('Edit text before sending')}</button
		>
	{/if}
{/if}

<style>
	.dana-proposal-settle {
		min-height: 2rem;
		display: inline-flex;
		align-items: center;
		gap: 0.375rem;
		border: 1px solid var(--dana-border);
		border-radius: 0.5rem;
		padding: 0.2rem 0.6rem;
		font-size: 0.75rem;
		line-height: 1.25rem;
	}
	.dana-proposal-settle:hover {
		background: var(--dana-elevated);
	}
	.dana-proposal-settle:disabled {
		opacity: 0.5;
	}
	.dana-proposal-settle:focus-visible {
		outline: 2px solid var(--dana-focus);
		outline-offset: 2px;
	}
</style>
