<script lang="ts">
	import { danaToken } from '$dana/lib/auth';
	// The sidebar while the person is with their agent: Overview, the Conversation, Needs attention,
	// Ongoing work and Tasks, then Channels, then Memory and Settings. No chat history and no New Chat:
	// conversations made by Send to Dana or by workflow runs are reached from their source card or
	// result, not listed here. "Chat" goes back to regular Chat.
	import { getContext, onDestroy, onMount, tick } from 'svelte';
	import type { Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';
	import { toast } from 'svelte-sonner';

	import { goto } from '$app/navigation';
	import { page } from '$app/stores';
	import { mobile, onSocketRestored, showSidebar, socket } from '$lib/stores';
	import ConfirmDialog from '$lib/components/common/ConfirmDialog.svelte';
	import Spinner from '$lib/components/common/Spinner.svelte';
	import Icon from '$dana/components/ui/Icon.svelte';
	import {
		createChannel,
		deleteChannel,
		updateChannel,
		type DanaChannel
	} from '$dana/lib/apis/dana';
	import {
		agentOperations,
		agentOverview,
		agentSecondaryPages,
		isOnPage
	} from '$dana/lib/agentPages';
	import { badgeText } from '$dana/lib/attention';
	import { attentionCount, watchAttention } from '$dana/lib/stores/attention';
	import { getActiveLocale } from '$dana/lib/i18n/locale';
	import { localizeDigits } from '$dana/lib/utils/digits';
	import { openPrimaryConversation } from '$dana/lib/openPrimary';
	import { danaAgent, displayAgentName, openChatIsDana } from '$dana/lib/stores/agent';
	import {
		activeChannels,
		archivedChannels,
		CHANNEL_NAME_MAX,
		channelNameProblem,
		channelsOpen,
		danaChannels,
		ensureEverythingChannel,
		loadChannels,
		watchChannels
	} from '$dana/lib/stores/channels';
	import Destinations from '$dana/components/layout/Destinations.svelte';

	const i18n = getContext<Writable<i18nType>>('i18n');

	$: tr = (key: string, options?: Record<string, unknown>) => $i18n.t(key, options) as string;
	$: lang = $i18n ? getActiveLocale() : 'en-US';
	$: waiting = $attentionCount.total;
	$: name = displayAgentName($danaAgent, (key) => $i18n.t(key) as string);
	$: path = $page.url.pathname;
	$: primaryId = $danaAgent?.primary_chat_id ?? null;
	$: mainActive = !!primaryId && path === `/c/${primaryId}`;
	$: active = activeChannels($danaChannels);
	$: archived = archivedChannels($danaChannels);

	let opening = false;
	let adding = false;
	let newName = '';
	let saving = false;
	let menuFor: string | null = null;
	let renaming: string | null = null;
	let renameValue = '';
	let showArchived = false;
	let confirmDelete: DanaChannel | null = null;
	let showConfirm = false;
	// Archiving a channel with ongoing work asks first: that work keeps running and reporting there.
	let confirmArchive: DanaChannel | null = null;
	let showArchiveConfirm = false;
	let addInput: HTMLInputElement;
	let renameInput: HTMLInputElement;

	const closeDrawer = () => {
		if ($mobile) showSidebar.set(false);
	};

	const fail = (error: unknown) =>
		toast.error(error instanceof Error ? error.message : String(error));

	const openMain = async (event: MouseEvent) => {
		if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || event.button !== 0)
			return;
		event.preventDefault();
		if (opening) return;
		opening = true;
		try {
			await openPrimaryConversation();
		} catch (error) {
			fail(error);
		} finally {
			opening = false;
		}
	};

	const startAdding = async () => {
		channelsOpen.set(true);
		adding = true;
		newName = '';
		await tick();
		addInput?.focus();
	};

	$: addProblem = adding && newName.trim() ? channelNameProblem(newName, $danaChannels) : null;

	const add = async () => {
		const problem = channelNameProblem(newName, $danaChannels);
		if (problem) {
			toast.error(tr(problem));
			return;
		}
		if (saving) return;
		saving = true;
		try {
			const made = await createChannel(danaToken(), newName);
			adding = false;
			newName = '';
			await loadChannels();
			closeDrawer();
			await goto(`/c/${made.chat_id}`);
		} catch (error) {
			fail(error);
		} finally {
			saving = false;
		}
	};

	const startRename = async (channel: DanaChannel) => {
		menuFor = null;
		renaming = channel.id;
		renameValue = channel.name;
		await tick();
		renameInput?.select();
	};

	const rename = async (channel: DanaChannel) => {
		const value = renameValue;
		if (value.trim() === channel.name) {
			renaming = null;
			return;
		}
		const problem = channelNameProblem(value, $danaChannels, channel.id);
		if (problem) {
			toast.error(tr(problem));
			return;
		}
		try {
			await updateChannel(danaToken(), channel.id, { name: value });
			renaming = null;
			await loadChannels();
		} catch (error) {
			fail(error);
		}
	};

	const setArchived = async (channel: DanaChannel, value: boolean, confirmed = false) => {
		menuFor = null;
		if (value && !confirmed && channel.ongoing_work) {
			confirmArchive = channel;
			showArchiveConfirm = true;
			return;
		}
		try {
			await updateChannel(danaToken(), channel.id, { archived: value });
			await loadChannels();
			toast.success(
				value
					? tr('“{{name}}” archived. Its ongoing work keeps reporting there.', {
							name: channel.name
						})
					: tr('“{{name}}” is back in Channels.', { name: channel.name })
			);
		} catch (error) {
			fail(error);
		}
	};

	const askDelete = (channel: DanaChannel) => {
		menuFor = null;
		confirmDelete = channel;
		showConfirm = true;
	};

	const remove = async () => {
		const channel = confirmDelete;
		if (!channel) return;
		try {
			const result = await deleteChannel(danaToken(), channel.id);
			await loadChannels();
			toast.success(
				result.workflows.length || result.tasks
					? tr('“{{name}}” deleted. Its ongoing work now reports in the main conversation.', {
							name: channel.name
						})
					: tr('“{{name}}” deleted.', { name: channel.name })
			);
			if (path === `/c/${channel.chat_id}`) await openPrimaryConversation({ replaceState: true });
		} catch (error) {
			fail(error);
		} finally {
			confirmDelete = null;
		}
	};

	// A channel deleted elsewhere (another device, or by approving its card): leave its page.
	const followChanges = (channels: DanaChannel[] | null) => {
		const open = path.startsWith('/c/') ? path.slice(3) : null;
		if (!channels || !open || !$openChatIsDana || open === primaryId) return;
		const known = channels.some((channel) => channel.chat_id === open);
		if (!known && wasChannel(open)) void openPrimaryConversation({ replaceState: true });
	};
	let seenChannelChats = new Set<string>();
	$: for (const channel of $danaChannels ?? []) seenChannelChats.add(channel.chat_id);
	const wasChannel = (chatId: string) => seenChannelChats.has(chatId);

	let stopWatching = () => {};
	$: {
		stopWatching();
		stopWatching = watchChannels($socket, undefined, followChanges);
	}
	// The count beside Needs attention follows the server's changes while the sidebar is open.
	let stopAttention = () => {};
	$: {
		stopAttention();
		stopAttention = watchAttention($socket);
	}
	// The person's "Everything" channel is made the first time the list is read without one.
	const loadAndEnsure = async () => {
		const channels = await loadChannels();
		if ($danaAgent?.available) void ensureEverythingChannel(channels, tr('Everything'));
	};
	onMount(() => {
		void loadAndEnsure();
		return onSocketRestored(() => void loadAndEnsure());
	});
	onDestroy(() => {
		stopWatching();
		stopAttention();
	});

	const rowClass = (current: boolean) =>
		`group flex min-w-0 grow items-center gap-2 rounded-lg px-2.5 py-1.5 text-start transition pointer-coarse:min-h-11 focus-ring ${
			current
				? 'dana-nav-active bg-black/[0.06] dark:bg-white/[0.08]'
				: 'hover:bg-gray-100 dark:hover:bg-gray-900'
		}`;
	const iconButton =
		'flex size-7 shrink-0 items-center justify-center rounded-lg text-muted transition hover:bg-gray-100 hover:text-content pointer-coarse:size-11 dark:hover:bg-gray-900 focus-ring';
</script>

<nav
	id="dana-agent-sidebar"
	class="flex flex-col gap-3 px-2 py-2 text-gray-700 dark:text-gray-300"
	aria-label={tr('{{name}} navigation', { name })}
>
	<!-- The mode switcher stays at the top while the rest scrolls. -->
	<div class="sticky top-0 z-10 -mx-2 -mt-2 bg-base-50 px-2.5 pb-1.5 pt-2 dark:bg-base-950">
		<Destinations mode="agent" agentAvailable />
	</div>

	<div class="flex flex-col gap-0.5" role="group" aria-label={tr('Assistant')}>
		<a
			href={agentOverview.href}
			draggable="false"
			id="dana-overview-link"
			class={rowClass(isOnPage(path, agentOverview.href))}
			aria-current={isOnPage(path, agentOverview.href) ? 'page' : undefined}
			on:click={closeDrawer}
		>
			<span class="flex size-4 shrink-0 items-center justify-center"
				><Icon name={agentOverview.icon} size={16} strokeWidth={1.5} /></span
			>
			<span class="truncate text-[0.8125rem] leading-5">{tr(agentOverview.label)}</span>
		</a>
		<a
			href={primaryId ? `/c/${primaryId}` : '/agent'}
			draggable="false"
			id="dana-main-conversation"
			class={rowClass(mainActive)}
			aria-current={mainActive ? 'page' : undefined}
			aria-busy={opening}
			on:click={openMain}
		>
			<span class="flex size-4 shrink-0 items-center justify-center">
				{#if opening}<Spinner className="size-3.5" />{:else}<Icon
						name="sparkle"
						size={16}
						strokeWidth={1.5}
					/>{/if}
			</span>
			<span class="truncate text-[0.8125rem] leading-5">{tr('Conversation')}</span>
		</a>
		{#each agentOperations as item (item.href)}
			{@const current = isOnPage(path, item.href)}
			<a
				href={item.href}
				draggable="false"
				class={rowClass(current)}
				aria-current={current ? 'page' : undefined}
				on:click={closeDrawer}
			>
				<span class="flex size-4 shrink-0 items-center justify-center"
					><Icon name={item.icon} size={16} strokeWidth={1.5} /></span
				>
				<span class="truncate text-[0.8125rem] leading-5">{tr(item.label)}</span>
				{#if item.href === '/agent/attention' && waiting > 0}
					<span
						class="ms-auto inline-flex min-w-5 shrink-0 items-center justify-center rounded-full bg-(--dana-accent) px-1.5 text-[0.6875rem] font-semibold leading-5 text-(--dana-on-accent)"
						data-attention-count={waiting}
						role="status"
						aria-label={tr('{{n}} items need your attention', { n: localizeDigits(waiting, lang) })}
						><bdi>{localizeDigits(badgeText(waiting), lang)}</bdi></span
					>
				{/if}
			</a>
		{/each}
	</div>

	<section aria-labelledby="dana-channels-heading" class="flex flex-col gap-0.5">
		<div class="flex items-center gap-1 ps-1">
			<button
				type="button"
				class="flex min-w-0 grow items-center gap-1 rounded-lg px-2 py-1 text-[0.8125rem] font-semibold text-content transition focus-ring"
				aria-expanded={$channelsOpen}
				aria-controls="dana-channel-list"
				on:click={() => channelsOpen.set(!$channelsOpen)}
			>
				<span id="dana-channels-heading">{tr('Channels')}</span>
				<span
					class="flex transition-transform {$channelsOpen ? '' : 'ltr:-rotate-90 rtl:rotate-90'}"
					><Icon name="chevron-down" size={14} strokeWidth={2} /></span
				>
			</button>
			<button
				type="button"
				id="dana-new-channel"
				class={iconButton}
				aria-label={tr('New channel')}
				title={tr('New channel')}
				on:click={startAdding}
			>
				<Icon name="plus" size={16} strokeWidth={1.75} />
			</button>
		</div>

		{#if $channelsOpen}
			<ul id="dana-channel-list" class="flex flex-col gap-0.5" role="list">
				{#if adding}
					<li>
						<form
							class="flex flex-col gap-1 px-1"
							on:submit|preventDefault={add}
							aria-label={tr('New channel')}
						>
							<input
								bind:this={addInput}
								bind:value={newName}
								id="dana-new-channel-name"
								dir="auto"
								maxlength={CHANNEL_NAME_MAX}
								class="w-full rounded-xl border border-[var(--dana-border)] bg-[var(--dana-surface)] px-3 py-1.5 text-sm outline-none focus-ring"
								placeholder={tr('Channel name, e.g. Fitness')}
								aria-invalid={addProblem ? 'true' : undefined}
								aria-describedby={addProblem ? 'dana-new-channel-problem' : undefined}
								disabled={saving}
								on:keydown={(event) => {
									if (event.key === 'Escape') adding = false;
								}}
							/>
							{#if addProblem}<span
									id="dana-new-channel-problem"
									class="px-2 text-xs text-[var(--dana-danger,#b42318)]">{tr(addProblem)}</span
								>{/if}
							<div class="flex justify-end gap-1">
								<button
									type="button"
									class="rounded-lg px-2.5 py-1 text-xs transition hover:bg-gray-100 dark:hover:bg-gray-900 pointer-coarse:min-h-11 focus-ring"
									on:click={() => (adding = false)}>{tr('Cancel')}</button
								>
								<button
									type="submit"
									class="rounded-lg bg-[var(--dana-primary)] px-2.5 py-1 text-xs font-medium text-[var(--dana-on-primary)] transition hover:bg-[var(--dana-primary-hover)] disabled:opacity-50 pointer-coarse:min-h-11 focus-ring"
									disabled={saving || !newName.trim() || !!addProblem}
									>{saving ? tr('Creating…') : tr('Create')}</button
								>
							</div>
						</form>
					</li>
				{/if}

				{#each active as channel (channel.id)}
					{@const current = path === `/c/${channel.chat_id}`}
					<li class="flex flex-col">
						{#if renaming === channel.id}
							<form class="px-1" on:submit|preventDefault={() => rename(channel)}>
								<input
									bind:this={renameInput}
									bind:value={renameValue}
									dir="auto"
									maxlength={CHANNEL_NAME_MAX}
									aria-label={tr('Rename channel')}
									class="w-full rounded-xl border border-[var(--dana-border)] bg-[var(--dana-surface)] px-3 py-1.5 text-sm outline-none focus-ring"
									on:keydown={(event) => {
										if (event.key === 'Escape') renaming = null;
									}}
									on:blur={() => rename(channel)}
								/>
							</form>
						{:else}
							<div class="flex items-center">
								<a
									href={`/c/${channel.chat_id}`}
									draggable="false"
									class={rowClass(current)}
									aria-current={current ? 'page' : undefined}
									data-channel={channel.name}
									on:click={closeDrawer}
								>
									<span
										class="flex size-4 shrink-0 items-center justify-center text-muted"
										aria-hidden="true">#</span
									>
									<bdi dir="auto" class="truncate text-[0.8125rem] leading-5">{channel.name}</bdi>
								</a>
								<button
									type="button"
									class={iconButton}
									aria-label={tr('Manage {{name}}', { name: channel.name })}
									aria-expanded={menuFor === channel.id}
									on:click={() => (menuFor = menuFor === channel.id ? null : channel.id)}
								>
									<Icon name="dots" size={16} strokeWidth={1.75} />
								</button>
							</div>
							{#if menuFor === channel.id}
								<div
									class="ms-7 flex flex-wrap gap-1 py-1"
									role="group"
									aria-label={tr('Manage {{name}}', { name: channel.name })}
								>
									{#if !channel.default}
										<button
											type="button"
											class="dana-channel-action"
											on:click={() => startRename(channel)}
											><Icon name="rename" size={14} />{tr('Rename')}</button
										>
									{/if}
									<button
										type="button"
										class="dana-channel-action"
										on:click={() => setArchived(channel, true)}
										><Icon name="folder" size={14} />{tr('Archive')}</button
									>
									{#if !channel.default}
										<button
											type="button"
											class="dana-channel-action is-danger"
											on:click={() => askDelete(channel)}
											><Icon name="trash" size={14} />{tr('Delete')}</button
										>
									{/if}
								</div>
							{/if}
						{/if}
					</li>
				{/each}

				{#if !adding && active.length === 0}
					<li class="px-3 py-1 text-xs leading-5 text-muted">
						{tr('Keep ongoing topics apart: tap + or ask {{name}} for a channel.', { name })}
					</li>
				{/if}

				{#if archived.length}
					<li>
						<button
							type="button"
							class="flex w-full items-center gap-1 rounded-lg px-3 py-1 text-xs text-muted transition hover:text-content focus-ring pointer-coarse:min-h-11"
							aria-expanded={showArchived}
							on:click={() => (showArchived = !showArchived)}
						>
							{tr('Archived ({{count}})', { count: archived.length })}
							<span
								class="flex transition-transform {showArchived
									? ''
									: 'ltr:-rotate-90 rtl:rotate-90'}"
								><Icon name="chevron-down" size={12} strokeWidth={2} /></span
							>
						</button>
					</li>
					{#if showArchived}
						{#each archived as channel (channel.id)}
							{@const current = path === `/c/${channel.chat_id}`}
							<li class="flex items-center">
								<a
									href={`/c/${channel.chat_id}`}
									draggable="false"
									class="{rowClass(current)} opacity-75"
									aria-current={current ? 'page' : undefined}
									on:click={closeDrawer}
								>
									<span
										class="flex size-4 shrink-0 items-center justify-center text-muted"
										aria-hidden="true">#</span
									>
									<bdi dir="auto" class="truncate text-[0.8125rem] leading-5">{channel.name}</bdi>
								</a>
								<button
									type="button"
									class={iconButton}
									aria-label={tr('Restore {{name}}', { name: channel.name })}
									title={tr('Restore')}
									on:click={() => setArchived(channel, false)}
								>
									<Icon name="refresh" size={15} strokeWidth={1.75} />
								</button>
								{#if !channel.default}
									<button
										type="button"
										class={iconButton}
										aria-label={tr('Delete {{name}}', { name: channel.name })}
										title={tr('Delete')}
										on:click={() => askDelete(channel)}
									>
										<Icon name="trash" size={15} strokeWidth={1.75} />
									</button>
								{/if}
							</li>
						{/each}
					{/if}
				{/if}
			</ul>
		{/if}
	</section>

	<div class="flex flex-col gap-0.5 border-t border-[var(--dana-border)] pt-2" role="group">
		{#each agentSecondaryPages as item (item.href)}
			{@const current = isOnPage(path, item.href)}
			<a
				href={item.href}
				draggable="false"
				class={rowClass(current)}
				aria-current={current ? 'page' : undefined}
				on:click={closeDrawer}
			>
				<span class="flex size-4 shrink-0 items-center justify-center"
					><Icon name={item.icon} size={16} strokeWidth={1.5} /></span
				>
				<span class="truncate text-[0.8125rem] leading-5">{tr(item.label)}</span>
			</a>
		{/each}
	</div>
</nav>

<ConfirmDialog
	bind:show={showConfirm}
	title={tr('Delete “{{name}}”?', { name: confirmDelete?.name ?? '' })}
	message={confirmDelete?.ongoing_work
		? tr(
				'Its conversation is deleted. Its ongoing work ({{count}}) is kept and moves to the main conversation.',
				{
					count: confirmDelete.ongoing_work
				}
			)
		: tr('Its conversation is deleted. Tasks from it are kept.')}
	confirmLabel={tr('Delete')}
	onConfirm={remove}
	on:cancel={() => (confirmDelete = null)}
/>

<ConfirmDialog
	bind:show={showArchiveConfirm}
	title={tr('Archive “{{name}}”?', { name: confirmArchive?.name ?? '' })}
	message={tr(
		'Its ongoing work ({{count}}) keeps running and reporting there. Pause it first if it should stop. The channel stays under Archived and can be restored.',
		{ count: confirmArchive?.ongoing_work ?? 0 }
	)}
	confirmLabel={tr('Archive')}
	onConfirm={() => {
		const channel = confirmArchive;
		confirmArchive = null;
		if (channel) void setArchived(channel, true, true);
	}}
	on:cancel={() => (confirmArchive = null)}
/>

<style>
	.dana-channel-action {
		display: inline-flex;
		align-items: center;
		gap: 0.25rem;
		border-radius: 0.5rem;
		border: 1px solid var(--dana-border);
		padding: 0.2rem 0.55rem;
		font-size: 0.75rem;
		line-height: 1.25rem;
		transition: background-color 120ms ease;
	}
	.dana-channel-action:hover {
		background: var(--dana-surface-2, rgba(0, 0, 0, 0.04));
	}
	.dana-channel-action.is-danger {
		color: var(--dana-danger, #b42318);
	}
	@media (pointer: coarse) {
		.dana-channel-action {
			min-height: 2.75rem;
			padding-inline: 0.85rem;
		}
	}
</style>
