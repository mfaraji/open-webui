<script lang="ts">
	// One task: check it off, edit its title or due date in place, open the chat it came from, delete it.
	import { createEventDispatcher, getContext } from 'svelte';
	import type { Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';

	import IconButton from '$dana/components/common/IconButton.svelte';
	import Icon from '$dana/components/ui/Icon.svelte';
	import type { DanaTask } from '$dana/lib/apis/dana';
	import {
		dueToInputValue,
		formatDueNs,
		inputValueToDue,
		isOverdue
	} from '$dana/lib/proposalFormat';
	import { TASK_TITLE_MAX, cleanTaskTitle } from '$dana/lib/tasksFormat';

	export let task: DanaTask;
	export let lang = 'en-US';
	export let disabled = false;

	const i18n = getContext<Writable<i18nType>>('i18n');
	const dispatch = createEventDispatcher<{
		toggle: void;
		title: string;
		due: number | null;
		delete: void;
	}>();

	let editing: 'title' | 'due' | null = null;
	let titleValue = '';
	let cancelled = false;

	$: finished = task.status !== 'open';
	$: due = formatDueNs(task.due_at, lang);
	$: overdue = !finished && isOverdue(task.due_at);

	const focusOnMount = (node: HTMLInputElement) => {
		node.focus();
		if (node.type === 'text') node.select();
	};

	const startTitle = () => {
		if (disabled) return;
		titleValue = task.title;
		cancelled = false;
		editing = 'title';
	};

	const finishTitle = () => {
		if (editing !== 'title') return;
		editing = null;
		if (cancelled) return;
		const title = cleanTaskTitle(titleValue);
		if (title && title !== task.title) dispatch('title', title);
	};

	const titleKey = (event: KeyboardEvent) => {
		if (event.key === 'Enter') {
			event.preventDefault();
			finishTitle();
		} else if (event.key === 'Escape') {
			event.preventDefault();
			cancelled = true;
			editing = null;
		}
	};

	const setDue = (value: string) => {
		editing = null;
		const next = inputValueToDue(value);
		if (next !== null && dueToInputValue(next) === dueToInputValue(task.due_at)) return;
		if (next === null && !task.due_at) return;
		dispatch('due', next);
	};
</script>

<li class="flex items-start gap-3 px-3 py-2.5">
	<button
		type="button"
		role="checkbox"
		aria-checked={task.status === 'done'}
		aria-label={finished ? $i18n.t('Mark as not done') : $i18n.t('Mark as done')}
		class="mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-full border transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--dana-focus) disabled:opacity-50 pointer-coarse:size-6 {finished
			? 'border-primary bg-primary text-(--dana-on-primary)'
			: 'border-(--dana-outline) hover:border-primary'}"
		{disabled}
		on:click={() => dispatch('toggle')}
	>
		{#if finished}<Icon name="check" size={14} strokeWidth={2.4} />{/if}
	</button>

	<div class="min-w-0 flex-1">
		{#if editing === 'title'}
			<input
				type="text"
				class="w-full rounded-lg border border-(--dana-outline) bg-canvas px-2 py-1 text-sm focus-visible:outline-2 focus-visible:outline-(--dana-focus)"
				dir="auto"
				maxlength={TASK_TITLE_MAX}
				aria-label={$i18n.t('Task title')}
				bind:value={titleValue}
				on:keydown={titleKey}
				on:blur={finishTitle}
				use:focusOnMount
			/>
		{:else}
			<button
				type="button"
				class="w-full rounded text-start text-sm leading-6 break-words focus-visible:outline-2 focus-visible:outline-(--dana-focus) {finished
					? 'text-muted line-through decoration-1'
					: 'text-content'}"
				dir="auto"
				{disabled}
				on:click={startTitle}>{task.title}</button
			>
		{/if}

		{#if task.notes}
			<p class="mt-0.5 line-clamp-2 text-xs text-muted break-words" dir="auto">{task.notes}</p>
		{/if}

		<div class="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs">
			{#if editing === 'due'}
				<span class="inline-flex items-center gap-1.5">
					<input
						type="date"
						class="rounded-lg border border-(--dana-outline) bg-canvas px-2 py-1 text-xs focus-visible:outline-2 focus-visible:outline-(--dana-focus)"
						aria-label={$i18n.t('Due date')}
						value={dueToInputValue(task.due_at)}
						on:change={(event) => setDue(event.currentTarget.value)}
						on:keydown={(event) => event.key === 'Escape' && (editing = null)}
						use:focusOnMount
					/>
					{#if task.due_at}
						<button
							type="button"
							class="rounded text-xs text-muted underline underline-offset-2 hover:text-content pointer-coarse:min-h-9"
							on:click={() => setDue('')}>{$i18n.t('Remove due date')}</button
						>
					{/if}
					<button
						type="button"
						class="rounded text-xs text-muted underline underline-offset-2 hover:text-content pointer-coarse:min-h-9"
						on:click={() => (editing = null)}>{$i18n.t('Cancel')}</button
					>
				</span>
			{:else}
				<button
					type="button"
					class="inline-flex items-center gap-1 rounded text-xs transition hover:text-content focus-visible:outline-2 focus-visible:outline-(--dana-focus) pointer-coarse:min-h-9 {overdue
						? 'font-medium text-danger'
						: 'text-muted'}"
					{disabled}
					aria-label={due ? $i18n.t('Change due date') : $i18n.t('Add due date')}
					on:click={() => (editing = 'due')}
				>
					<Icon name="calendar" size={14} />
					{#if due}
						<span
							><bdi>{due.text}</bdi>{#if due.gregorian}&nbsp;<span class="opacity-80"
									>({due.gregorian})</span
								>{/if}</span
						>
						{#if overdue}<span>· {$i18n.t('Overdue')}</span>{/if}
					{:else}
						<span>{$i18n.t('Add due date')}</span>
					{/if}
				</button>
			{/if}

			{#if task.status === 'cancelled'}
				<span class="text-muted">{$i18n.t('Cancelled')}</span>
			{/if}

			{#if task.source_chat_id}
				<a
					href={`/c/${encodeURIComponent(task.source_chat_id)}`}
					class="inline-flex items-center gap-1 rounded text-muted underline-offset-2 hover:text-content hover:underline focus-visible:outline-2 focus-visible:outline-(--dana-focus) pointer-coarse:min-h-9"
				>
					<Icon name="chat-dotted" size={14} />
					{$i18n.t('From chat')}
				</a>
			{/if}
		</div>
	</div>

	<IconButton
		size="sm"
		tone="danger"
		label={$i18n.t('Delete task')}
		{disabled}
		className="pointer-coarse:size-9"
		on:click={() => dispatch('delete')}
	>
		<Icon name="trash" size={16} />
	</IconButton>
</li>
