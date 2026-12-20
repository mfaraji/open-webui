<script lang="ts">
	import { danaToken } from '$dana/lib/auth';
	// What the agent remembers about the person. Each memory is shared (Chat may use it too) or
	// agent-only (it stays with the agent). People can add, edit, delete and change who sees each.
	import { getContext, onDestroy, onMount } from 'svelte';
	import type { Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';
	import { toast } from 'svelte-sonner';

	import { goto } from '$app/navigation';
	import { WEBUI_NAME, mobile, showSidebar, socket, onSocketRestored } from '$lib/stores';
	import PageTitle from '$lib/components/common/PageTitle.svelte';
	import Spinner from '$lib/components/common/Spinner.svelte';
	import ConfirmDialog from '$lib/components/common/ConfirmDialog.svelte';
	import SidebarIcon from '$lib/components/icons/Sidebar.svelte';
	import { deleteMemoryById, updateMemoryById } from '$lib/apis/memories';
	import Icon from '$dana/components/ui/Icon.svelte';
	import {
		createMemory,
		ensurePrimaryChat,
		listMemories,
		setMemoryVisibility,
		type DanaMemory
	} from '$dana/lib/apis/dana';
	import { listenDanaEvents } from '$dana/lib/danaEvents';
	import { getActiveLocale } from '$dana/lib/i18n/locale';
	import {
		countByVisibility,
		filterAfterKey,
		filterMemories,
		groupByVisibility,
		memorySource,
		otherVisibility,
		visibilityOf,
		type MemoryFilter,
		type MemoryVisibility
	} from '$dana/lib/memory';
	import { danaAgent, danaAgentName, displayAgentName } from '$dana/lib/stores/agent';
	import { localizeDigits } from '$dana/lib/utils/digits';

	const i18n = getContext<Writable<i18nType>>('i18n');

	let rows: DanaMemory[] = [];
	let loaded = false;
	let loadError = '';
	let filter: MemoryFilter = 'all';
	let query = '';
	let asking = false;
	let busy: Record<string, boolean> = {};

	let adding = false;
	let addText = '';
	let addVisibility: MemoryVisibility = 'shared';
	let saving = false;

	let editingId: string | null = null;
	let editText = '';

	let pendingDelete: DanaMemory | null = null;
	let showDeleteConfirm = false;

	let loadNumber = 0;
	let timer: ReturnType<typeof setTimeout>;
	let tabElements: Partial<Record<MemoryFilter, HTMLButtonElement>> = {};

	$: lang = $i18n ? getActiveLocale() : 'en-US';
	$: name = $danaAgentName || displayAgentName($danaAgent, (key) => $i18n.t(key) as string);
	$: counts = countByVisibility(rows);
	$: shown = filterMemories(rows, filter, query);
	$: groups = groupByVisibility(shown, filter);
	$: tabs = [
		{ id: 'all' as MemoryFilter, label: $i18n.t('All') as string },
		{ id: 'shared' as MemoryFilter, label: $i18n.t('memory.visibility.shared') as string },
		{
			id: 'agent_only' as MemoryFilter,
			label: $i18n.t('memory.visibility.agent_only', { name }) as string
		}
	];

	const message = (error: unknown) => {
		if (typeof error === 'string') return error;
		if (error instanceof Error) return error.message;
		return String(error);
	};

	const num = (value: number) => localizeDigits(value, lang);

	const when = (seconds: number) => {
		try {
			return new Intl.DateTimeFormat(lang, { dateStyle: 'medium' }).format(
				new Date(seconds * 1000)
			);
		} catch {
			return new Date(seconds * 1000).toLocaleDateString();
		}
	};

	const load = async () => {
		const request = ++loadNumber;
		try {
			const result = await listMemories(danaToken(), 'all');
			if (request !== loadNumber) return;
			rows = result;
			loadError = '';
		} catch (error) {
			if (request !== loadNumber) return;
			loadError = message(error);
		} finally {
			if (request === loadNumber) loaded = true;
		}
	};

	const changed = () => {
		clearTimeout(timer);
		timer = setTimeout(() => void load(), 200);
	};

	let stopListening = () => {};
	const listen = (connection: typeof $socket) => {
		stopListening();
		stopListening = listenDanaEvents(connection, (event) => {
			if (event.type === 'dana:memory:changed') changed();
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

	const setBusy = (id: string, value: boolean) => {
		busy = value
			? { ...busy, [id]: true }
			: (Object.fromEntries(Object.entries(busy).filter(([key]) => key !== id)) as typeof busy);
	};

	const patch = (id: string, change: Partial<DanaMemory>) => {
		rows = rows.map((row) => (row.id === id ? { ...row, ...change } : row));
	};

	const toggleVisibility = async (row: DanaMemory) => {
		if (busy[row.id]) return;
		const before = visibilityOf(row);
		setBusy(row.id, true);
		patch(row.id, { visibility: otherVisibility(before) });
		try {
			const updated = await setMemoryVisibility(
				danaToken(),
				row.id,
				otherVisibility(before)
			);
			patch(row.id, { ...updated });
		} catch (error) {
			patch(row.id, { visibility: before });
			toast.error(message(error));
		} finally {
			setBusy(row.id, false);
		}
	};

	const startEdit = (row: DanaMemory) => {
		editingId = row.id;
		editText = row.content;
	};

	const cancelEdit = () => {
		editingId = null;
		editText = '';
	};

	const saveEdit = async (row: DanaMemory) => {
		const content = editText.trim();
		if (!content || busy[row.id]) return;
		if (content === row.content) return cancelEdit();
		setBusy(row.id, true);
		try {
			await updateMemoryById(danaToken(), row.id, content);
			patch(row.id, { content, updated_at: Math.floor(Date.now() / 1000) });
			cancelEdit();
		} catch (error) {
			toast.error(message(error));
		} finally {
			setBusy(row.id, false);
		}
	};

	const askDelete = (row: DanaMemory) => {
		pendingDelete = row;
		showDeleteConfirm = true;
	};

	const confirmDelete = async () => {
		const row = pendingDelete;
		pendingDelete = null;
		if (!row) return;
		setBusy(row.id, true);
		try {
			await deleteMemoryById(danaToken(), row.id);
			rows = rows.filter((item) => item.id !== row.id);
			if (editingId === row.id) cancelEdit();
			toast.success($i18n.t('Memory deleted successfully'));
		} catch (error) {
			toast.error(message(error));
		} finally {
			setBusy(row.id, false);
		}
	};

	const openAdd = () => {
		adding = true;
		addText = '';
		addVisibility = 'shared';
	};

	const closeAdd = () => {
		adding = false;
		addText = '';
	};

	const submitAdd = async () => {
		const content = addText.trim();
		if (!content || saving) return;
		saving = true;
		try {
			const created = await createMemory(danaToken(), {
				content,
				type: 'user',
				visibility: addVisibility
			});
			rows = [created, ...rows.filter((row) => row.id !== created.id)];
			closeAdd();
		} catch (error) {
			toast.error(message(error));
		} finally {
			saving = false;
		}
	};

	const askAgent = async () => {
		if (asking) return;
		asking = true;
		try {
			const { chat_id } = await ensurePrimaryChat(danaToken());
			await goto(`/c/${chat_id}`);
		} catch (error) {
			toast.error(message(error));
		} finally {
			asking = false;
		}
	};

	const onTabKeydown = (event: KeyboardEvent) => {
		const rtl = getComputedStyle(event.currentTarget as HTMLElement).direction === 'rtl';
		const next = filterAfterKey(filter, event.key, rtl);
		if (!next) return;
		event.preventDefault();
		filter = next;
		tabElements[next]?.focus();
	};

	const buttonClass =
		'inline-flex min-h-8 pointer-coarse:min-h-11 items-center justify-center gap-1.5 rounded-lg border border-border px-3 text-xs font-medium transition hover:bg-black/[0.035] dark:hover:bg-white/[0.045] focus-visible:outline-2 focus-visible:outline-(--dana-focus) disabled:opacity-60';
	const primaryButtonClass =
		'inline-flex min-h-9 pointer-coarse:min-h-11 items-center gap-2 rounded-xl bg-(--dana-primary) px-3.5 text-sm font-medium text-(--dana-on-primary) transition hover:opacity-90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--dana-focus) disabled:opacity-60';
	const fieldClass =
		'w-full resize-y rounded-xl border border-border bg-transparent px-3 py-2 text-sm leading-6 focus-visible:outline-2 focus-visible:outline-(--dana-focus)';
</script>

<PageTitle title={`${$i18n.t('Memory')} / ${$WEBUI_NAME}`} />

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
		<h1 class="px-1 text-sm font-medium">{$i18n.t('Memory')}</h1>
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
							'Shared memories are also used in Chat. Agent-only memories stay with {{name}}.',
							{ name }
						)}
					</p>
					{#if !adding}
						<button type="button" class={primaryButtonClass} on:click={openAdd}>
							<Icon name="plus" size={16} strokeWidth={1.75} />
							{$i18n.t('Add Memory')}
						</button>
					{/if}
				</div>

				{#if adding}
					<form
						class="flex flex-col gap-3 rounded-2xl border border-border bg-surface px-4 py-3"
						on:submit|preventDefault={submitAdd}
					>
						<label class="flex flex-col gap-1.5">
							<span class="text-xs font-medium">{$i18n.t('What should be remembered?')}</span>
							<!-- svelte-ignore a11y-autofocus -->
							<textarea
								class={fieldClass}
								dir="auto"
								rows="3"
								maxlength="8000"
								autofocus
								bind:value={addText}
							></textarea>
						</label>
						<div class="flex flex-wrap items-center justify-between gap-3">
							<div
								role="radiogroup"
								aria-label={$i18n.t('Who can use this memory')}
								class="inline-flex gap-0.5 rounded-xl border border-border bg-elevated p-0.5"
							>
								{#each [{ id: 'shared', label: $i18n.t('memory.visibility.shared') }, { id: 'agent_only', label: $i18n.t( 'memory.visibility.agent_only', { name } ) }] as option (option.id)}
									{@const active = addVisibility === option.id}
									<button
										type="button"
										role="radio"
										aria-checked={active}
										class="min-h-7 pointer-coarse:min-h-10 rounded-[0.6rem] px-2.5 text-xs font-medium transition focus-visible:outline-2 focus-visible:outline-(--dana-focus) {active
											? 'bg-(--dana-primary) text-(--dana-on-primary)'
											: 'text-muted hover:text-content'}"
										on:click={() =>
											(addVisibility = option.id === 'shared' ? 'shared' : 'agent_only')}
									>
										<bdi dir="auto">{option.label}</bdi>
									</button>
								{/each}
							</div>
							<div class="flex gap-2">
								<button type="button" class={buttonClass} on:click={closeAdd}>
									{$i18n.t('Cancel')}
								</button>
								<button
									type="submit"
									class="{buttonClass} border-transparent bg-(--dana-primary) text-(--dana-on-primary) hover:opacity-90"
									disabled={saving || !addText.trim()}
								>
									{#if saving}<Spinner className="size-3.5" />{/if}
									{$i18n.t('Save')}
								</button>
							</div>
						</div>
					</form>
				{/if}

				{#if loaded && rows.length > 0}
					<div class="flex flex-wrap items-center gap-2">
						<div
							role="tablist"
							tabindex="-1"
							aria-label={$i18n.t('Filter memories')}
							class="inline-flex gap-0.5 rounded-xl border border-border bg-elevated p-0.5"
							on:keydown={onTabKeydown}
						>
							{#each tabs as tab (tab.id)}
								{@const active = filter === tab.id}
								<button
									bind:this={tabElements[tab.id]}
									type="button"
									role="tab"
									id="dana-memory-tab-{tab.id}"
									aria-selected={active}
									aria-controls="dana-memory-list"
									tabindex={active ? 0 : -1}
									class="inline-flex min-h-8 items-center gap-1.5 rounded-[0.6rem] px-2.5 text-[0.8125rem] font-medium transition pointer-coarse:min-h-10 focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-(--dana-focus) {active
										? 'bg-(--dana-primary) text-(--dana-on-primary) shadow-sm'
										: 'text-muted hover:text-content'}"
									on:click={() => (filter = tab.id)}
								>
									<bdi dir="auto" class="truncate">{tab.label}</bdi>
									<span class="text-xs opacity-80">{num(counts[tab.id])}</span>
								</button>
							{/each}
						</div>
						<input
							type="search"
							dir="auto"
							class="{fieldClass} min-h-9 min-w-40 flex-1 resize-none py-1"
							placeholder={$i18n.t('Search Memories')}
							aria-label={$i18n.t('Search Memories')}
							bind:value={query}
						/>
					</div>
				{/if}

				{#if !loaded}
					<div class="flex justify-center py-10 text-muted" role="status">
						<Spinner className="size-5" />
					</div>
				{:else if loadError && rows.length === 0}
					<p
						class="rounded-xl border border-border px-4 py-3 text-sm text-danger"
						role="alert"
						dir="auto"
					>
						{loadError}
					</p>
				{:else if rows.length === 0}
					<div
						class="flex flex-col items-center gap-3 rounded-2xl border border-dashed border-border px-4 py-10 text-center"
					>
						<span class="text-muted"><Icon name="memory" size={28} strokeWidth={1.5} /></span>
						<p class="text-sm font-medium">{$i18n.t('Nothing remembered yet')}</p>
						<p class="max-w-sm text-xs leading-5 text-muted" dir="auto">
							{$i18n.t('{{name}} learns your preferences as you work together. Say “remember that…” in a conversation, or add a memory yourself. {{name}} may also notice lasting preferences on its own. You can edit or delete anything here.', { name })}
						</p>
						<button type="button" class={primaryButtonClass} disabled={asking} on:click={askAgent}>
							{#if asking}<Spinner className="size-4" />{:else}<Icon
									name="sparkle"
									size={16}
									strokeWidth={1.5}
								/>{/if}
							{$i18n.t('Ask {{name}} to remember something', { name })}
						</button>
					</div>
				{:else if shown.length === 0}
					<p class="px-1 py-6 text-center text-sm text-muted">{$i18n.t('No results found')}</p>
				{:else}
					<div id="dana-memory-list" role="tabpanel" aria-labelledby="dana-memory-tab-{filter}" class="flex flex-col gap-5">
						{#each groups as group (group.id)}
						<section class="flex flex-col gap-2" aria-labelledby="dana-memory-group-{group.id}" data-memory-group={group.id}>
							<div class="px-1">
								<h2 id="dana-memory-group-{group.id}" class="text-xs font-semibold text-muted">
									{group.id === 'shared'
										? $i18n.t('Shared with Chat')
										: $i18n.t('Only {{name}}', { name })}
									<bdi>{num(group.rows.length)}</bdi>
								</h2>
								<p class="text-xs leading-5 text-muted" dir="auto">
									{group.id === 'shared'
										? $i18n.t('Chat can use these too.')
										: $i18n.t('Kept with {{name}}; Chat does not see these.', { name })}
								</p>
							</div>
						<ul class="flex flex-col gap-2">
							{#each group.rows as row (row.id)}
								{@const visibility = visibilityOf(row)}
								<li
									class="flex flex-col gap-2 rounded-2xl border border-border bg-surface px-4 py-3"
								>
									{#if editingId === row.id}
										<!-- svelte-ignore a11y-autofocus -->
										<textarea
											class={fieldClass}
											dir="auto"
											rows="3"
											maxlength="8000"
											autofocus
											aria-label={$i18n.t('Edit')}
											bind:value={editText}
										></textarea>
										<div class="flex gap-2">
											<button
												type="button"
												class="{buttonClass} border-transparent bg-(--dana-primary) text-(--dana-on-primary) hover:opacity-90"
												disabled={!!busy[row.id] || !editText.trim()}
												on:click={() => saveEdit(row)}
											>
												{#if busy[row.id]}<Spinner className="size-3.5" />{/if}
												{$i18n.t('Save')}
											</button>
											<button type="button" class={buttonClass} on:click={cancelEdit}>
												{$i18n.t('Cancel')}
											</button>
										</div>
									{:else}
										<p class="whitespace-pre-wrap break-words text-sm leading-6" dir="auto">
											{row.content}
										</p>
										{#if row.path}
											<p class="text-xs text-muted">
												<bdi dir="ltr" class="font-mono">{row.path}</bdi>
											</p>
										{/if}
										<div class="flex flex-wrap items-center gap-2">
											<button
												type="button"
												class="inline-flex min-h-6 pointer-coarse:min-h-9 items-center rounded-full border px-2.5 text-xs font-medium transition focus-visible:outline-2 focus-visible:outline-(--dana-focus) disabled:opacity-60 {visibility ===
												'shared'
													? 'border-border text-muted hover:text-content'
													: 'border-(--dana-primary) text-(--dana-primary)'}"
												disabled={!!busy[row.id]}
												aria-label={visibility === 'shared'
													? $i18n.t('Shared with Chat. Press to keep it with {{name}} only.', {
															name
														})
													: $i18n.t(
															'Only {{name}} uses this memory. Press to share it with Chat.',
															{ name }
														)}
												on:click={() => toggleVisibility(row)}
											>
												<bdi dir="auto"
													>{visibility === 'shared'
														? $i18n.t('memory.visibility.shared')
														: $i18n.t('memory.visibility.agent_only', { name })}</bdi
												>
											</button>
											<span class="text-xs text-muted"
												>{row.type === 'context'
													? $i18n.t('memory.type.context')
													: $i18n.t('memory.type.user')}</span
											>
											{#if memorySource(row.created_by)}
												<span class="text-xs text-muted" data-memory-source={memorySource(row.created_by)}
													>{memorySource(row.created_by) === 'manual'
														? $i18n.t('Added by you')
														: memorySource(row.created_by) === 'conversation'
															? $i18n.t('Remembered in a conversation')
															: $i18n.t('Noticed by {{name}}', { name })}</span
												>
											{/if}
											<span class="text-xs text-muted"
												>{$i18n.t('Updated {{date}}', { date: when(row.updated_at) })}</span
											>
											<span class="ms-auto flex gap-2">
												<button
													type="button"
													class={buttonClass}
													disabled={!!busy[row.id]}
													on:click={() => startEdit(row)}
												>
													{$i18n.t('Edit')}
												</button>
												<button
													type="button"
													class="{buttonClass} text-danger"
													disabled={!!busy[row.id]}
													on:click={() => askDelete(row)}
												>
													{$i18n.t('Delete')}
												</button>
											</span>
										</div>
									{/if}
								</li>
							{/each}
						</ul>
						</section>
						{/each}
					</div>
				{/if}
			{/if}
		</div>
	</div>
</div>

<ConfirmDialog
	title={$i18n.t('Delete Memory?')}
	bind:show={showDeleteConfirm}
	on:confirm={confirmDelete}
	on:cancel={() => (pendingDelete = null)}
/>
