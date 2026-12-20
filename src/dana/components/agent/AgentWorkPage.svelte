<script lang="ts">
	import { danaToken } from '$dana/lib/auth';
	// Ongoing work: what the agent keeps doing for the person on a schedule. Work is created and
	// changed by talking to the agent; this screen shows it, runs it and pauses or stops it.
	import { getContext, onDestroy, onMount } from 'svelte';
	import type { Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';
	import { toast } from 'svelte-sonner';

	import { WEBUI_NAME, mobile, onSocketRestored, showSidebar, socket } from '$lib/stores';
	import ConfirmDialog from '$lib/components/common/ConfirmDialog.svelte';
	import PageTitle from '$lib/components/common/PageTitle.svelte';
	import Spinner from '$lib/components/common/Spinner.svelte';
	import SidebarIcon from '$lib/components/icons/Sidebar.svelte';
	import Icon from '$dana/components/ui/Icon.svelte';
	import WorkflowCard from '$dana/components/agent/WorkflowCard.svelte';
	import {
		actOnWorkflow,
		listAgentWorkflows,
		type AgentWorkflow,
		type WorkflowAction
	} from '$dana/lib/apis/dana';
	import { countByStatus, filterWorkflows, replaceWorkflow } from '$dana/lib/agentWork';
	import { listenDanaEvents } from '$dana/lib/danaEvents';
	import { getActiveLocale } from '$dana/lib/i18n/locale';
	import { localizeDigits } from '$dana/lib/utils/digits';
	import { openPrimaryConversation } from '$dana/lib/openPrimary';
	import { danaAgent, displayAgentName } from '$dana/lib/stores/agent';

	type Segment = 'active' | 'paused' | 'ended';
	const SEGMENTS: { id: Segment; label: string }[] = [
		{ id: 'active', label: 'Active' },
		{ id: 'paused', label: 'Paused' },
		{ id: 'ended', label: 'Ended' }
	];

	const i18n = getContext<Writable<i18nType>>('i18n');

	let items: AgentWorkflow[] = [];
	let loaded = false;
	let loadError = '';
	let segment: Segment = 'active';
	let busy: Record<string, WorkflowAction> = {};
	let asking = false;
	let confirmStop: AgentWorkflow | null = null;
	let showConfirmStop = false;
	let timer: ReturnType<typeof setTimeout>;
	let requestNumber = 0;

	$: lang = $i18n ? getActiveLocale() : 'en-US';
	$: name = displayAgentName($danaAgent, (key) => $i18n.t(key) as string);
	$: counts = countByStatus(items);
	$: shown = filterWorkflows(items, segment);
	$: awaitingCount = items.filter((item) => (item.approvals_waiting ?? 0) > 0).length;

	const message = (error: unknown) =>
		typeof error === 'string' ? error : error instanceof Error ? error.message : String(error);

	const load = async (quiet = false) => {
		const request = ++requestNumber;
		try {
			const result = await listAgentWorkflows(danaToken(), 'all');
			if (request !== requestNumber) return;
			items = result;
			loadError = '';
		} catch (error) {
			if (request !== requestNumber) return;
			if (!quiet || !loaded) loadError = message(error);
		} finally {
			if (request === requestNumber) loaded = true;
		}
	};

	const changed = () => {
		clearTimeout(timer);
		timer = setTimeout(() => void load(true), 200);
	};

	let stopListening = () => {};
	const listen = (connection: typeof $socket) => {
		stopListening();
		stopListening = listenDanaEvents(connection, (event) => {
			if (event.type === 'dana:workflows:changed') changed();
		});
	};
	$: listen($socket);

	let stopRestored = () => {};
	onMount(() => {
		void load();
		stopRestored = onSocketRestored(changed);
	});
	onDestroy(() => {
		clearTimeout(timer);
		stopListening();
		stopRestored();
	});

	const act = async (item: AgentWorkflow, action: WorkflowAction) => {
		if (busy[item.id]) return;
		busy = { ...busy, [item.id]: action };
		try {
			const key = action === 'run' ? (crypto.randomUUID?.() ?? `${Date.now()}-${Math.random()}`) : undefined;
			const updated = await actOnWorkflow(danaToken(), item.id, action, key);
			items = replaceWorkflow(items, { ...updated, running: updated.running || !!updated.run_started });
			if (action === 'run' && updated.already_running)
				toast.info($i18n.t('“{{workflow}}” is already running.', { workflow: item.name }));
			else if (action === 'run')
				toast.success($i18n.t('{{name}} started “{{workflow}}”.', { name, workflow: item.name }));
			// A run lands later; the socket event refreshes it, and this covers a missed one.
			if (action === 'run') setTimeout(() => void load(true), 2000);
		} catch (error) {
			toast.error(message(error));
			void load(true);
		} finally {
			busy = Object.fromEntries(Object.entries(busy).filter(([id]) => id !== item.id));
		}
	};

	const onAct = (item: AgentWorkflow, action: WorkflowAction) => {
		if (action === 'stop') {
			confirmStop = item;
			showConfirmStop = true;
			return;
		}
		void act(item, action);
	};

	const openAgent = async (prefill?: string) => {
		if (asking) return;
		asking = true;
		try {
			await openPrimaryConversation({ prefill });
		} catch (error) {
			toast.error(message(error));
		} finally {
			asking = false;
		}
	};

	const change = (item: AgentWorkflow) =>
		openAgent($i18n.t('Change "{{name}}": ', { name: item.name }) as string);

	const segmentClass = (active: boolean) =>
		`flex min-h-9 pointer-coarse:min-h-11 min-w-0 flex-1 items-center justify-center gap-1.5 rounded-[0.6rem] px-3 text-[0.8125rem] font-medium transition focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-(--dana-focus) ${
			active
				? 'bg-(--dana-primary) text-(--dana-on-primary) shadow-sm'
				: 'text-muted hover:text-content'
		}`;
</script>

<PageTitle title={`${$i18n.t('Ongoing work')} / ${$WEBUI_NAME}`} />

<ConfirmDialog
	bind:show={showConfirmStop}
	title={$i18n.t('Stop “{{workflow}}”?', { workflow: confirmStop?.name ?? '' })}
	message={$i18n.t('It will end and no longer run. You can find it under Ended, and {{name}} can restart it.', {
		name
	})}
	confirmLabel={$i18n.t('work.stop')}
	on:confirm={() => {
		const target = confirmStop;
		confirmStop = null;
		if (target) void act(target, 'stop');
	}}
/>

<div
	class="@container flex h-full max-h-full w-full max-w-full flex-col transition-width duration-200 ease-in-out {$showSidebar
		? 'md:max-w-[calc(100%-var(--sidebar-width))]'
		: ''}"
>
	<nav class="flex shrink-0 items-center gap-1 px-1.5 pb-2 md:px-3 select-none">
		{#if $mobile}
			<button
				id="sidebar-toggle-button"
				type="button"
				class="flex cursor-pointer rounded-lg transition hover:bg-base-100 dark:hover:bg-base-850"
				aria-label={$showSidebar ? $i18n.t('Close Sidebar') : $i18n.t('Open Sidebar')}
				on:click={() => showSidebar.set(!$showSidebar)}
			>
				<span class="self-center p-1.5"><SidebarIcon className="size-4" /></span>
			</button>
		{/if}
		<h1 class="px-1 text-sm font-medium">{$i18n.t('Ongoing work')}</h1>
	</nav>

	<div class="min-h-0 flex-1 overflow-y-auto overscroll-contain px-3 pb-8 md:px-4">
		<div class="mx-auto flex w-full max-w-2xl flex-col gap-4">
			{#if $danaAgent && !$danaAgent.available}
				<div class="flex flex-col items-center gap-2 px-4 py-12 text-center">
					<span class="text-muted"><Icon name="alert" size={32} strokeWidth={1.5} /></span>
					<p class="text-sm font-medium">{$i18n.t('Your agent is not available')}</p>
				</div>
			{:else}
				<div class="flex flex-wrap items-center justify-between gap-3 px-1">
					<p class="min-w-0 max-w-md text-xs leading-5 text-muted">
						{$i18n.t('Work {{name}} does for you on a schedule. To add or change something, tell {{name}}.', {
							name
						})}
					</p>
					<button
						type="button"
						id="dana-delegate-work"
						class="inline-flex min-h-10 pointer-coarse:min-h-11 items-center gap-2 rounded-xl bg-(--dana-primary) px-4 text-sm font-medium text-(--dana-on-primary) transition hover:opacity-90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--dana-focus) disabled:opacity-60"
						disabled={asking}
						on:click={() => openAgent()}
					>
						{#if asking}<Spinner className="size-4" />{:else}<Icon name="plus" size={16} strokeWidth={2} />{/if}
						{$i18n.t('Delegate work')}
					</button>
				</div>

				<div
					class="flex gap-0.5 rounded-xl border border-border bg-elevated p-0.5"
					role="group"
					aria-label={$i18n.t('Filter work by state')}
				>
					{#each SEGMENTS as item (item.id)}
						<button
							type="button"
							class={segmentClass(segment === item.id)}
							aria-pressed={segment === item.id}
							data-segment={item.id}
							on:click={() => (segment = item.id)}
						>
							{$i18n.t(item.label)}
							{#if loaded}<span class="text-xs opacity-80"
									><bdi>{localizeDigits(counts[item.id], lang)}</bdi></span
								>{/if}
						</button>
					{/each}
				</div>

				{#if awaitingCount > 0}
					<a
						href="/agent/attention"
						class="flex items-center justify-between gap-2 rounded-xl bg-(--dana-accent-soft) px-3 py-2 text-xs font-medium text-(--dana-accent) pointer-coarse:min-h-11 focus-visible:outline-2 focus-visible:outline-(--dana-focus)"
						data-awaiting-summary
					>
						<span dir="auto"
							>{$i18n.t('{{n}} workflows are waiting for your approval', {
								n: localizeDigits(awaitingCount, lang)
							})}</span
						>
						<span class="inline-flex items-center gap-1"
							>{$i18n.t('Review')}<Icon name="chevron-right" size={14} strokeWidth={2} directional /></span
						>
					</a>
				{/if}

				{#if !loaded}
					<div class="flex justify-center py-10 text-muted" role="status">
						<Spinner className="size-5" />
					</div>
				{:else if loadError && items.length === 0}
					<div class="flex flex-col items-center gap-2 py-6">
						<p class="rounded-xl border border-border px-4 py-3 text-sm text-danger" role="alert" dir="auto">
							{loadError}
						</p>
						<button
							type="button"
							class="rounded-lg border border-border px-3 py-1.5 text-xs font-medium transition hover:bg-elevated pointer-coarse:min-h-11"
							on:click={() => load()}>{$i18n.t('Retry')}</button
						>
					</div>
				{:else if items.length === 0}
					<div
						class="flex flex-col items-center gap-3 rounded-2xl border border-dashed border-border px-4 py-10 text-center"
						data-empty="all"
					>
						<span class="text-muted"><Icon name="calendar" size={28} strokeWidth={1.5} /></span>
						<p class="text-sm font-medium" dir="auto">
							{$i18n.t('Tell {{name}} about something you want done regularly', { name })}
						</p>
						<p class="max-w-xs text-xs leading-5 text-muted" dir="auto">
							{$i18n.t('For example: “Every morning at 8, send me a short news digest.”')}
						</p>
						<button
							type="button"
							class="inline-flex min-h-9 pointer-coarse:min-h-11 items-center gap-2 rounded-xl bg-(--dana-primary) px-3.5 text-sm font-medium text-(--dana-on-primary) transition hover:opacity-90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--dana-focus) disabled:opacity-60"
							disabled={asking}
							on:click={() => openAgent()}
						>
							{#if asking}<Spinner className="size-4" />{:else}<Icon name="sparkle" size={16} strokeWidth={1.5} />{/if}
							<bdi dir="auto">{$i18n.t('Talk to {{name}}', { name })}</bdi>
						</button>
					</div>
				{:else if shown.length === 0}
					<p class="rounded-2xl border border-dashed border-border px-4 py-8 text-center text-sm text-muted" data-empty="segment">
						{segment === 'active'
							? $i18n.t('Nothing active right now.')
							: segment === 'paused'
								? $i18n.t('Nothing is paused.')
								: $i18n.t('Nothing has ended.')}
					</p>
				{:else}
					<ul class="flex flex-col gap-2" aria-label={$i18n.t('Ongoing work')}>
						{#each shown as item (item.id)}
							<WorkflowCard
								workflow={item}
								busy={busy[item.id] ?? null}
								{name}
								{lang}
								on:act={(event) => onAct(item, event.detail)}
								on:change={() => change(item)}
							/>
						{/each}
					</ul>
				{/if}
			{/if}
		</div>
	</div>
</div>
