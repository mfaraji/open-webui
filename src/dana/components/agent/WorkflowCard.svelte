<script lang="ts">
	import { danaToken } from '$dana/lib/auth';
	// One ongoing workflow: what it is, its state and schedule, the next run, its recent results,
	// and the controls. Changes are made by talking to the agent, so there is no editor here.
	import { createEventDispatcher, getContext } from 'svelte';
	import type { Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';

	import Spinner from '$lib/components/common/Spinner.svelte';
	import Icon from '$dana/components/ui/Icon.svelte';
	import { calendarPref } from '$dana/lib/stores/calendar';
	import { localizeDigits } from '$dana/lib/utils/digits';
	import { listWorkflowRuns, type AgentWorkflow, type WorkflowRun } from '$dana/lib/apis/dana';
	import {
		deliveryState,
		executionStatus,
		formatWhen,
		scheduleText,
		secondsToDate,
		type ExecutionStatus
	} from '$dana/lib/agentWork';

	export let workflow: AgentWorkflow;
	/** The action in flight for this workflow, if any. */
	export let busy: 'pause' | 'resume' | 'run' | 'stop' | null = null;
	export let name: string;
	export let lang: string;

	const i18n = getContext<Writable<i18nType>>('i18n');
	const dispatch = createEventDispatcher<{
		act: 'pause' | 'resume' | 'run' | 'stop';
		change: void;
	}>();

	let recentOpen = false;
	let recent: WorkflowRun[] = [];
	let recentLoading = false;
	let recentError = '';
	let recentFor = '';

	$: tr = (key: string, options?: Record<string, unknown>) => $i18n.t(key, options) as string;
	$: lifecycle = workflow.status;
	$: execution = executionStatus(workflow);
	$: waitingApprovals = workflow.approvals_waiting ?? 0;
	$: schedule = scheduleText(workflow.schedule, lang, tr);
	$: next = secondsToDate(workflow.next_run_at);
	$: ended = workflow.status === 'ended';
	$: paused = workflow.status === 'paused';
	$: lastRun = workflow.last_run;
	$: runs = recentOpen && recent.length ? recent : lastRun ? [lastRun] : [];

	const loadRecent = async () => {
		recentLoading = true;
		recentError = '';
		try {
			recent = await listWorkflowRuns(danaToken(), workflow.id, 10);
		} catch (error) {
			recentError = error instanceof Error ? error.message : String(error);
		} finally {
			recentLoading = false;
		}
	};

	// Reload the list while it is open when a new run lands.
	$: if (recentOpen && recentFor !== `${workflow.id}:${lastRun?.id ?? ''}`) {
		recentFor = `${workflow.id}:${lastRun?.id ?? ''}`;
		void loadRecent();
	}

	// Lifecycle (is it on at all) and execution (what its latest cycle is doing) are shown apart.
	const LIFECYCLE_LABEL = { active: 'Active', paused: 'Paused', ended: 'Ended' } as const;
	const EXECUTION_LABEL: Record<ExecutionStatus, string> = {
		scheduled: 'Scheduled',
		running: 'Running now',
		completed: 'Completed',
		awaiting_approval: 'Awaiting approval',
		failed: 'Failed'
	};
	const EXECUTION_TONE: Record<ExecutionStatus, string> = {
		scheduled: 'text-muted',
		running: 'text-content',
		completed: 'text-(--dana-success)',
		awaiting_approval: 'text-(--dana-accent)',
		failed: 'text-danger'
	};
	const DESTINATION_LABEL: Record<string, string> = {
		conversation: 'Card in the conversation and a notification',
		conversation_silent: 'Card in the conversation, no notification',
		origin: 'Card where it was set up and a notification',
		notification: 'Notification only'
	};
	const buttonClass =
		'inline-flex min-h-9 pointer-coarse:min-h-11 items-center justify-center gap-1.5 rounded-lg border border-border px-3 text-xs font-medium transition hover:bg-black/[0.035] dark:hover:bg-white/[0.045] focus-visible:outline-2 focus-visible:outline-(--dana-focus) disabled:opacity-60';
</script>

<li
	class="flex flex-col gap-3 rounded-2xl border border-border bg-surface px-4 py-3"
	data-workflow-id={workflow.id}
	data-lifecycle={lifecycle}
	data-execution={execution ?? 'none'}
>
	<div class="flex items-start justify-between gap-3">
		<div class="min-w-0">
			<h2 class="text-sm font-medium" dir="auto">
				<span class="line-clamp-2">{workflow.name}</span>
			</h2>
			{#if workflow.objective}
				<p class="mt-0.5 line-clamp-3 text-xs leading-5 text-muted" dir="auto">
					{workflow.objective}
				</p>
			{/if}
		</div>
		<span class="flex shrink-0 flex-col items-end gap-1">
			<span
				class="rounded-full border border-border px-2 py-0.5 text-xs font-medium text-muted"
				data-lifecycle-badge>{$i18n.t(LIFECYCLE_LABEL[lifecycle])}</span
			>
			{#if execution}
				<span
					class="rounded-full bg-elevated px-2 py-0.5 text-xs font-medium {EXECUTION_TONE[
						execution
					]}"
					data-execution-badge={execution}
					data-running={execution === 'running' ? '' : undefined}
					>{$i18n.t(EXECUTION_LABEL[execution])}</span
				>
			{/if}
		</span>
	</div>

	<dl class="grid gap-0.5 text-xs text-muted">
		<div class="flex flex-wrap gap-x-1">
			<dt>{$i18n.t('Schedule')}:</dt>
			<dd dir="auto">{schedule}</dd>
		</div>
		<div class="flex flex-wrap gap-x-1" data-reports-in={workflow.channel?.name ?? 'main'}>
			<dt>{$i18n.t('Reports in')}:</dt>
			<dd>
				{#if workflow.channel}<a
						href={`/c/${workflow.channel.chat_id}`}
						class="text-content underline-offset-2 hover:underline focus-visible:outline-2 focus-visible:outline-(--dana-focus)"
						><bdi dir="auto"># {workflow.channel.name}</bdi></a
					>{:else}{$i18n.t('Conversation')}{/if}
			</dd>
		</div>
		{#if workflow.deliver}
			<div class="flex flex-wrap gap-x-1">
				<dt>{$i18n.t('Results')}:</dt>
				<dd>{$i18n.t(DESTINATION_LABEL[workflow.deliver] ?? DESTINATION_LABEL.conversation)}</dd>
			</div>
		{/if}
		{#if !ended}
			<div class="flex flex-wrap gap-x-1">
				<dt>{$i18n.t('Next run')}:</dt>
				<dd>
					{#if paused}
						{$i18n.t('Paused')}
					{:else if next}
						<bdi>{formatWhen(next, lang, $calendarPref)}</bdi>
					{:else}
						{$i18n.t('None scheduled')}
					{/if}
				</dd>
			</div>
		{/if}
	</dl>

	{#if waitingApprovals > 0}
		<a
			href={`/agent/attention?proposal=${encodeURIComponent(workflow.approval_proposal_ids?.[0] ?? '')}`}
			class="flex items-center justify-between gap-2 rounded-xl bg-(--dana-accent-soft) px-3 py-2 text-xs font-medium text-(--dana-accent) focus-visible:outline-2 focus-visible:outline-(--dana-focus) pointer-coarse:min-h-11"
			data-awaiting-approval
		>
			<span dir="auto"
				>{waitingApprovals === 1
					? $i18n.t('1 action is waiting for your approval')
					: $i18n.t('{{n}} actions are waiting for your approval', {
							n: localizeDigits(waitingApprovals, lang)
						})}</span
			>
			<span class="inline-flex items-center gap-1"
				>{$i18n.t('Review')}<Icon
					name="chevron-right"
					size={14}
					strokeWidth={2}
					directional
				/></span
			>
		</a>
	{/if}

	{#if runs.length}
		<section class="flex flex-col gap-2" aria-label={$i18n.t('Recent results')}>
			<ul class="flex flex-col gap-2">
				{#each runs as run (run.id)}
					{@const delivered = deliveryState(run.delivery)}
					<li
						class="flex flex-col gap-1 rounded-xl bg-elevated px-3 py-2 text-xs"
						data-run-id={run.id}
					>
						<div class="flex flex-wrap items-center gap-x-2 gap-y-0.5">
							<span
								class="font-medium {run.status === 'error'
									? 'text-danger'
									: 'text-(--dana-success)'}"
								>{run.status === 'error' ? $i18n.t('Run failed') : $i18n.t('Run finished')}</span
							>
							<time class="text-muted"
								><bdi>{formatWhen(secondsToDate(run.created_at), lang, $calendarPref)}</bdi></time
							>
							{#if delivered === 'delivered'}
								<span class="text-muted">· {$i18n.t('Delivered')}</span>
							{:else if delivered === 'pending'}
								<span class="text-muted">· {$i18n.t('Delivering…')}</span>
							{:else if delivered === 'failed'}
								<span class="text-danger">· {$i18n.t('Notification not delivered')}</span>
							{/if}
						</div>
						{#if run.summary}
							<p class="line-clamp-3 leading-5" dir="auto">{run.summary}</p>
						{/if}
						{#if run.status === 'error' && run.error}
							<p class="leading-5 text-danger" dir="auto">{run.error}</p>
						{/if}
						{#if run.chat_id}
							<a
								href={`/c/${run.chat_id}`}
								class="inline-flex min-h-6 w-fit items-center gap-1 font-medium underline-offset-2 hover:underline focus-visible:outline-2 focus-visible:outline-(--dana-focus) pointer-coarse:min-h-11"
							>
								{$i18n.t('Open full result')}
								<Icon name="chevron-right" size={14} strokeWidth={2} directional />
							</a>
						{/if}
					</li>
				{/each}
			</ul>
			{#if recentLoading}
				<div class="flex justify-center text-muted" role="status">
					<Spinner className="size-4" />
				</div>
			{/if}
			{#if recentError}
				<p class="text-xs text-danger" role="alert" dir="auto">{recentError}</p>
			{/if}
			<button
				type="button"
				class="w-fit text-xs font-medium text-muted underline-offset-2 hover:text-content hover:underline pointer-coarse:min-h-11"
				aria-expanded={recentOpen}
				on:click={() => (recentOpen = !recentOpen)}
			>
				{recentOpen ? $i18n.t('Show less') : $i18n.t('Show recent results')}
			</button>
		</section>
	{:else}
		<p class="text-xs text-muted">{$i18n.t('No results yet')}</p>
	{/if}

	<div class="flex flex-wrap gap-2">
		{#if !ended}
			<button
				type="button"
				class={buttonClass}
				disabled={!!busy}
				on:click={() => dispatch('act', paused ? 'resume' : 'pause')}
			>
				{#if busy === 'pause' || busy === 'resume'}<Spinner className="size-3.5" />{:else}<Icon
						name={paused ? 'play' : 'pause'}
						size={14}
						strokeWidth={1.75}
					/>{/if}
				{paused ? $i18n.t('Resume') : $i18n.t('work.pause')}
			</button>
			<button
				type="button"
				class={buttonClass}
				disabled={!!busy}
				on:click={() => dispatch('act', 'run')}
			>
				{#if busy === 'run'}<Spinner className="size-3.5" />{/if}
				{$i18n.t('Run now')}
			</button>
			<button
				type="button"
				class="{buttonClass} text-danger"
				disabled={!!busy}
				on:click={() => dispatch('act', 'stop')}
			>
				{#if busy === 'stop'}<Spinner className="size-3.5" />{/if}
				{$i18n.t('work.stop')}
			</button>
		{:else}
			<button
				type="button"
				class={buttonClass}
				disabled={!!busy}
				on:click={() => dispatch('act', 'resume')}
			>
				{#if busy === 'resume'}<Spinner className="size-3.5" />{/if}
				{$i18n.t('Resume')}
			</button>
		{/if}
		<button type="button" class={buttonClass} on:click={() => dispatch('change')}>
			<Icon name="sparkle" size={14} strokeWidth={1.75} />
			<bdi dir="auto">{$i18n.t('Change with {{name}}', { name })}</bdi>
		</button>
	</div>
</li>
