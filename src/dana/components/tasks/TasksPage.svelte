<script lang="ts">
	import { danaToken } from '$dana/lib/auth';
	// The person's own task list: tasks they add here or approve from the assistant's proposals.
	import { getContext, onDestroy, onMount } from 'svelte';
	import { toast } from 'svelte-sonner';
	import type { Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';

	import { WEBUI_NAME, mobile, onSocketRestored, showSidebar, socket } from '$lib/stores';
	import ConfirmDialog from '$lib/components/common/ConfirmDialog.svelte';
	import PageTitle from '$lib/components/common/PageTitle.svelte';
	import Spinner from '$lib/components/common/Spinner.svelte';
	import SidebarIcon from '$lib/components/icons/Sidebar.svelte';
	import Icon from '$dana/components/ui/Icon.svelte';
	import TaskRow from '$dana/components/tasks/TaskRow.svelte';
	import {
		createDanaTask,
		deleteDanaTask,
		getDanaTasks,
		updateDanaTask,
		type DanaTask,
		type TaskUpdate
	} from '$dana/lib/apis/dana';
	import { listenDanaEvents } from '$dana/lib/danaEvents';
	import { danaAgent, displayAgentName } from '$dana/lib/stores/agent';
	import { getActiveLocale } from '$dana/lib/i18n/locale';
	import { inputValueToDue } from '$dana/lib/proposalFormat';
	import { TASK_TITLE_MAX, cleanTaskTitle, splitTasks } from '$dana/lib/tasksFormat';
	import { localizeDigits } from '$dana/lib/utils/digits';

	const i18n = getContext<Writable<i18nType>>('i18n');

	let tasks: DanaTask[] = [];
	let loaded = false;
	let loadError = '';
	let requestNumber = 0;
	let timer: ReturnType<typeof setTimeout>;

	let newTitle = '';
	let newDue = '';
	let adding = false;
	let showClosed = true;
	let removing: DanaTask | null = null;
	let showRemove = false;
	let titleInput: HTMLInputElement;

	// `$i18n` is referenced so dates and digits follow the UI language.
	$: lang = $i18n ? getActiveLocale() : 'en-US';
	let openTasks: DanaTask[] = [];
	let closedTasks: DanaTask[] = [];
	$: ({ open: openTasks, closed: closedTasks } = splitTasks(tasks));
	$: count = (value: number) => localizeDigits(value, lang);

	const load = async (quiet = false) => {
		const request = ++requestNumber;
		try {
			const next = await getDanaTasks(danaToken());
			if (request !== requestNumber) return;
			tasks = next;
			loadError = '';
		} catch (error) {
			if (request !== requestNumber) return;
			if (!quiet || !loaded) loadError = error instanceof Error ? error.message : String(error);
		} finally {
			if (request === requestNumber) loaded = true;
		}
	};

	// The server tells every open device when tasks change; wait a moment so bursts become one load.
	const changed = () => {
		clearTimeout(timer);
		timer = setTimeout(() => void load(true), 150);
	};

	let stopListening = () => {};
	const listen = (connection: typeof $socket) => {
		stopListening();
		stopListening = listenDanaEvents(connection, (event) => {
			if (event.type === 'dana:tasks:changed') changed();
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

	const fail = (error: unknown) =>
		toast.error(error instanceof Error ? error.message : String(error));

	const add = async () => {
		const title = cleanTaskTitle(newTitle);
		if (!title || adding) return;
		adding = true;
		try {
			const created = await createDanaTask(danaToken(), {
				title,
				...(newDue ? { due_at: inputValueToDue(newDue) } : {})
			});
			tasks = [created, ...tasks.filter((task) => task.id !== created.id)];
			newTitle = '';
			newDue = '';
			titleInput?.focus();
		} catch (error) {
			fail(error);
		} finally {
			adding = false;
		}
	};

	// Shows the change at once and puts the task back if the server refuses it.
	const change = async (task: DanaTask, update: TaskUpdate) => {
		const previous = task;
		const replace = (next: DanaTask) =>
			(tasks = tasks.map((item) => (item.id === next.id ? next : item)));
		replace({
			...task,
			...update,
			...(update.status
				? { completed_at: update.status === 'done' ? Date.now() * 1_000_000 : null }
				: {})
		} as DanaTask);
		try {
			replace(await updateDanaTask(danaToken(), task.id, update));
		} catch (error) {
			replace(previous);
			fail(error);
		}
	};

	const toggle = (task: DanaTask) =>
		change(task, { status: task.status === 'open' ? 'done' : 'open' });

	const askRemove = (task: DanaTask) => {
		removing = task;
		showRemove = true;
	};

	const remove = async () => {
		const task = removing;
		removing = null;
		if (!task) return;
		const previous = tasks;
		tasks = tasks.filter((item) => item.id !== task.id);
		try {
			await deleteDanaTask(danaToken(), task.id);
		} catch (error) {
			tasks = previous;
			fail(error);
		}
	};
</script>

<PageTitle title={`${$i18n.t('Tasks')} / ${$WEBUI_NAME}`} />

<svelte:window on:focus={changed} />

<ConfirmDialog
	bind:show={showRemove}
	title={$i18n.t('Delete task')}
	message={$i18n.t('“{{title}}” will be deleted. This cannot be undone.', {
		title: removing?.title ?? ''
	})}
	on:confirm={remove}
	on:cancel={() => (removing = null)}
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
		<h1 class="px-1 text-sm font-medium">{$i18n.t('Tasks')}</h1>
	</nav>

	<div class="min-h-0 flex-1 overflow-y-auto overscroll-contain px-3 pb-6 md:px-4">
		<div class="mx-auto w-full max-w-2xl space-y-5">
			<form
				class="flex flex-wrap items-center gap-2 rounded-2xl border border-border bg-surface p-2"
				on:submit|preventDefault={add}
			>
				<input
					type="text"
					class="min-w-0 flex-1 basis-48 rounded-lg bg-transparent px-2 py-2 text-sm placeholder:text-muted focus-visible:outline-2 focus-visible:outline-(--dana-focus)"
					dir="auto"
					maxlength={TASK_TITLE_MAX}
					placeholder={$i18n.t('Add a task')}
					aria-label={$i18n.t('Add a task')}
					bind:value={newTitle}
					bind:this={titleInput}
				/>
				<input
					type="date"
					class="rounded-lg border border-border bg-canvas px-2 py-1.5 text-xs text-muted focus-visible:outline-2 focus-visible:outline-(--dana-focus)"
					aria-label={$i18n.t('Due date')}
					bind:value={newDue}
				/>
				<button
					type="submit"
					class="inline-flex min-h-9 items-center justify-center gap-1.5 rounded-xl bg-primary px-4 py-2 text-sm font-medium text-(--dana-on-primary) transition hover:bg-primary-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--dana-focus) disabled:opacity-50 pointer-coarse:min-h-11"
					disabled={adding || !cleanTaskTitle(newTitle)}
				>
					{#if adding}<Spinner className="size-4" />{:else}<Icon name="plus" size={16} />{/if}
					{$i18n.t('Add')}
				</button>
			</form>

			{#if !loaded}
				<div class="flex justify-center py-10 text-muted" role="status">
					<Spinner className="size-5" />
				</div>
			{:else if loadError && !tasks.length}
				<div class="rounded-2xl border border-border bg-surface px-4 py-5 text-sm" role="alert">
					<p class="text-danger">{$i18n.t('Could not load tasks.')}</p>
					<p class="mt-0.5 text-xs text-muted" dir="auto">{loadError}</p>
					<button
						type="button"
						class="mt-3 rounded-lg border border-border px-3 py-1.5 text-xs font-medium transition hover:bg-elevated pointer-coarse:min-h-11"
						on:click={() => load()}>{$i18n.t('Retry')}</button
					>
				</div>
			{:else if !tasks.length}
				<div class="flex flex-col items-center gap-2 px-4 py-12 text-center">
					<span class="text-muted"><Icon name="tasks" size={32} strokeWidth={1.5} /></span>
					<p class="text-sm font-medium">{$i18n.t('No tasks yet')}</p>
					<p class="max-w-xs text-xs text-muted">
						{$i18n.t('Add one above, or ask {{name}} to read a document and propose tasks for you.', { name: displayAgentName($danaAgent, (key) => $i18n.t(key)) })}
					</p>
				</div>
			{:else}
				<section aria-labelledby="tasks-open-heading">
					<h2 id="tasks-open-heading" class="mb-1.5 px-1 text-xs font-medium text-muted">
						{$i18n.t('To do')} · {count(openTasks.length)}
					</h2>
					{#if openTasks.length}
						<ul
							class="divide-y divide-border overflow-hidden rounded-2xl border border-border bg-surface"
						>
							{#each openTasks as task (task.id)}
								<TaskRow
									{task}
									{lang}
									on:toggle={() => toggle(task)}
									on:title={(event) => change(task, { title: event.detail })}
									on:due={(event) => change(task, { due_at: event.detail })}
									on:delete={() => askRemove(task)}
								/>
							{/each}
						</ul>
					{:else}
						<p
							class="rounded-2xl border border-dashed border-border px-4 py-5 text-center text-xs text-muted"
						>
							{$i18n.t('Nothing left to do.')}
						</p>
					{/if}
				</section>

				{#if closedTasks.length}
					<section aria-labelledby="tasks-closed-heading">
						<h2 id="tasks-closed-heading" class="mb-1.5 px-1 text-xs font-medium text-muted">
							<button
								type="button"
								class="inline-flex items-center gap-1 rounded focus-visible:outline-2 focus-visible:outline-(--dana-focus) pointer-coarse:min-h-9"
								aria-expanded={showClosed}
								aria-controls="tasks-closed-list"
								on:click={() => (showClosed = !showClosed)}
							>
								<span class="transition {showClosed ? '' : 'ltr:-rotate-90 rtl:rotate-90'}"
									><Icon name="chevron-down" size={14} /></span
								>
								{$i18n.t('Done')} · {count(closedTasks.length)}
							</button>
						</h2>
						{#if showClosed}
							<ul
								id="tasks-closed-list"
								class="divide-y divide-border overflow-hidden rounded-2xl border border-border bg-surface"
							>
								{#each closedTasks as task (task.id)}
									<TaskRow
										{task}
										{lang}
										on:toggle={() => toggle(task)}
										on:title={(event) => change(task, { title: event.detail })}
										on:due={(event) => change(task, { due_at: event.detail })}
										on:delete={() => askRemove(task)}
									/>
								{/each}
							</ul>
						{/if}
					</section>
				{/if}
			{/if}
		</div>
	</div>
</div>
