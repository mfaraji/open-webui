<script lang="ts">
	import { danaToken } from '$dana/lib/auth';
	// What happened to a reply or conversation that was sent to Dana: the request, where it
	// stands, the approval card when Dana proposed changes, and a way into Dana's own chat. The
	// state lives on the server; the parent keeps the delegation fresh.
	import { getContext } from 'svelte';
	import type { Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';

	import Spinner from '$lib/components/common/Spinner.svelte';
	import Icon from '$dana/components/ui/Icon.svelte';
	import ProposalCard from '$dana/components/chat/ProposalCard.svelte';
	import { retryDelegation, type Delegation } from '$dana/lib/apis/dana';
	import { isWorking, scopeLabel, statusLabel } from '$dana/lib/chat/danaContext';
	import { danaAgent, displayAgentName } from '$dana/lib/stores/agent';
	import { replaceDelegation } from '$dana/lib/stores/delegations';
	import { getActiveLocale } from '$dana/lib/i18n/locale';
	import { localizeDigits } from '$dana/lib/utils/digits';

	export let delegation: Delegation;

	const i18n = getContext<Writable<i18nType>>('i18n');

	let retrying = false;
	let retryError = '';

	// `$i18n` is referenced so the card re-renders when the language changes.
	$: lang = $i18n ? getActiveLocale() : 'en-US';
	$: tr = (key: string, options?: Record<string, unknown>) => $i18n.t(key, options) as string;
	$: name = displayAgentName($danaAgent, (key) => $i18n.t(key) as string);
	$: status = statusLabel(delegation.status, tr, name);
	$: chip = scopeLabel(delegation.scope, delegation.message_count, tr, (value) =>
		localizeDigits(value, lang)
	);
	$: working = isWorking(delegation.status);

	const retry = async () => {
		if (retrying) return;
		retrying = true;
		retryError = '';
		try {
			replaceDelegation(delegation.id, await retryDelegation(danaToken(), delegation.id));
		} catch (error) {
			retryError = error instanceof Error ? error.message : String(error);
		} finally {
			retrying = false;
		}
	};
</script>

<section
	class="my-2 w-full min-w-0 overflow-hidden rounded-2xl border border-border bg-surface text-content"
	aria-label={tr('Sent to {{name}}', { name })}
	aria-busy={working}
>
	<header class="flex flex-wrap items-center gap-x-2 gap-y-1 px-3 pt-3">
		<span class="inline-flex items-center gap-1 text-xs font-semibold text-(--dana-primary)">
			<Icon name="handoff" size={14} directional />
			<bdi dir="auto">{name}</bdi>
		</span>
		<span
			class="inline-flex max-w-full items-center rounded-full border border-border bg-elevated px-2 py-0.5 text-xs text-muted"
			>{chip}</span
		>
	</header>

	<p class="mt-1 line-clamp-2 px-3 text-sm leading-5 break-words" dir="auto">
		{delegation.instruction}
	</p>

	<div class="px-3 pt-2 pb-3 text-xs" role="status">
		{#if working}
			<span class="inline-flex items-center gap-2 text-muted">
				<Spinner className="size-4" />
				{status}
			</span>
		{:else if delegation.status === 'needs_approval'}
			<span class="font-medium text-warning">{status}</span>
		{:else if delegation.status === 'done'}
			<span class="inline-flex items-center gap-1 font-medium text-(--dana-success)">
				<Icon name="check" size={14} strokeWidth={2.2} />
				{status}
			</span>
			{#if delegation.summary}
				<p class="mt-1 text-sm leading-5 break-words whitespace-pre-wrap" dir="auto">
					{delegation.summary}
				</p>
			{/if}
		{:else if delegation.status === 'failed'}
			<span class="inline-flex items-center gap-1 font-medium text-danger">
				<Icon name="alert" size={14} />
				{status}
			</span>
			{#if delegation.error}
				<p class="mt-1 break-words text-danger" dir="auto">{delegation.error}</p>
			{/if}
			{#if retryError}
				<p class="mt-1 break-words text-danger" dir="auto" role="alert">{retryError}</p>
			{/if}
			<button
				type="button"
				class="mt-2 inline-flex min-h-9 items-center justify-center gap-1.5 rounded-xl border border-border px-3 py-1.5 text-xs font-medium transition hover:bg-elevated focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--dana-focus) disabled:opacity-50 pointer-coarse:min-h-11"
				disabled={retrying}
				on:click={retry}
			>
				{#if retrying}<Spinner className="size-4" />{/if}
				{tr('Retry')}
			</button>
		{/if}
	</div>

	{#if delegation.proposal_id && (delegation.status === 'needs_approval' || delegation.status === 'done')}
		<div class="border-t border-border px-2">
			<ProposalCard proposalId={delegation.proposal_id} />
		</div>
	{/if}

	{#if delegation.dana_chat_id}
		<footer class="border-t border-border px-3 py-2">
			<a
				href={`/c/${delegation.dana_chat_id}`}
				class="inline-flex items-center gap-1 rounded text-xs font-medium underline-offset-2 hover:underline focus-visible:outline-2 focus-visible:outline-(--dana-focus)"
			>
				{tr('Open {{name}}’s chat', { name })}
				<Icon name="chevron-right" size={14} directional />
			</a>
		</footer>
	{/if}
</section>
