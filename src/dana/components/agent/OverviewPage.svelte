<script lang="ts">
	import { danaToken } from '$dana/lib/auth';
	// Today: the assistant's front door (the page at /agent). It answers three questions: what needs me, what is the
	// assistant working on, what did it finish. At the top, a box to hand it new work. Everything
	// shown is read from the server; a part that cannot be read says so instead of pretending.
	import { getContext, onDestroy, onMount } from 'svelte';
	import type { Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';
	import { toast } from 'svelte-sonner';

	import { socket, user } from '$lib/stores';
	import AttentionActions from '$dana/components/agent/AttentionActions.svelte';
	import { formatDay } from '$dana/lib/dates';
	import { calendarPref } from '$dana/lib/stores/calendar';
	import Spinner from '$lib/components/common/Spinner.svelte';
	import Icon from '$dana/components/ui/Icon.svelte';
	import AgentPageShell from '$dana/components/agent/AgentPageShell.svelte';
	import AgentUnavailable from '$dana/components/agent/AgentUnavailable.svelte';
	import ProposalCard from '$dana/components/chat/ProposalCard.svelte';
	import {
		getDanaTasks,
		listDanaProposals,
		type DanaProposal,
		type DanaTask
	} from '$dana/lib/apis/dana';
	import { executionStatus, formatWhen } from '$dana/lib/agentWork';
	import { listenDanaEvents } from '$dana/lib/danaEvents';
	import { getActiveLocale } from '$dana/lib/i18n/locale';
	import {
		greeting,
		quickActions,
		recentItems,
		runningNow,
		upcomingItems,
		type QuickAction,
		type RecentState
	} from '$dana/lib/overview';
	import { getConnections, type ConnectionApp } from '$dana/lib/apis/danaConnections';
	import { openPrimaryConversation } from '$dana/lib/openPrimary';
	import {
		danaAgent,
		danaAgentSettled,
		displayAgentName,
		loadDanaAgent
	} from '$dana/lib/stores/agent';
	import {
		attentionCount,
		attentionItems,
		attentionState,
		refreshAttention,
		watchAttention
	} from '$dana/lib/stores/attention';
	import { localizeDigits } from '$dana/lib/utils/digits';
	import type { AttentionItem } from '$dana/lib/attention';

	const i18n = getContext<Writable<i18nType>>('i18n');

	const SHOWN_APPROVALS = 3;

	let request = '';
	let sending = false;
	let tasks: DanaTask[] = [];
	let applied: DanaProposal[] = [];
	let apps: ConnectionApp[] | null = null;
	let extrasLoaded = false;
	let extrasError = '';
	let extrasNumber = 0;
	let timer: ReturnType<typeof setTimeout>;
	let now = new Date();

	$: tr = (key: string, options?: Record<string, unknown>) => $i18n.t(key, options) as string;
	$: lang = $i18n ? getActiveLocale() : 'en-US';
	$: name = displayAgentName($danaAgent, (key) => $i18n.t(key) as string);
	$: hello = greeting(now.getHours(), $user?.name, tr);
	$: loaded = $attentionState.loaded;
	$: errors = $attentionState.errors;
	$: workflows = $attentionState.workflows;

	$: approvals = $attentionItems.filter(
		(item): item is Extract<AttentionItem, { type: 'approval' }> => item.type === 'approval'
	);
	$: failedItems = $attentionItems.filter((item) => item.type === 'workflow_failed');
	$: noticeCount = $attentionCount.notices;
	$: shownApprovals = approvals.slice(0, SHOWN_APPROVALS);
	$: moreApprovals = Math.max(0, approvals.length - shownApprovals.length);
	$: moreSummary = [
		failedItems.length
			? tr('{{n}} workflows failed', { n: localizeDigits(failedItems.length, lang) })
			: '',
		noticeCount ? tr('{{n}} notifications', { n: localizeDigits(noticeCount, lang) }) : '',
		moreApprovals ? tr('{{n}} more approvals', { n: localizeDigits(moreApprovals, lang) }) : ''
	]
		.filter(Boolean)
		.join(' · ');

	$: running = runningNow(workflows);
	$: waiting = workflows.filter((workflow) => executionStatus(workflow) === 'awaiting_approval');
	$: upcoming = upcomingItems(workflows, tasks, now, 5);
	$: recent = recentItems(workflows, tasks, applied, 5);

	$: allQuiet =
		loaded &&
		extrasLoaded &&
		!errors.proposals &&
		!errors.workflows &&
		!extrasError &&
		!approvals.length &&
		!failedItems.length &&
		!noticeCount &&
		!running.length &&
		!waiting.length &&
		!upcoming.length;
	$: actions = quickActions(apps);

	const runAction = async (action: QuickAction) => {
		if (sending) return;
		sending = true;
		try {
			// A reminder is left open for the person to finish, so it ends with a space to type after.
			const text = tr(action.text);
			await openPrimaryConversation({ prefill: action.send ? text : `${text} `, send: action.send });
		} catch (error) {
			toast.error(error instanceof Error ? error.message : String(error));
		} finally {
			sending = false;
		}
	};

	const stateIcon: Record<RecentState, 'check' | 'close' | 'clock' | 'alert'> = {
		completed: 'check',
		approved: 'check',
		rejected: 'close',
		expired: 'clock',
		failed: 'alert'
	};
	const stateTone: Record<RecentState, string> = {
		completed: 'text-(--dana-success)',
		approved: 'text-(--dana-success)',
		rejected: 'text-muted',
		expired: 'text-muted',
		failed: 'text-danger'
	};
	$: stateLabel = (state: RecentState) =>
		({
			completed: tr('Completed'),
			approved: tr('Approved'),
			rejected: tr('Rejected'),
			expired: tr('Expired'),
			failed: tr('Failed')
		})[state];

	const loadExtras = async () => {
		const number = ++extrasNumber;
		const token = danaToken();
		const [taskResult, appliedResult, connectionsResult] = await Promise.allSettled([
			getDanaTasks(token),
			listDanaProposals(token, 'applied'),
			getConnections(token)
		]);
		if (number !== extrasNumber) return;
		// Not being able to read the connections only means fewer suggestions, not an error to show.
		apps = connectionsResult.status === 'fulfilled' ? connectionsResult.value.apps : null;
		if (taskResult.status === 'fulfilled') tasks = taskResult.value;
		if (appliedResult.status === 'fulfilled') applied = appliedResult.value;
		extrasError =
			taskResult.status === 'rejected'
				? String(taskResult.reason?.message ?? taskResult.reason)
				: appliedResult.status === 'rejected'
					? String(appliedResult.reason?.message ?? appliedResult.reason)
					: '';
		extrasLoaded = true;
		now = new Date();
	};

	const changed = () => {
		clearTimeout(timer);
		timer = setTimeout(() => void loadExtras(), 300);
	};

	let stopWatching = () => {};
	let stopEvents = () => {};
	$: {
		stopWatching();
		stopWatching = watchAttention($socket);
		stopEvents();
		stopEvents = listenDanaEvents($socket, (event) => {
			if (event.type === 'dana:tasks:changed' || event.type === 'dana:proposal:changed') changed();
		});
	}

	onMount(() => {
		void loadDanaAgent(danaToken());
		void refreshAttention();
		void loadExtras();
	});
	onDestroy(() => {
		clearTimeout(timer);
		stopWatching();
		stopEvents();
	});

	const send = async () => {
		const text = request.trim();
		if (!text || sending) return;
		sending = true;
		try {
			// The conversation opens and the request is sent in it: the same path as typing it there.
			await openPrimaryConversation({ prefill: text, send: true });
			request = '';
		} catch (error) {
			toast.error(error instanceof Error ? error.message : String(error));
		} finally {
			sending = false;
		}
	};

	const onKeydown = (event: KeyboardEvent) => {
		if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
			event.preventDefault();
			void send();
		}
	};

	$: when = (date: Date) => formatWhen(date, lang, $calendarPref);

	const headingClass = 'px-1 text-xs font-semibold text-muted';
	const rowClass =
		'flex min-w-0 items-start gap-3 rounded-lg px-2 py-2 transition hover:bg-black/[0.035] dark:hover:bg-white/[0.045] touch:min-h-11 focus-ring';
	const linkClass =
		'inline-flex min-h-8 items-center gap-1 text-xs font-medium text-content underline-offset-2 hover:underline touch:min-h-11 focus-ring';
</script>

<AgentPageShell title={tr('Today')} width="max-w-3xl">
	{#if $danaAgentSettled && $danaAgent && !$danaAgent.available}
		<AgentUnavailable />
	{:else}
		<header class="flex flex-col gap-3 pt-2">
			<div class="px-1">
				<h2 class="text-xl font-semibold leading-8" dir="auto">{hello}</h2>
				<p class="text-sm text-muted" data-today-date>
					<bdi>{formatDay(now, lang, $calendarPref)}</bdi>
				</p>
				{#if loaded && !errors.proposals && $attentionCount.total > 0}
					<p class="pt-1 text-sm" data-review-count>
						{tr('You have {{n}} things to review', {
							count: $attentionCount.total,
							n: localizeDigits($attentionCount.total, lang)
						})}
					</p>
				{/if}
			</div>
			<form
				class="flex items-end gap-2 rounded-2xl border border-border bg-surface px-3 py-2 focus-within:border-(--dana-accent)"
				on:submit|preventDefault={send}
				aria-label={tr('Give {{name}} something to do', { name })}
			>
				<textarea
					id="overview-request"
					class="max-h-48 min-h-10 w-full resize-none bg-transparent py-1.5 text-sm leading-6 outline-none placeholder:text-muted"
					dir="auto"
					rows="2"
					maxlength="8000"
					placeholder={tr('Give {{name}} a task…', { name })}
					aria-label={tr('Give {{name}} something to do', { name })}
					disabled={sending}
					bind:value={request}
					on:keydown={onKeydown}
				></textarea>
				<button
					type="submit"
					class="relative flex size-9 shrink-0 items-center justify-center rounded-full bg-(--dana-primary) text-(--dana-on-primary) transition hover:opacity-90 disabled:opacity-40 touch:size-11 focus-ring"
					disabled={sending || !request.trim()}
					aria-label={tr('Send to {{name}}', { name })}
					title={tr('Send to {{name}}', { name })}
				>
					{#if sending}<Spinner className="size-4" />{:else}<Icon
							name="send"
							size={18}
							strokeWidth={2}
						/>{/if}
				</button>
			</form>
		</header>

		{#if allQuiet}
			<!-- Nothing needs me, nothing runs, nothing is scheduled: one calm message, not three empty sections. -->
			<section
				class="flex flex-col gap-3 rounded-2xl border border-border bg-surface px-4 py-4"
				aria-labelledby="overview-quiet"
				data-empty="all"
			>
				<div class="flex items-start gap-3">
					<span class="mt-0.5 text-(--dana-success)"><Icon name="check" size={20} strokeWidth={2} /></span>
					<div class="min-w-0">
						<h2 id="overview-quiet" class="text-sm font-semibold">{tr("You're all caught up")}</h2>
						<p class="text-sm text-muted">{tr('Nothing needs your attention right now.')}</p>
					</div>
				</div>
				<ul class="flex flex-wrap gap-2" aria-label={tr('Suggestions')}>
					{#each actions as action (action.id)}
						<li>
							<button
								type="button"
								class="inline-flex min-h-9 items-center rounded-full border border-border px-3 text-sm transition hover:bg-black/[0.035] disabled:opacity-50 dark:hover:bg-white/[0.045] touch:min-h-11 focus-ring"
								data-quick-action={action.id}
								disabled={sending}
								on:click={() => runAction(action)}
							>
								{tr(action.label)}
							</button>
						</li>
					{/each}
				</ul>
			</section>
		{:else}
		<!-- 1. What needs me -->
		<section class="flex flex-col gap-2" aria-labelledby="overview-attention">
			<div class="flex items-baseline justify-between gap-3">
				<h2 id="overview-attention" class={headingClass}>{tr('Needs your attention')}</h2>
				<a href="/agent/attention" class={linkClass}>
					{tr('View all')}
					<Icon name="chevron-right" size={14} strokeWidth={2} directional />
				</a>
			</div>
			{#if !loaded}
				<div class="flex justify-center py-4 text-muted" role="status" aria-label={tr('Loading')}>
					<Spinner className="size-4" />
				</div>
			{:else if errors.proposals}
				<div class="flex flex-wrap items-center justify-between gap-2 px-1" role="alert">
					<p class="text-sm text-danger" dir="auto">{errors.proposals}</p>
					<button type="button" class="{linkClass} underline" on:click={() => refreshAttention()}
						>{tr('Retry')}</button
					>
				</div>
			{:else if !approvals.length && !failedItems.length && !noticeCount}
				<p class="flex items-center gap-2 px-1 py-1 text-sm text-muted" data-empty="attention">
					<span class="text-(--dana-success)"><Icon name="check" size={16} strokeWidth={2} /></span>
					{tr('Nothing needs your attention.')}
				</p>
			{:else}
				{#if shownApprovals.length}
					<ul class="flex flex-col gap-3">
						{#each shownApprovals as item (item.proposal.id)}
							<li data-attention="approval" class="flex flex-col gap-2">
								<ProposalCard proposalId={item.proposal.id} />
								<AttentionActions {item} />
							</li>
						{/each}
					</ul>
				{/if}
				{#if moreSummary}
					<a href="/agent/attention" class={rowClass}>
						<span class="mt-0.5 text-muted"><Icon name="alert" size={16} strokeWidth={1.75} /></span
						>
						<span class="min-w-0 text-sm" dir="auto">{moreSummary}</span>
					</a>
				{/if}
			{/if}
		</section>

		<!-- 2. What is the assistant working on -->
		<section class="flex flex-col gap-1" aria-labelledby="overview-working">
			<div class="flex items-baseline justify-between gap-3">
				<h2 id="overview-working" class={headingClass}>{tr('In progress')}</h2>
				<a href="/agent/work" class={linkClass}>
					{tr('View all')}
					<Icon name="chevron-right" size={14} strokeWidth={2} directional />
				</a>
			</div>
			{#if !loaded}
				<div class="flex justify-center py-4 text-muted" role="status" aria-label={tr('Loading')}>
					<Spinner className="size-4" />
				</div>
			{:else if errors.workflows}
				<p class="px-1 text-sm text-muted" dir="auto">{errors.workflows}</p>
			{:else if !running.length && !waiting.length}
				<p class="px-1 py-1 text-sm text-muted" data-empty="working">
					{tr('Nothing is running right now.')}
				</p>
			{:else}
				<ul>
					{#each running as workflow (workflow.id)}
						<li>
							<a href="/agent/work" class={rowClass} data-working="running">
								<span class="mt-0.5 text-muted"><Spinner className="size-4" /></span>
								<span class="min-w-0 flex-1">
									<bdi dir="auto" class="line-clamp-1 text-sm">{workflow.name}</bdi>
									<span class="block text-xs text-muted">{tr('Running now')}</span>
								</span>
							</a>
						</li>
					{/each}
					{#each waiting.filter((workflow) => !workflow.running) as workflow (workflow.id)}
						<li>
							<a
								href="/agent/attention?proposal={workflow.approval_proposal_ids?.[0] ?? ''}"
								class={rowClass}
								data-working="awaiting"
							>
								<span class="mt-0.5 text-muted"
									><Icon name="pause" size={16} strokeWidth={1.75} /></span
								>
								<span class="min-w-0 flex-1">
									<bdi dir="auto" class="line-clamp-1 text-sm">{workflow.name}</bdi>
									<span class="block text-xs text-muted">{tr('Waiting for your approval')}</span>
								</span>
							</a>
						</li>
					{/each}
				</ul>
			{/if}
		</section>

		<!-- Coming up -->
		<section class="flex flex-col gap-1" aria-labelledby="overview-upcoming">
			<h2 id="overview-upcoming" class={headingClass}>{tr('Coming up')}</h2>
			{#if !loaded || !extrasLoaded}
				<div class="flex justify-center py-4 text-muted" role="status" aria-label={tr('Loading')}>
					<Spinner className="size-4" />
				</div>
			{:else if !upcoming.length}
				<p class="px-1 py-1 text-sm text-muted" data-empty="upcoming">
					{tr('Nothing is scheduled.')}
				</p>
			{:else}
				<ul>
					{#each upcoming as item (item.kind + item.id)}
						<li>
							<a href={item.href} class={rowClass}>
								<span class="mt-0.5 text-muted"
									><Icon
										name={item.kind === 'task' ? 'tasks' : 'calendar'}
										size={16}
										strokeWidth={1.5}
									/></span
								>
								<span class="min-w-0 flex-1">
									<bdi dir="auto" class="line-clamp-1 text-sm">{item.title}</bdi>
									<span
										class="block text-xs {item.kind === 'task' && item.overdue
											? 'text-danger'
											: 'text-muted'}"
									>
										{item.kind === 'task'
											? item.overdue
												? tr('Task, overdue')
												: tr('Task')
											: tr('Scheduled')} · <bdi>{when(item.at)}</bdi>
									</span>
								</span>
							</a>
						</li>
					{/each}
				</ul>
			{/if}
			{#if extrasError}
				<p class="px-1 text-xs text-muted" dir="auto">{extrasError}</p>
			{/if}
		</section>

		{/if}

		{#if !allQuiet || recent.length}
		<!-- 3. What finished -->
		<section class="flex flex-col gap-1" aria-labelledby="overview-recent">
			<h2 id="overview-recent" class={headingClass}>{tr('Recent activity')}</h2>
			{#if !loaded || !extrasLoaded}
				<div class="flex justify-center py-4 text-muted" role="status" aria-label={tr('Loading')}>
					<Spinner className="size-4" />
				</div>
			{:else if !recent.length}
				<p class="px-1 py-1 text-sm text-muted" data-empty="recent">
					{tr('Nothing has finished yet.')}
				</p>
			{:else}
				<ul>
					{#each recent as item (item.kind + item.id)}
						<li>
							<a href={item.href} class={rowClass}>
								<span class="mt-0.5 {stateTone[item.state]}" data-state={item.state}
									><Icon name={stateIcon[item.state]} size={16} strokeWidth={2} /></span
								>
								<span class="min-w-0 flex-1">
									<bdi dir="auto" class="line-clamp-1 text-sm">{item.title}</bdi>
									{#if item.summary}
										<span class="line-clamp-2 text-xs leading-5 text-muted" dir="auto"
											>{item.summary}</span
										>
									{/if}
									<span class="block text-xs text-muted"
										>{stateLabel(item.state)} · <bdi>{when(item.at)}</bdi></span
									>
								</span>
							</a>
						</li>
					{/each}
				</ul>
			{/if}
		</section>
		{/if}
	{/if}
</AgentPageShell>
