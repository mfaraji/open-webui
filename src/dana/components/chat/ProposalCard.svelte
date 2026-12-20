<script lang="ts">
	import { danaToken } from '$dana/lib/auth';
	// The approval card in a chat: what the assistant proposed (tasks and calendar changes), a tick
	// per item, and nothing is applied until the person approves. The proposal lives on the server,
	// so the same card works on every device and follows changes made on another one.
	import { getContext, onDestroy, onMount } from 'svelte';
	import type { Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';

	import { socket } from '$lib/stores';
	import Spinner from '$lib/components/common/Spinner.svelte';
	import Icon from '$dana/components/ui/Icon.svelte';
	import CallEffectsBlock from '$dana/components/chat/CallEffectsBlock.svelte';
	import {
		applyDanaProposal,
		getDanaProposal,
		rejectDanaProposal,
		resolveDanaProposalItem,
		type DanaProposal,
		type ProposalItem
	} from '$dana/lib/apis/dana';
	import { listenDanaEvents, type DanaEvent } from '$dana/lib/danaEvents';
	import {
		buildDetails,
		canRetry,
		failedCount,
		initialSelection,
		itemHref,
		kindLabel,
		reconcileSelection,
		selectedCount,
		selectedIds
	} from '$dana/lib/proposalFormat';
	import { getActiveLocale } from '$dana/lib/i18n/locale';
	import { localizeDigits } from '$dana/lib/utils/digits';

	export let proposalId: string;

	const i18n = getContext<Writable<i18nType>>('i18n');

	let proposal: DanaProposal | null = null;
	let loading = true;
	let loadError = '';
	let actionError = '';
	let busy: 'apply' | 'reject' | null = null;
	let selection = new Set<string>();
	let known = new Set<string>();
	let requestNumber = 0;

	// `$i18n` is referenced so the card re-renders when the language changes.
	$: lang = $i18n ? getActiveLocale() : 'en-US';
	$: tr = (key: string, options?: Record<string, unknown>) => $i18n.t(key, options) as string;

	const KIND_ICONS = {
		task: 'tasks',
		event_create: 'calendar',
		event_update: 'rename',
		event_delete: 'trash',
		integration_call: 'send',
		channel_delete: 'trash'
	} as const;

	const take = (next: DanaProposal) => {
		selection = proposal ? reconcileSelection(selection, known, next) : initialSelection(next);
		known = new Set([...known, ...next.items.map((item) => item.id)]);
		proposal = next;
	};

	const load = async (quiet = false) => {
		const request = ++requestNumber;
		if (!quiet) loading = true;
		try {
			const next = await getDanaProposal(danaToken(), proposalId);
			if (request !== requestNumber) return;
			take(next);
			loadError = '';
		} catch (error) {
			if (request !== requestNumber) return;
			if (!proposal) loadError = error instanceof Error ? error.message : String(error);
		} finally {
			if (request === requestNumber) loading = false;
		}
	};

	const run = async (kind: 'apply' | 'reject', action: () => Promise<DanaProposal>) => {
		if (busy) return;
		busy = kind;
		actionError = '';
		try {
			const next = await action();
			requestNumber++;
			take(next);
		} catch (error) {
			actionError = error instanceof Error ? error.message : String(error);
			// A 409 means it was finished, or is being applied, somewhere else: show where it stands.
			await load(true);
		} finally {
			busy = null;
		}
	};

	const approve = () =>
		proposal &&
		run('apply', () =>
			applyDanaProposal(danaToken(), proposalId, selectedIds(selection, proposal!))
		);
	const retry = () => run('apply', () => applyDanaProposal(danaToken(), proposalId));
	const reject = () => run('reject', () => rejectDanaProposal(danaToken(), proposalId));
	// An unconfirmed change: send it again (only on this explicit choice), or say how it turned out.
	const sendAgain = (item: ProposalItem) =>
		run('apply', () => applyDanaProposal(danaToken(), proposalId, [item.id]));
	const settle = (item: ProposalItem, outcome: 'done' | 'failed') =>
		run('apply', () => resolveDanaProposalItem(danaToken(), proposalId, item.id, outcome));

	const toggle = (id: string, checked: boolean) => {
		const next = new Set(selection);
		if (checked) next.add(id);
		else next.delete(id);
		selection = next;
	};

	const toggleAll = () => {
		if (!proposal) return;
		const waiting = proposal.items.filter((item) => item.status === 'proposed');
		selection =
			selectedCount(selection, proposal) === waiting.length
				? new Set()
				: new Set(waiting.map((item) => item.id));
	};

	const onEvent = (event: DanaEvent) => {
		if (event.type === 'dana:proposal:changed' && event.data.id === proposalId) void load(true);
	};
	let stopListening = () => {};
	const listen = (connection: typeof $socket) => {
		stopListening();
		stopListening = listenDanaEvents(connection, onEvent);
	};
	$: listen($socket);

	onMount(() => void load());
	onDestroy(() => stopListening());

	$: count = proposal ? selectedCount(selection, proposal) : 0;
	$: waiting = proposal ? proposal.items.filter((item) => item.status === 'proposed').length : 0;
	$: pending = proposal?.status === 'pending';
	$: applying = proposal?.status === 'applying';
	$: failed = failedCount(proposal);
	$: num = (value: number) => localizeDigits(value, lang);

	$: statusText = proposal
		? ({
				pending: tr('Waiting for your approval'),
				applying: tr('Being applied on another device…'),
				applied: tr('Applied'),
				partial: tr('Partly applied'),
				rejected: tr('Rejected')
			}[proposal.status] ?? '')
		: '';

	const itemStatusText = (item: ProposalItem) =>
		({
			done: tr('Done'),
			failed: tr('Failed'),
			skipped: tr('Skipped'),
			executing: tr('In progress'),
			unverified: tr('Not confirmed'),
			proposed: ''
		})[item.status];
	// What confirms a done change: the id or link the integration returned, or the person's word.
	const evidenceText = (item: ProposalItem) =>
		item.evidence?.confirmed_by_person
			? tr('You confirmed it went through')
			: item.evidence?.id
				? tr('Confirmed by the integration: {{id}}', { id: item.evidence.id })
				: item.evidence?.status
					? tr('Confirmed by the integration ({{status}})', { status: item.evidence.status })
					: '';

	const viewLabel = (item: ProposalItem) =>
		item.kind === 'task'
			? tr('View in Tasks')
			: item.kind === 'integration_call' || item.kind === 'channel_delete'
				? tr('View ongoing work')
				: tr('View in Calendar');
</script>

<section
	class="my-2 w-full min-w-0 overflow-hidden rounded-2xl border border-border bg-surface text-content"
	aria-label={tr('Proposed changes')}
	aria-busy={loading || !!busy}
>
	{#if loading && !proposal}
		<div class="flex items-center gap-2 px-3 py-3 text-xs text-muted" role="status">
			<Spinner className="size-4" />
			<span>{tr('Loading...')}</span>
		</div>
	{:else if !proposal}
		<div class="px-3 py-3 text-xs" role="alert">
			<p class="text-danger">{tr('Could not load the proposed changes.')}</p>
			{#if loadError}<p class="mt-0.5 text-muted" dir="auto">{loadError}</p>{/if}
			<button
				type="button"
				class="mt-2 rounded-lg border border-border px-3 py-1.5 text-xs font-medium transition hover:bg-elevated pointer-coarse:min-h-11"
				on:click={() => load()}>{tr('Retry')}</button
			>
		</div>
	{:else}
		<header class="flex items-start gap-2 px-3 pt-3 pb-2">
			<div class="min-w-0 flex-1">
				<h3 class="text-sm font-semibold leading-5 break-words" dir="auto">{proposal.title}</h3>
				<p class="mt-0.5 flex flex-wrap items-center gap-x-2 text-xs text-muted">
					<span
						class={proposal.status === 'applied'
							? 'text-(--dana-success)'
							: proposal.status === 'partial'
								? 'text-warning'
								: ''}>{statusText}</span
					>
					<span aria-hidden="true">·</span>
					<span
						>{tr('{{n}} items', {
							count: proposal.items.length,
							n: num(proposal.items.length)
						})}</span
					>
					{#if proposal.time_zone}
						<span aria-hidden="true">·</span>
						<span>{tr('Time zone')}: <bdi dir="ltr">{proposal.time_zone}</bdi></span>
					{/if}
				</p>
			</div>
			{#if applying}<Spinner className="mt-0.5 size-4 text-muted" />{/if}
		</header>

		{#if pending && waiting > 1}
			<div class="px-3 pb-1">
				<button
					type="button"
					class="rounded-md py-1 text-xs text-muted underline-offset-2 transition hover:text-content hover:underline disabled:opacity-50 pointer-coarse:min-h-9"
					disabled={!!busy}
					on:click={toggleAll}
				>
					{count === waiting ? tr('Clear selection') : tr('Select all')}
				</button>
			</div>
		{/if}

		<ul class="divide-y divide-border border-t border-border">
			{#each proposal.items as item (item.id)}
				{@const selectable = pending && item.status === 'proposed'}
				{@const details = buildDetails(item, tr, lang)}
				<li>
					<svelte:element
						this={selectable ? 'label' : 'div'}
						class="flex items-start gap-3 px-3 py-2.5 {selectable
							? 'cursor-pointer transition hover:bg-elevated'
							: ''}"
					>
						<span class="mt-0.5 flex size-5 shrink-0 items-center justify-center">
							{#if selectable}
								<input
									type="checkbox"
									class="size-4 rounded"
									checked={selection.has(item.id)}
									disabled={!!busy}
									aria-label={tr('Approve “{{title}}”', { title: item.show.title ?? '' })}
									on:change={(event) => toggle(item.id, event.currentTarget.checked)}
								/>
							{:else if item.status === 'done'}
								<span class="text-(--dana-success)"
									><Icon name="check" size={18} strokeWidth={2.2} /></span
								>
							{:else if item.status === 'failed'}
								<span class="text-danger"><Icon name="alert" size={18} /></span>
							{:else if item.status === 'unverified'}
								<span class="text-(--dana-warning)"><Icon name="alert" size={18} /></span>
							{:else if item.status === 'skipped'}
								<span class="text-muted"><Icon name="close" size={16} /></span>
							{:else}
								<Spinner className="size-4 text-muted" />
							{/if}
						</span>

						<span class="min-w-0 flex-1">
							<span class="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs text-muted">
								<span class="inline-flex items-center gap-1">
									<Icon name={KIND_ICONS[item.kind] ?? 'doc'} size={14} />
									{kindLabel(item.kind, tr)}
								</span>
								{#if !selectable && itemStatusText(item)}
									<span
										class="font-medium {item.status === 'done'
											? 'text-(--dana-success)'
											: item.status === 'failed'
												? 'text-danger'
												: item.status === 'unverified'
													? 'text-(--dana-warning)'
													: ''}">{itemStatusText(item)}</span
									>
								{/if}
							</span>

							<span
								class="mt-0.5 block text-sm font-medium leading-5 break-words {item.status ===
									'skipped' && !pending
									? 'text-muted'
									: ''}"
								dir="auto">{item.show.title ?? ''}</span
							>

							{#if details.length}
								<dl class="mt-1 space-y-0.5">
									{#each details as line}
										<div class="flex flex-wrap gap-x-1.5 text-xs leading-5">
											<dt class="shrink-0 text-muted">{line.label}</dt>
											<dd class="min-w-0 break-words">
												{#if line.before}
													<span class="text-muted line-through decoration-1">
														{#if line.before.raw}<bdi dir="ltr" class="font-mono"
																>{line.before.text}</bdi
															>{:else}<bdi>{line.before.text}</bdi>{/if}
													</span>
													<span class="inline-block align-middle text-muted"
														><Icon name="chevron-right" size={12} directional /></span
													>
												{/if}
												<span>
													{#if line.value.raw}<bdi dir="ltr" class="font-mono"
															>{line.value.text}</bdi
														>{:else}<bdi>{line.value.text}</bdi>{/if}
													{#if line.value.alt}<span class="text-muted">({line.value.alt})</span
														>{/if}
												</span>
											</dd>
										</div>
									{/each}
								</dl>
							{/if}

							{#if item.kind === 'integration_call'}
								<CallEffectsBlock
									{proposalId}
									{item}
									{pending}
									onSaved={(saved) => {
										requestNumber++;
										take(saved);
									}}
								/>
							{/if}

							{#if item.status === 'failed' && item.error}
								<span class="mt-1 block text-xs text-danger break-words" dir="auto" role="status"
									>{item.error}</span
								>
							{/if}
							{#if item.status === 'unverified'}
								<span class="mt-1 block text-xs break-words" dir="auto" role="status">
									{tr('It may or may not have happened. Check before sending it again.')}
									{#if item.error}<span class="text-muted"> ({item.error})</span>{/if}
								</span>
								<span class="mt-1.5 flex flex-wrap gap-1.5">
									<button
										type="button"
										class="dana-proposal-settle"
										disabled={!!busy}
										on:click={() => settle(item, 'done')}>{tr('It went through')}</button
									>
									<button
										type="button"
										class="dana-proposal-settle"
										disabled={!!busy}
										on:click={() => settle(item, 'failed')}>{tr('It didn’t happen')}</button
									>
									<button
										type="button"
										class="dana-proposal-settle"
										disabled={!!busy}
										on:click={() => sendAgain(item)}>{tr('Send again')}</button
									>
								</span>
							{/if}
							{#if item.status === 'done' && item.kind === 'integration_call' && evidenceText(item)}
								<span class="mt-1 block text-xs text-muted break-words" dir="auto">
									{#if item.evidence?.link}<a
											href={item.evidence.link}
											target="_blank"
											rel="noopener noreferrer"
											class="underline underline-offset-2">{evidenceText(item)}</a
										>{:else}{evidenceText(item)}{/if}
								</span>
							{/if}
							{#if item.status === 'done'}
								<a
									href={itemHref(item)}
									class="mt-1 inline-block rounded text-xs font-medium underline underline-offset-2 hover:text-muted focus-visible:outline-2 focus-visible:outline-(--dana-focus)"
									>{viewLabel(item)}</a
								>
							{/if}
						</span>
					</svelte:element>
				</li>
			{/each}
		</ul>

		{#if actionError}
			<p
				class="border-t border-border px-3 py-2 text-xs text-danger break-words"
				role="alert"
				dir="auto"
			>
				{actionError}
			</p>
		{/if}

		{#if pending || canRetry(proposal)}
			<footer class="flex flex-wrap items-center gap-2 border-t border-border px-3 py-2.5">
				{#if pending}
					<button
						type="button"
						class="inline-flex min-h-9 grow items-center justify-center gap-1.5 rounded-xl bg-primary px-4 py-2 text-sm font-medium text-(--dana-on-primary) transition hover:bg-primary-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--dana-focus) disabled:opacity-50 pointer-coarse:min-h-11 sm:grow-0"
						disabled={!!busy || count === 0}
						on:click={approve}
					>
						{#if busy === 'apply'}<Spinner className="size-4" />{/if}
						{tr('Approve selected ({{n}})', { n: num(count) })}
					</button>
					<button
						type="button"
						class="inline-flex min-h-9 items-center justify-center gap-1.5 rounded-xl border border-border px-4 py-2 text-sm font-medium transition hover:bg-elevated focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--dana-focus) disabled:opacity-50 pointer-coarse:min-h-11"
						disabled={!!busy}
						on:click={reject}
					>
						{#if busy === 'reject'}<Spinner className="size-4" />{/if}
						{tr('Reject')}
					</button>
				{:else}
					<button
						type="button"
						class="inline-flex min-h-9 grow items-center justify-center gap-1.5 rounded-xl bg-primary px-4 py-2 text-sm font-medium text-(--dana-on-primary) transition hover:bg-primary-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--dana-focus) disabled:opacity-50 pointer-coarse:min-h-11 sm:grow-0"
						disabled={!!busy}
						on:click={retry}
					>
						{#if busy === 'apply'}<Spinner className="size-4" />{/if}
						{tr('Retry failed ({{n}})', { n: num(failed) })}
					</button>
				{/if}
			</footer>
		{/if}
	{/if}
</section>

<style>
	.dana-proposal-settle {
		min-height: 2rem;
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
