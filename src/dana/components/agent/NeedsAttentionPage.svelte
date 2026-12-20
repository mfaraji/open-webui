<script lang="ts">
	import { danaToken } from '$dana/lib/auth';
	// Needs attention: one inbox for everything that waits for the person: proposed changes to
	// tasks, the calendar and external services (approved here with the same card and safety as in
	// the conversation), workflows whose last run failed, and notifications that matter. Each item
	// links back to where it came from.
	import { getContext, onDestroy, onMount, tick } from 'svelte';
	import type { Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';
	import { toast } from 'svelte-sonner';

	import { page } from '$app/stores';
	import { socket } from '$lib/stores';
	import { inboxLabels } from '$lib/apis/notifications/inbox';
	import Spinner from '$lib/components/common/Spinner.svelte';
	import Icon from '$dana/components/ui/Icon.svelte';
	import AgentPageShell from '$dana/components/agent/AgentPageShell.svelte';
	import AgentUnavailable from '$dana/components/agent/AgentUnavailable.svelte';
	import ProposalCard from '$dana/components/chat/ProposalCard.svelte';
	import AttentionActions from '$dana/components/agent/AttentionActions.svelte';
	import { actOnWorkflow, type AgentWorkflow } from '$dana/lib/apis/dana';
	import { secondsToDate } from '$dana/lib/agentWork';
	import { formatDateTime, formatSnoozeEnd } from '$dana/lib/dates';
	import { calendarPref } from '$dana/lib/stores/calendar';
	import {
		approvalCategoryLabel,
		attentionOrigin,
		itemKey,
		type AttentionItem,
		type NoticeLike
	} from '$dana/lib/attention';
	import { danaInboxKey, danaInboxParams } from '$dana/lib/inboxLabels';
	import { getActiveLocale } from '$dana/lib/i18n/locale';
	import { danaAgent, displayAgentName } from '$dana/lib/stores/agent';
	import {
		attentionCount,
		attentionItems,
		attentionState,
		dismissedItems,
		refreshAttention,
		restoreItem,
		snoozedItems,
		watchAttention
	} from '$dana/lib/stores/attention';
	import { localizeDigits } from '$dana/lib/utils/digits';

	const i18n = getContext<Writable<i18nType>>('i18n');

	let busy: Record<string, string> = {};
	// Approvals the person has seen here stay on the page after they are decided, so the result of
	// "Approve" is visible; they are gone the next time the page opens.
	let seen: Extract<AttentionItem, { type: 'approval' }>[] = [];

	$: tr = (key: string, options?: Record<string, unknown>) => $i18n.t(key, options) as string;
	$: lang = $i18n ? getActiveLocale() : 'en-US';
	$: name = displayAgentName($danaAgent, (key) => $i18n.t(key) as string);
	$: highlight = $page.url.searchParams.get('proposal');
	$: loaded = $attentionState.loaded;
	$: errors = $attentionState.errors;
	$: failedToLoad = !!errors.proposals;

	$: approvals = $attentionItems.filter(
		(item): item is Extract<AttentionItem, { type: 'approval' }> => item.type === 'approval'
	);
	$: {
		const known = new Set(seen.map((item) => item.proposal.id));
		const fresh = approvals.filter((item) => !known.has(item.proposal.id));
		if (fresh.length) seen = [...seen, ...fresh];
	}
	$: shownApprovals = seen.map(
		(entry) => approvals.find((item) => item.proposal.id === entry.proposal.id) ?? entry
	);
	$: failed = $attentionItems.filter(
		(item): item is Extract<AttentionItem, { type: 'workflow_failed' }> =>
			item.type === 'workflow_failed'
	);
	$: notices = $attentionItems.filter(
		(item): item is Extract<AttentionItem, { type: 'notice' }> => item.type === 'notice'
	);
	$: empty =
		loaded &&
		!failedToLoad &&
		!errors.workflows &&
		!shownApprovals.length &&
		!failed.length &&
		!notices.length;

	let stopWatching = () => {};
	$: {
		stopWatching();
		stopWatching = watchAttention($socket);
	}
	onMount(() => void refreshAttention());
	onDestroy(() => stopWatching());

	// Bring the approval a link pointed at into view (`/agent/attention?proposal=<id>`).
	$: if (highlight && loaded)
		void tick().then(() =>
			document.getElementById(`attention-${highlight}`)?.scrollIntoView({ block: 'center' })
		);

	const message = (error: unknown) => (error instanceof Error ? error.message : String(error));

	const runAgain = async (workflow: AgentWorkflow) => {
		if (busy[workflow.id]) return;
		busy = { ...busy, [workflow.id]: 'run' };
		try {
			const key = crypto.randomUUID?.() ?? `${Date.now()}-${Math.random()}`;
			const result = await actOnWorkflow(danaToken(), workflow.id, 'run', key);
			if (result.already_running)
				toast.info(tr('“{{workflow}}” is already running.', { workflow: workflow.name }));
			else toast.success(tr('{{name}} started “{{workflow}}”.', { name, workflow: workflow.name }));
			setTimeout(() => void refreshAttention(), 1500);
		} catch (error) {
			toast.error(message(error));
		} finally {
			busy = Object.fromEntries(Object.entries(busy).filter(([id]) => id !== workflow.id));
		}
	};

	const restore = async (item: AttentionItem) => {
		const key = itemKey(item);
		if (busy[key]) return;
		busy = { ...busy, [key]: 'restore' };
		try {
			await restoreItem(item);
		} catch (error) {
			toast.error(message(error));
		} finally {
			busy = Object.fromEntries(Object.entries(busy).filter(([id]) => id !== key));
		}
	};

	/** A one-line name for an item set aside. */
	const titleOf = (item: AttentionItem): string =>
		item.type === 'approval'
			? item.proposal.title
			: item.type === 'workflow_failed'
				? item.workflow.name
				: noticeText(item.notice);

	const noticeText = (notice: NoticeLike): string => {
		const key = danaInboxKey({
			event_type: notice.event_type,
			title: notice.title,
			data: notice.data as never
		});
		const label = inboxLabels[key];
		return label
			? tr(
					label,
					danaInboxParams(
						{ event_type: notice.event_type, title: notice.title, data: notice.data as never },
						lang
					)
				)
			: (notice.title ?? '');
	};

	$: noticeWhen = (notice: NoticeLike) => {
		const value = Number(notice.created_at);
		return Number.isFinite(value) && value > 0
			? formatDateTime(new Date(Math.floor(value / 1e6)), lang, $calendarPref)
			: '';
	};

	const linkClass =
		'inline-flex min-h-8 items-center gap-1 text-xs font-medium text-content underline-offset-2 hover:underline pointer-coarse:min-h-11 focus-ring';
	const buttonClass =
		'inline-flex min-h-9 items-center justify-center gap-1.5 rounded-lg border border-border px-3 text-xs font-medium transition hover:bg-black/[0.035] disabled:opacity-60 dark:hover:bg-white/[0.045] pointer-coarse:min-h-11 focus-ring';
	const headingClass = 'px-1 text-xs font-semibold text-muted';
</script>

<AgentPageShell title={tr('Needs attention')}>
	{#if $danaAgent && !$danaAgent.available}
		<AgentUnavailable />
	{:else}
		<p class="px-1 text-xs leading-5 text-muted">
			{tr(
				'Changes {{name}} proposes and problems that need you. Nothing is changed until you approve it.',
				{ name }
			)}
		</p>

		{#if !loaded}
			<div class="flex justify-center py-10 text-muted" role="status" aria-label={tr('Loading')}>
				<Spinner className="size-5" />
			</div>
		{/if}

		{#if loaded && failedToLoad}
			<div
				class="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border px-4 py-3"
				role="alert"
			>
				<p class="min-w-0 text-sm text-danger" dir="auto">{errors.proposals}</p>
				<button type="button" class={buttonClass} on:click={() => refreshAttention()}
					>{tr('Retry')}</button
				>
			</div>
		{/if}

		{#if loaded && errors.workflows}
			<p class="px-1 text-xs leading-5 text-muted" dir="auto" data-note="workflows">
				{tr('Failed work could not be checked: {{error}}', { error: errors.workflows })}
			</p>
		{/if}

		{#if empty}
			<div
				class="flex flex-col items-center gap-2 rounded-2xl border border-dashed border-border px-4 py-10 text-center"
				data-empty="attention"
			>
				<span class="text-(--dana-success)"><Icon name="check" size={28} strokeWidth={1.5} /></span>
				<p class="text-sm font-medium">{tr('You are all caught up')}</p>
				<p class="max-w-xs text-xs leading-5 text-muted" dir="auto">
					{tr('When {{name}} needs a decision, or something fails, it shows up here.', { name })}
				</p>
			</div>
		{/if}

		{#if shownApprovals.length}
			<section class="flex flex-col gap-2" aria-labelledby="attention-approvals">
				<h2 id="attention-approvals" class={headingClass}>
					{tr('Waiting for your decision')}
					<bdi>{localizeDigits(shownApprovals.length, lang)}</bdi>
				</h2>
				<ul class="flex flex-col gap-3">
					{#each shownApprovals as item (item.proposal.id)}
						{@const origin = attentionOrigin(item)}
						<li
							id="attention-{item.proposal.id}"
							class="flex flex-col gap-1.5 rounded-xl {highlight === item.proposal.id
								? 'ring-2 ring-(--dana-accent)'
								: ''}"
							data-attention="approval"
						>
							<div class="flex flex-wrap items-center justify-between gap-x-3 px-1">
								<span class="text-xs text-muted">{approvalCategoryLabel(item.category, tr)}</span>
								{#if origin}
									<a href={origin.href} class={linkClass}>
										{tr('Open conversation')}
										<Icon name="chevron-right" size={14} strokeWidth={2} directional />
									</a>
								{/if}
							</div>
							<ProposalCard proposalId={item.proposal.id} />
							<AttentionActions {item} />
						</li>
					{/each}
				</ul>
			</section>
		{/if}

		{#if failed.length}
			<section class="flex flex-col gap-2" aria-labelledby="attention-failed">
				<h2 id="attention-failed" class={headingClass}>
					{tr('Work that failed')} <bdi>{localizeDigits($attentionCount.failed, lang)}</bdi>
				</h2>
				<ul class="flex flex-col gap-2">
					{#each failed as item (item.id)}
						{@const workflow = item.workflow}
						{@const origin = attentionOrigin(item)}
						<li
							class="flex flex-col gap-2 rounded-xl border border-border bg-surface px-4 py-3"
							data-attention="workflow_failed"
						>
							<div class="flex items-start justify-between gap-3">
								<div class="min-w-0">
									<p class="text-sm font-medium" dir="auto">
										<bdi class="line-clamp-2">{workflow.name}</bdi>
									</p>
									{#if workflow.last_run?.error}
										<p class="mt-0.5 line-clamp-3 text-xs leading-5 text-danger" dir="auto">
											{workflow.last_run.error}
										</p>
									{/if}
								</div>
								{#if workflow.last_run}
									<time class="shrink-0 text-xs text-muted"
										><bdi
											>{formatDateTime(
												secondsToDate(workflow.last_run.created_at),
												lang,
												$calendarPref
											)}</bdi
										></time
									>
								{/if}
							</div>
							<div class="flex flex-wrap items-center gap-2">
								<button
									type="button"
									class={buttonClass}
									disabled={!!busy[workflow.id]}
									on:click={() => runAgain(workflow)}
								>
									{#if busy[workflow.id]}<Spinner className="size-3.5" />{/if}
									{tr('Run again')}
								</button>
								<a href="/agent/work" class={linkClass}>{tr('Open in Ongoing work')}</a>
								{#if origin && origin.kind === 'conversation'}
									<a href={origin.href} class={linkClass}>{tr('Open full result')}</a>
								{/if}
							</div>
							<AttentionActions {item} flush />
						</li>
					{/each}
				</ul>
			</section>
		{/if}

		{#if notices.length}
			<section class="flex flex-col gap-2" aria-labelledby="attention-notices">
				<h2 id="attention-notices" class={headingClass}>
					{tr('Notifications')} <bdi>{localizeDigits($attentionCount.notices, lang)}</bdi>
				</h2>
				<ul class="flex flex-col gap-2">
					{#each notices as item (item.id)}
						{@const notice = item.notice}
						{@const origin = attentionOrigin(item)}
						<li
							class="flex flex-col gap-1.5 rounded-xl border border-border bg-surface px-4 py-3"
							data-attention="notice"
						>
							<p class="text-sm" dir="auto">{noticeText(notice)}</p>
							{#if notice.preview}
								<p class="line-clamp-2 text-xs leading-5 text-muted" dir="auto">{notice.preview}</p>
							{/if}
							<div class="flex flex-wrap items-center gap-2">
								{#if noticeWhen(notice)}<time class="text-xs text-muted"
										><bdi>{noticeWhen(notice)}</bdi></time
									>{/if}
								{#if origin}
									<a href={origin.href} class={linkClass}>{tr('Open conversation')}</a>
								{/if}
							</div>
							<AttentionActions {item} flush />
						</li>
					{/each}
				</ul>
			</section>
		{/if}

		{#if $snoozedItems.length}
			<section class="flex flex-col gap-2" aria-labelledby="attention-snoozed">
				<h2 id="attention-snoozed" class={headingClass}>
					{tr('Snoozed')} <bdi>{localizeDigits($snoozedItems.length, lang)}</bdi>
				</h2>
				<ul class="flex flex-col gap-1" data-section="snoozed">
					{#each $snoozedItems as entry (itemKey(entry.item))}
						<li
							class="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 rounded-xl border border-border px-4 py-2.5"
						>
							<div class="min-w-0">
								<p class="line-clamp-1 text-sm" dir="auto"><bdi>{titleOf(entry.item)}</bdi></p>
								<p class="text-xs text-muted">
									{tr('Returns {{when}}', {
										when: formatSnoozeEnd(
											new Date(Math.floor(entry.until / 1e6)),
											new Date(),
											lang,
											$calendarPref
										)
									})}
								</p>
							</div>
							<button
								type="button"
								class={buttonClass}
								disabled={!!busy[itemKey(entry.item)]}
								on:click={() => restore(entry.item)}
							>
								{tr('Bring back now')}
							</button>
						</li>
					{/each}
				</ul>
			</section>
		{/if}

		{#if $dismissedItems.length}
			<section class="flex flex-col gap-2" aria-labelledby="attention-dismissed">
				<h2 id="attention-dismissed" class={headingClass}>
					{tr('Dismissed')} <bdi>{localizeDigits($dismissedItems.length, lang)}</bdi>
				</h2>
				<p class="px-1 text-xs leading-5 text-muted">
					{tr('You can restore a dismissed item for {{n}} days.', {
						n: localizeDigits($attentionState.restoreDays, lang)
					})}
				</p>
				<ul class="flex flex-col gap-1" data-section="dismissed">
					{#each $dismissedItems as item (itemKey(item))}
						<li
							class="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 rounded-xl border border-border px-4 py-2.5"
						>
							<p class="line-clamp-1 min-w-0 text-sm text-muted" dir="auto">
								<bdi>{titleOf(item)}</bdi>
							</p>
							<button
								type="button"
								class={buttonClass}
								disabled={!!busy[itemKey(item)]}
								on:click={() => restore(item)}
							>
								{tr('Restore')}
							</button>
						</li>
					{/each}
				</ul>
			</section>
		{/if}
	{/if}
</AgentPageShell>
