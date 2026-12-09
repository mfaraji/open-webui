<script lang="ts">
	// The agent's workflows: automations that belong to the agent (the Automations page lists only
	// Chat's). They run on the agent with its own settings; people set them up by asking the agent,
	// and can run, pause or open each one here.
	import { getContext, onMount } from 'svelte';
	import type { Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';
	import { toast } from 'svelte-sonner';

	import { goto } from '$app/navigation';
	import { WEBUI_NAME, mobile, showSidebar } from '$lib/stores';
	import PageTitle from '$lib/components/common/PageTitle.svelte';
	import Spinner from '$lib/components/common/Spinner.svelte';
	import SidebarIcon from '$lib/components/icons/Sidebar.svelte';
	import {
		getRunVariables,
		runAutomationById,
		toggleAutomationById,
		type AutomationResponse
	} from '$lib/apis/automations';
	import Icon from '$dana/components/ui/Icon.svelte';
	import { ensurePrimaryChat, listAgentWorkflows } from '$dana/lib/apis/dana';
	import {
		formatWhen,
		mergeWorkflows,
		nextRun,
		nsToDate,
		workflowState,
		type WorkflowState
	} from '$dana/lib/agentWorkflows';
	import { getActiveLocale } from '$dana/lib/i18n/locale';
	import { danaAgent, danaAgentName, displayAgentName } from '$dana/lib/stores/agent';

	const i18n = getContext<Writable<i18nType>>('i18n');

	let items: AutomationResponse[] = [];
	let total = 0;
	let page = 1;
	let loaded = false;
	let loading = false;
	let loadError = '';
	let busy: Record<string, 'run' | 'toggle'> = {};
	let asking = false;

	$: lang = $i18n ? getActiveLocale() : 'en-US';
	$: name = $danaAgentName || displayAgentName(null, (key) => $i18n.t(key) as string);

	const message = (error: unknown) =>
		typeof error === 'string' ? error : error instanceof Error ? error.message : String(error);

	const load = async (next = 1) => {
		loading = true;
		loadError = '';
		try {
			const result = await listAgentWorkflows(localStorage.token, next);
			items = next === 1 ? mergeWorkflows(result.items, page > 1 ? items : []) : mergeWorkflows(items, result.items);
			total = result.total;
			page = Math.max(page, next);
		} catch (error) {
			loadError = message(error);
		} finally {
			loading = false;
			loaded = true;
		}
	};

	onMount(() => load(1));

	const idle = (state: typeof busy, id: string) =>
		Object.fromEntries(Object.entries(state).filter(([key]) => key !== id)) as typeof busy;

	const replace = (updated: AutomationResponse) => {
		items = items.map((item) => (item.id === updated.id ? { ...item, ...updated } : item));
	};

	const toggle = async (item: AutomationResponse) => {
		if (busy[item.id]) return;
		busy = { ...busy, [item.id]: 'toggle' };
		try {
			replace(await toggleAutomationById(localStorage.token, item.id));
		} catch (error) {
			toast.error(message(error));
		} finally {
			busy = idle(busy, item.id);
		}
	};

	const run = async (item: AutomationResponse) => {
		if (busy[item.id]) return;
		// A prompt that asks for values is run from its own page, which has the form for them.
		if (Object.keys(getRunVariables(item.data.prompt)).length) {
			await goto(`/automations/${item.id}`);
			return;
		}
		busy = { ...busy, [item.id]: 'run' };
		try {
			await runAutomationById(localStorage.token, item.id);
			toast.success($i18n.t('{{name}} started “{{workflow}}”.', { name, workflow: item.name }));
			setTimeout(() => load(1), 1500);
		} catch (error) {
			toast.error(message(error));
		} finally {
			busy = idle(busy, item.id);
		}
	};

	const askAgent = async () => {
		if (asking) return;
		asking = true;
		try {
			const { chat_id } = await ensurePrimaryChat(localStorage.token);
			await goto(`/c/${chat_id}`);
		} catch (error) {
			toast.error(message(error));
		} finally {
			asking = false;
		}
	};

	const STATE_LABEL: Record<WorkflowState, string> = {
		active: 'Active',
		paused: 'Paused',
		failed: 'Last run failed'
	};
	const STATE_TONE: Record<WorkflowState, string> = {
		active: 'text-(--dana-success)',
		paused: 'text-muted',
		failed: 'text-danger'
	};

	const buttonClass =
		'inline-flex min-h-8 pointer-coarse:min-h-11 items-center justify-center gap-1.5 rounded-lg border border-border px-3 text-xs font-medium transition hover:bg-black/[0.035] dark:hover:bg-white/[0.045] focus-visible:outline-2 focus-visible:outline-(--dana-focus) disabled:opacity-60';
</script>

<PageTitle title={`${$i18n.t('Workflows')} / ${$WEBUI_NAME}`} />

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
		<h1 class="px-1 text-sm font-medium">{$i18n.t('Workflows')}</h1>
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
					<p class="max-w-md text-xs leading-5 text-muted">
						{$i18n.t(
							'Work {{name}} does on its own, on a schedule or when you start it. To add one, tell {{name}} what to do and when.',
							{ name }
						)}
					</p>
					<button
						type="button"
						class="inline-flex min-h-9 pointer-coarse:min-h-11 items-center gap-2 rounded-xl bg-(--dana-primary) px-3.5 text-sm font-medium text-(--dana-on-primary) transition hover:opacity-90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--dana-focus) disabled:opacity-60"
						disabled={asking}
						on:click={askAgent}
					>
						{#if asking}<Spinner className="size-4" />{:else}<Icon name="sparkle" size={16} strokeWidth={1.5} />{/if}
						{$i18n.t('Ask {{name}}', { name })}
					</button>
				</div>

				{#if !loaded}
					<div class="flex justify-center py-10 text-muted" role="status">
						<Spinner className="size-5" />
					</div>
				{:else if loadError && items.length === 0}
					<p class="rounded-xl border border-border px-4 py-3 text-sm text-danger" role="alert" dir="auto">
						{loadError}
					</p>
				{:else if items.length === 0}
					<div class="flex flex-col items-center gap-2 rounded-2xl border border-dashed border-border px-4 py-10 text-center">
						<span class="text-muted"><Icon name="calendar" size={28} strokeWidth={1.5} /></span>
						<p class="text-sm font-medium">{$i18n.t('No workflows yet')}</p>
						<p class="max-w-xs text-xs leading-5 text-muted" dir="auto">
							{$i18n.t('For example: “Every Saturday at 9, send me my week’s tasks and meetings.”')}
						</p>
					</div>
				{:else}
					<ul class="flex flex-col gap-2" aria-label={$i18n.t('Workflows')}>
						{#each items as item (item.id)}
							{@const state = workflowState(item)}
							{@const next = nextRun(item)}
							{@const lastAt = nsToDate(item.last_run?.created_at)}
							<li class="flex flex-col gap-2 rounded-2xl border border-border bg-surface px-4 py-3">
								<div class="flex items-start justify-between gap-3">
									<a
										href={`/automations/${item.id}`}
										class="min-w-0 text-sm font-medium hover:underline focus-visible:outline-2 focus-visible:outline-(--dana-focus) rounded"
										dir="auto"
									>
										<span class="line-clamp-2">{item.name}</span>
									</a>
									<span class="shrink-0 text-xs font-medium {STATE_TONE[state]}">
										{$i18n.t(STATE_LABEL[state])}
									</span>
								</div>

								<dl class="grid gap-0.5 text-xs text-muted">
									<div class="flex gap-1">
										<dt>{$i18n.t('Next run')}:</dt>
										<dd>
											{#if !item.is_active}
												{$i18n.t('Paused')}
											{:else if next}
												<bdi>{formatWhen(next, lang)}</bdi>
											{:else if item.data.rrule}
												{$i18n.t('None scheduled')}
											{:else}
												{$i18n.t('Only when you start it')}
											{/if}
										</dd>
									</div>
									{#if lastAt}
										<div class="flex gap-1">
											<dt>{$i18n.t('Last run')}:</dt>
											<dd>
												{#if item.last_run?.chat_id}
													<a
														href={`/c/${item.last_run.chat_id}`}
														class="underline-offset-2 hover:underline"
														><bdi>{formatWhen(lastAt, lang)}</bdi></a
													>
												{:else}
													<bdi>{formatWhen(lastAt, lang)}</bdi>
												{/if}
											</dd>
										</div>
									{/if}
									{#if state === 'failed' && item.last_run?.error}
										<p class="text-danger" dir="auto">{item.last_run.error}</p>
									{/if}
								</dl>

								<div class="flex flex-wrap gap-2">
									<button
										type="button"
										class={buttonClass}
										disabled={!!busy[item.id]}
										on:click={() => run(item)}
									>
										{#if busy[item.id] === 'run'}<Spinner className="size-3.5" />{/if}
										{$i18n.t('Run now')}
									</button>
									<button
										type="button"
										class={buttonClass}
										disabled={!!busy[item.id] || !item.write_access}
										on:click={() => toggle(item)}
									>
										{#if busy[item.id] === 'toggle'}<Spinner className="size-3.5" />{/if}
										{item.is_active ? $i18n.t('Pause') : $i18n.t('Resume')}
									</button>
									<a href={`/automations/${item.id}`} class={buttonClass}>{$i18n.t('Edit')}</a>
								</div>
							</li>
						{/each}
					</ul>

					{#if items.length < total}
						<button
							type="button"
							class="{buttonClass} self-center"
							disabled={loading}
							on:click={() => load(page + 1)}
						>
							{#if loading}<Spinner className="size-3.5" />{/if}
							{$i18n.t('Load more')}
						</button>
					{/if}
				{/if}
			{/if}
		</div>
	</div>
</div>
