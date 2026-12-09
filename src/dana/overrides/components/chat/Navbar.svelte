<script lang="ts">
	import { getContext, onDestroy, type Snippet } from 'svelte';

	import {
		WEBUI_NAME,
		banners,
		chatId,
		config,
		mobile,
		selectedFolder,
		selectedMachineId,
		showSidebar,
		showTabs,
		temporaryChat,
		user
	} from '$lib/stores';

	import { slide } from 'svelte/transition';

	import Tooltip from '$lib/components/common/Tooltip.svelte';
	import AdjustmentsHorizontal from '$lib/components/icons/AdjustmentsHorizontal.svelte';

	import PencilSquare from '$lib/components/icons/PencilSquare.svelte';
	import Banner from '$lib/components/common/Banner.svelte';
	import Sidebar from '$lib/components/icons/Sidebar.svelte';

	import ChatBubbleDotted from '$lib/components/icons/ChatBubbleDotted.svelte';
	import ChatBubbleDottedChecked from '$lib/components/icons/ChatBubbleDottedChecked.svelte';

	import EllipsisHorizontal from '$lib/components/icons/EllipsisHorizontal.svelte';
	import ChatPlus from '$lib/components/icons/ChatPlus.svelte';
	import ChatCheck from '$lib/components/icons/ChatCheck.svelte';
	import SplitPanel from '$lib/components/icons/SplitPanel.svelte';
	import { isTemporaryChatId } from '$lib/utils/chatId';
	import ChatParticipants from '$lib/components/common/ChatParticipants.svelte';
	import Icon from '$dana/components/ui/Icon.svelte';
	import { modelSheetOpen, pickedModels } from '$dana/lib/stores/chatChrome';
	import { modelPickerName } from '$dana/lib/utils/modelNames';
	import { danaAgent, danaAgentName, displayAgentName, isDanaChat, openChatIsDana } from '$dana/lib/stores/agent';
	import { experienceCapabilities } from '$dana/lib/experience';
	import { getChatContext } from '$lib/components/chat/context';
	import DanaHandoffHost from '$dana/components/chat/DanaHandoffHost.svelte';
	import DanaSourceBanner from '$dana/components/chat/DanaSourceBanner.svelte';
	import ChatMemoryChip from '$dana/components/chat/ChatMemoryChip.svelte';
	import { lastRegularChat } from '$dana/lib/stores/phoneNav';
	import { channelOfChat, danaChannels } from '$dana/lib/stores/channels';

	const i18n: any = getContext('i18n');

	export let initNewChat: Function;
	export let onTemporaryChange: ((value: boolean) => void) | null = null;
	export let liveParticipants: { id: string; name: string }[] = [];
	export let scrollTop = 0;

	export let chat: any;
	export let history: any;
	export let title = '';
	export let tabbed = false;
	export let tabTitleEditor: Snippet | undefined = undefined;
	export let tabActions: Snippet | undefined = undefined;
	export let tabBarActions: Snippet | undefined = undefined;
	/** The chat menu, owned by Chat so main and side chats share it. */
	export let chatMenu: Snippet | undefined = undefined;
	export let chatStatus: Snippet | undefined = undefined;
	$: tabActions = renderChatActions;
	$: tabBarActions = renderTabBarActions;
	export let onSaveTempChat: () => {};
	export let deleteChatHandler: (id: string) => void;

	const { models } = getChatContext();

	// The model pill names the selected model, or counts them when comparing.
	$: pillLabel =
		$pickedModels.length > 1
			? $i18n.t('{{count}} models', { count: $pickedModels.length })
			: (() => {
					const model = ($models ?? []).find((m) => m.id === $pickedModels[0]);
					return model ? modelPickerName(model, $i18n.language, $danaAgentName) : $i18n.t('Select a model');
				})();

	// Tells the sidebar whether the open chat is Dana's (the primary conversation or a linked
	// chat), so its tab follows the chat. Reset on leave.
	$: openChatIsDana.set(!!chat?.id && isDanaChat(chat, $danaAgent?.primary_chat_id, history));
	// The phone tab bar's Chat tab returns to the last chat that is not Dana's. Only recorded once
	// the agent is known, so the primary conversation is never mistaken for a regular chat.
	$: if (
		chat?.id &&
		$danaAgent &&
		!$temporaryChat &&
		!isDanaChat(chat, $danaAgent.primary_chat_id, history)
	)
		lastRegularChat.set(`/c/${chat.id}`);
	onDestroy(() => openChatIsDana.set(false));
	// In a channel the bar names the channel; in the main conversation, the agent.
	$: openChannel = channelOfChat($danaChannels, chat?.id);
	$: agentTitle = openChannel ? `# ${openChannel.name}` : displayAgentName($danaAgent, $i18n.t);

	let closedBannerIds = [];

	const getDismissedBannerIds = (): string[] => {
		try {
			return JSON.parse(localStorage.getItem('dismissedBannerIds') ?? '[]');
		} catch {
			return [];
		}
	};
</script>

{#snippet renderTemporaryChatToggle()}
	{#if $user?.role === 'user' ? ($user?.permissions?.chat?.temporary ?? true) && !($user?.permissions?.chat?.temporary_enforced ?? false) : true}
		{#if !chat?.id}
			<Tooltip content={$i18n.t(`Temporary Chat`)}>
				<button
					class="dana-topbar-button"
					id="temporary-chat-button"
					on:click={() => onTemporaryChange?.(!$temporaryChat)}
					aria-label={$i18n.t(`Temporary Chat`)}
				>
					{#if $temporaryChat}
						<ChatBubbleDottedChecked className="size-5" strokeWidth="1.5" />
					{:else}
						<ChatBubbleDotted className="size-5" strokeWidth="1.5" />
					{/if}
				</button>
			</Tooltip>
		{/if}
	{/if}
{/snippet}

{#snippet renderTabBarActions()}
	{#if !$mobile}
		<!-- Quick model switch; comparing and pinning stay in the composer's dropdown. -->
		<button
			type="button"
			class="dana-model-pill"
			aria-haspopup="dialog"
			on:click={() => modelSheetOpen.set(true)}
		>
			<bdi dir="auto" class="truncate">{pillLabel}</bdi>
			<Icon name="chevron-down" size={16} strokeWidth={2} />
		</button>
	{/if}
	{@render renderTemporaryChatToggle()}
	{#if liveParticipants.length > 0}
		<div class="flex h-6 shrink-0 items-center px-1">
			<ChatParticipants participants={liveParticipants} mode="presence" avatarClass="size-4" />
		</div>
	{/if}
	{@render chatStatus?.()}
{/snippet}

{#snippet renderChatActions()}
	{#if !tabbed}{@render renderTemporaryChatToggle()}{/if}
	{#if $user?.role === 'user' ? ($user?.permissions?.chat?.temporary ?? true) && !($user?.permissions?.chat?.temporary_enforced ?? false) : true}
		{#if chat?.id && $temporaryChat}
			<Tooltip content={$i18n.t(`Save Chat`)}>
				<button
					class="dana-topbar-button"
					id="save-temporary-chat-button"
					on:click={async () => {
						onSaveTempChat();
					}}
					aria-label={$i18n.t(`Save Chat`)}
				>
					<ChatCheck className="size-4.5" strokeWidth="1.5" />
				</button>
			</Tooltip>
		{/if}
	{/if}

	{#if $mobile && !$temporaryChat && history?.currentId && !$openChatIsDana}
		<button
			class="dana-topbar-button"
			on:click={() => {
				initNewChat();
			}}
			aria-label={$i18n.t('New Chat')}
		>
			<Icon name="compose" />
		</button>
	{/if}

	{#if !tabbed && liveParticipants.length > 0}
		<div class="flex h-6 shrink-0 items-center px-1">
			<ChatParticipants participants={liveParticipants} mode="presence" avatarClass="size-4" />
		</div>
	{/if}

	{#if !tabbed}{@render chatStatus?.()}{/if}

	<ChatMemoryChip chatId={chat?.id} />
	{@render chatMenu?.()}
{/snippet}

<!-- Send to Dana: keeps this chat's hand-offs current and hosts the sheet. -->
<DanaHandoffHost {history} />

<button
	id="new-chat-button"
	class="hidden"
	on:click={() => {
		initNewChat();
	}}
	aria-label={$i18n.t('New Chat')}
/>

<nav
	class="sticky top-0 z-30 w-full {$mobile ? 'pt-1.5' : ''} {tabbed
		? 'pb-0.5'
		: $selectedFolder && !history.currentId
			? 'shrink-0 pb-1'
			: 'pb-1 -mb-12'} flex flex-col items-center drag-region"
>
	<div class:hidden={tabbed} class="flex items-center w-full {$mobile ? 'px-1.5' : 'ps-1.5 pe-1'}">
		<div
			id="navbar-bg-gradient-to-b"
			class="{chat?.id
				? 'visible'
				: 'invisible'} bg-linear-to-b via-40% to-97% from-base-0/90 via-base-0/50 to-transparent dark:from-base-900/90 dark:via-base-900/50 dark:to-transparent pointer-events-none absolute inset-0 -bottom-10 z-[-1]"
		></div>

		<div class=" flex max-w-full w-full mx-auto bg-transparent">
			<div class="flex items-center w-full max-w-full">
				{#if $mobile && !$showSidebar}
					<div class="flex flex-none items-center">
						<button
							id="sidebar-toggle-button"
							class="dana-topbar-button"
							on:click={() => {
								showSidebar.set(!$showSidebar);
							}}
							aria-label={$i18n.t('Open Sidebar')}
						>
							<Icon name="menu" directional />
						</button>
					</div>
				{/if}

				<div class="dana-topbar-center">
					<!-- The title stays for screen readers; the conversation is named in the chat list. -->
					<h1 class="sr-only">{title || chat?.chat?.title || $i18n.t('New Chat')}</h1>
					{#if !tabbed && $mobile}
						<!-- Phones pick the model in the composer; the bar names the chat. -->
						<div class="dana-topbar-title" aria-hidden="true">
							<bdi dir="auto" class="truncate"
								>{$openChatIsDana
									? agentTitle
									: chat?.id
										? title || chat?.chat?.title || $i18n.t('New Chat')
										: $i18n.t('Dana')}</bdi
							>
						</div>
					{:else if !tabbed && !$experienceCapabilities.modelSelection}
						<!-- The agent's conversation: no model to pick, just whose conversation it is. -->
						<div class="dana-topbar-title" id="dana-agent-title">
							<bdi dir="auto" class="truncate">{agentTitle}</bdi>
						</div>
					{:else if !tabbed}
						<button
							type="button"
							id="dana-model-pill"
							class="dana-model-pill"
							aria-haspopup="dialog"
							on:click={() => modelSheetOpen.set(true)}
						>
							<bdi dir="auto" class="truncate">{pillLabel}</bdi>
							<Icon name="chevron-down" size={16} strokeWidth={2} />
						</button>
					{:else if tabTitleEditor}
						{@render tabTitleEditor()}
					{/if}
					{#if chat?.id && !$temporaryChat && ($user?.role === 'admin' || ($user?.permissions?.chat?.delete ?? true))}
						<button
							id="delete-chat-button"
							aria-label={$i18n.t('Delete')}
							class="hidden"
							on:click={() => {
								deleteChatHandler(chat.id);
							}}
						>
							<EllipsisHorizontal className="size-4.5" strokeWidth="1.5" />
						</button>
					{/if}
				</div>

				<div class="lg:me-1 flex flex-none items-center gap-2 self-center">
					<!-- <div class="md:hidden flex self-center w-[0.0625rem] h-5 mx-2 bg-base-300 dark:bg-stone-700" /> -->

					{#if !tabbed}{@render renderChatActions()}{/if}

					{#if history.currentId || $selectedMachineId || $user?.role === 'admin' || ($user?.role === 'user' && ($user.permissions?.chat?.side_chat ?? false))}
						<Tooltip content={$i18n.t('Tabs')}>
							<button
								class="dana-topbar-button dana-desktop-only"
								on:click={() => showTabs.set(!$showTabs)}
								aria-label={$i18n.t('Tabs')}
								aria-expanded={!!$showTabs}
							>
								<SplitPanel className="size-4.5" strokeWidth="1" />
							</button>
						</Tooltip>
					{/if}
				</div>
			</div>
		</div>
	</div>

	{#if !tabbed}
		<div class="pointer-events-none flex w-full justify-center">
			<DanaSourceBanner {history} meta={chat?.meta} />
		</div>
	{/if}

	{#if !tabbed && $temporaryChat && isTemporaryChatId($chatId)}
		<div class=" w-full z-30 text-center">
			<div class="text-xs text-base-500">{$i18n.t('Temporary Chat')}</div>
		</div>
	{/if}

	<div class="absolute top-full start-0 end-0 h-fit">
		{#if !$selectedFolder && !history.currentId && !$chatId && ($banners.length > 0 || ($config?.license_metadata?.type ?? null) === 'trial' || (($config?.license_metadata?.seats ?? null) !== null && $config?.user_count > $config?.license_metadata?.seats))}
			<div class=" w-full z-30">
				<div
					class=" flex flex-col gap-1 w-full max-h-28 overflow-y-auto overscroll-contain md:max-h-none md:overflow-visible"
				>
					{#if ($config?.license_metadata?.type ?? null) === 'trial'}
						<Banner
							className="px-[11px] rounded-lg"
							banner={{
								type: 'info',
								title: $i18n.t('Trial License'),
								content: $i18n.t(
									'You are currently using a trial license. Please contact support to upgrade your license.'
								)
							}}
						/>
					{/if}

					{#if ($config?.license_metadata?.seats ?? null) !== null && $config?.user_count > $config?.license_metadata?.seats}
						<Banner
							className="px-[11px] rounded-lg"
							banner={{
								type: 'error',
								title: $i18n.t('License Error'),
								content: $i18n.t(
									'Exceeded the number of seats in your license. Please contact support to increase the number of seats.'
								)
							}}
						/>
					{/if}

					{#each $banners.filter((b) => !closedBannerIds.includes(b.id) && !(b.dismissible && getDismissedBannerIds().includes(b.id))) as banner (banner.id)}
						<Banner
							className="px-[11px] rounded-lg"
							{banner}
							on:dismiss={(e) => {
								const bannerId = e.detail;

								if (banner.dismissible) {
									localStorage.setItem(
										'dismissedBannerIds',
										JSON.stringify(
											[bannerId, ...getDismissedBannerIds()].filter((id) =>
												$banners.find((b) => b.id === id)
											)
										)
									);
								} else {
									closedBannerIds = [...closedBannerIds, bannerId];
								}
							}}
						/>
					{/each}
				</div>
			</div>
		{/if}
	</div>
</nav>
