<script lang="ts">
	import type { MachineContext } from '$lib/types';
	import type { FolderSection } from '$lib/utils/folders';
	import type { Writable } from 'svelte/store';
	import { toast } from 'svelte-sonner';
	import { marked } from 'marked';
	import DOMPurify from 'dompurify';

	import { getContext, onDestroy, tick, createEventDispatcher, type Snippet } from 'svelte';
	import { blur, fade } from 'svelte/transition';

	const dispatch = createEventDispatcher();

	import { updateFolderById } from '$lib/apis/folders';

	import { hasConfiguredName, modelPickerName } from '$dana/lib/utils/modelNames';
	import { danaAgentName } from '$dana/lib/stores/agent';
	import { PHONE_SUGGESTION_LIMIT } from '$dana/lib/utils/promptSuggestions'; // dana-hook
	import { config, mobile, user, selectedFolder } from '$lib/stores';
	import { sanitizeResponseContent, extractCurlyBraceWords } from '$lib/utils';
	import {
		resolveLocalizedModelPromptSuggestions,
		resolveLocalizedPromptSuggestions
	} from '$lib/utils/localizedContent';
	import { WEBUI_API_BASE_URL, WEBUI_BASE_URL } from '$lib/constants';

	import Suggestions from '$lib/components/chat/Suggestions.svelte';
	import ContinueFolders from '$lib/components/chat/ContinueFolders.svelte';
	import Tooltip from '$lib/components/common/Tooltip.svelte';
	import EyeSlash from '$lib/components/icons/EyeSlash.svelte';
	import MessageInput from '$lib/components/chat/MessageInput.svelte';
	import { getChatContext } from '$lib/components/chat/context';

	const { models: _models, temporary } = getChatContext();

	const i18n: any = getContext('i18n');

	export let createMessagePair: Function;
	export let stopResponse: Function;

	export let autoScroll = false;
	export let callActive = false;
	export let callEnabled = true;

	export let atSelectedModel: Model | undefined;
	export let selectedModels: [''];
	export let onModelSelect: (models: string[]) => void = () => {};
	export let chatFiles: any[] = [];
	export let params: Record<string, any> = {};
	export let onParamChange: (key: string, value: unknown) => void = () => {};

	export let history;
	export let chatId = '';
	export let onNewFolderChat: () => void = () => {};
	export let folderTabActions: import('svelte').Snippet | undefined = undefined;
	/** Opens the folder's files in tabs. */
	export let onOpenFiles: import('./Messages/machinePaths').OpenMachinePath = () => {};

	export let prompt = '';
	export let files = [];
	export let machineContext: MachineContext | null = null;
	export let machineSelectionEnabled = true;
	export let disabled = false;
	export let placeholder = '';
	export let selectedMachineId: Pick<Writable<string | null>, 'subscribe' | 'set'>;
	export let machineSkills: Writable<any[]>;
	export let messageInput = null;
	export let autofocus = true;

	export let selectedToolIds = [];
	export let selectedSkillIds = [];
	export let selectedFilterIds = [];
	export let pendingOAuthTools = [];

	export let showCommands = false;

	export let imageGenerationEnabled = false;
	export let selectedImageModelId = '';
	export let videoGenerationEnabled = false;
	export let selectedVideoModelId = '';
	export let codeInterpreterEnabled = false;
	export let webSearchEnabled = false;
	export let toolApprovalMode = 'full';
	export let onToolApprovalModeChange: Function = () => {};
	export let oauthRedirectHandler: Function = () => {};

	export let onUpload: Function = (e) => {};
	export let onUpdate: (data?: { file?: any }) => void = () => {};
	export let onSelect = (e) => {};
	export let onTemporaryChange: ((value: boolean) => void) | null = null;
	export let onChange = (e) => {};
	export let onWebSearchToggle: Function = () => {};
	export let messageQueue: { id: string; prompt: string; files: any[] }[] = [];
	export let onQueueSendNow: (id: string) => void = () => {};
	export let onQueueEdit: (id: string) => void = () => {};
	export let onQueueDelete: (id: string) => void = () => {};
	export let askUser = {
		show: false,
		questions: [],
		allowOther: true,
		timeoutMs: null,
		onConfirm: (_value: any) => {},
		onCancel: () => {}
	};

	export let dragged = false;

	// Height of the floating folder composer, so lists can scroll clear of it.
	let composerHeight = 0;
	// The composer belongs with the folder's overview and chats, not its tasks, knowledge or library.
	export let folderSection: FolderSection = 'overview';
	$: if (!$selectedFolder) {
		folderTabActions = undefined;
		folderSection = 'overview';
	}
	onDestroy(() => {
		folderTabActions = undefined;
		folderSection = 'overview';
	});
	$: folderComposer = ['overview', 'chats'].includes(folderSection);

	let models = [];
	export let selectedModelIdx = 0;
	let selectedModel;
	let selectedModelDescription = '';
	let selectedSuggestionPrompts = [];

	$: models = selectedModels.map((id) => ($_models ?? []).find((m) => m.id === id));
	$: selectedModel = atSelectedModel ?? models[selectedModelIdx];
	// The hero only welcomes the user; a licence may still set its own line under the heading.
	$: selectedModelDescription = $config?.license_metadata?.chat_placeholder_description || '';

	// The model's own suggestions come first, then recent chats, then the default suggestions.
	$: modelSuggestionPrompts =
		resolveLocalizedModelPromptSuggestions(atSelectedModel, $i18n.language) ??
		resolveLocalizedModelPromptSuggestions(models[selectedModelIdx], $i18n.language);
	$: selectedSuggestionPrompts =
		modelSuggestionPrompts ??
		resolveLocalizedPromptSuggestions(
			$config?.default_prompt_suggestions,
			$config?.default_prompt_suggestions_i18n ?? {},
			$i18n.language,
			(key) => $i18n.t(key)
		);

	// True when viewing a shared folder the current user doesn't own AND lacks write access
	$: folderReadOnly =
		$selectedFolder != null &&
		$user?.role !== 'admin' &&
		$selectedFolder.user_id !== $user?.id &&
		!$selectedFolder.write_access;
</script>

{#snippet composer(defaultPlaceholder = '')}
	<MessageInput
		{selectedMachineId}
		{autofocus}
		{machineSelectionEnabled}
		{disabled}
		{machineSkills}
		{chatId}
		{onTemporaryChange}
		bind:machineContext
		{callActive}
		{callEnabled}
		bind:this={messageInput}
		{history}
		bind:selectedModels
		{onModelSelect}
		bind:chatFiles
		bind:params
		{onParamChange}
		bind:files
		bind:prompt
		bind:autoScroll
		bind:selectedToolIds
		bind:selectedSkillIds
		bind:selectedFilterIds
		bind:imageGenerationEnabled
		bind:selectedImageModelId
		bind:videoGenerationEnabled
		bind:selectedVideoModelId
		bind:codeInterpreterEnabled
		bind:webSearchEnabled
		bind:atSelectedModel
		bind:showCommands
		bind:dragged
		{pendingOAuthTools}
		{oauthRedirectHandler}
		{toolApprovalMode}
		{onToolApprovalModeChange}
		{stopResponse}
		{createMessagePair}
		placeholder={placeholder || defaultPlaceholder}
		{onChange}
		{onUpload}
		{onUpdate}
		{messageQueue}
		{onQueueSendNow}
		{onQueueEdit}
		{onQueueDelete}
		{askUser}
		{onWebSearchToggle}
		on:chatVariables
		on:submit={(e) => {
			dispatch('submit', e.detail);
		}}
	/>
{/snippet}

<div
	class="w-full {$selectedFolder
		? 'flex h-full min-h-0 flex-col overflow-hidden'
		: 'dana-empty m-auto max-w-[58rem] overflow-x-clip px-1 md:@3xl:px-20 py-24'} text-center"
>
	<!-- In a folder, temporary mode shows on the composer alone. -->
	{#if $temporary && !$selectedFolder}
		<Tooltip
			content={$i18n.t("This chat won't appear in history and your messages will not be saved.")}
			className="w-full flex justify-center mb-0.5"
			placement="top"
		>
			<div class="flex items-center gap-1.5 text-base-500 text-xs my-1 w-fit">
				<EyeSlash strokeWidth="2" className="size-3.5" />{$i18n.t('Temporary Chat')}
			</div>
		</Tooltip>
	{/if}

	{#if $selectedFolder}
		<div
			class="relative min-h-0 w-full flex-1"
			style="--folder-composer-space: {folderReadOnly || !folderComposer ? 0 : composerHeight}px"
		>
			{#await import('$lib/components/chat/Placeholder/FolderPlaceholder.svelte') then { default: FolderPlaceholder }}
				<FolderPlaceholder
					folder={$selectedFolder}
					readOnly={folderReadOnly}
					bind:folderTabActions
					bind:folderSection
					onNewChat={onNewFolderChat}
					{onOpenFiles}
				/>

				{#if !folderReadOnly}
					<!-- Same mount as the in-chat composer, floating over the list and board. -->
					<div
						class="pointer-events-none absolute inset-x-0 bottom-0 bg-linear-to-t from-base-0 from-40% to-transparent pt-8 pb-[max(0.5rem,calc(env(safe-area-inset-bottom)/2))] text-start dark:from-base-900 {dragged
							? 'z-0'
							: 'z-10'}"
						class:hidden={!folderComposer}
						bind:clientHeight={composerHeight}
					>
						<div class="pointer-events-auto">
							{@render composer()}
						</div>
					</div>
				{/if}
			{/await}
		</div>
	{:else}
		<div
			class="dana-empty-hero w-full shrink-0 text-3xl text-base-800 dark:text-base-100 text-center flex items-center gap-4"
		>
			<div class="w-full flex flex-col justify-center items-center">
				<!-- The model is chosen from the composer toolbar; the hero only welcomes the user. -->
				{#if models.length > 1}
					<div class="dana-empty-extra flex shrink-0 justify-center mb-3">
						<div class="flex -space-x-4 mb-0.5" in:fade={{ duration: 100 }}>
							{#each models as model, modelIdx}
								<Tooltip content={modelPickerName(model, $i18n.language, $danaAgentName)} placement="top">
									<button
										aria-hidden={models.length <= 1}
										tabindex={models.length > 1 ? 0 : -1}
										aria-label={$i18n.t('Get information on {{name}} in the UI', {
											name: modelPickerName(model, $i18n.language, $danaAgentName)
										})}
										on:click={() => {
											selectedModelIdx = modelIdx;
										}}
									>
										<img
											src={`${WEBUI_API_BASE_URL}/models/model/profile/image?id=${model?.id}${hasConfiguredName(model) ? `&lang=${$i18n.language}` : ''}&v=${model?.info?.updated_at}`}
											class=" size-9 @sm:size-10 rounded-2xl"
											aria-hidden="true"
											draggable="false"
											on:error={(e) => {
												// LICENSE covers this Open WebUI fallback logo.
												// Do not alter, remove, obscure, or replace it except as LICENSE permits:
												// https://docs.openwebui.com/license.
												e.currentTarget.src = '/favicon.png';
											}}
										/>
									</button>
								</Tooltip>
							{/each}
						</div>
					</div>
				{/if}

				<h1 class="dana-welcome-heading px-5 max-w-xl" in:fade={{ duration: 100 }}>
					{$i18n.t('How can I help you?')}
				</h1>

				<div class="dana-empty-extra flex mt-1 mb-2">
					<div in:fade={{ duration: 100, delay: 50 }}>
						{#if selectedModelDescription}
							<Tooltip
								className=" w-fit"
								content={DOMPurify.sanitize(
									marked.parse(
										sanitizeResponseContent(selectedModelDescription).replaceAll('\n', '<br>')
									)
								)}
								allowHTML={true}
								placement="top"
							>
								<div
									class="mt-0.5 px-2 text-sm font-normal text-base-500 dark:text-base-400 line-clamp-2 max-w-xl markdown"
								>
									{@html DOMPurify.sanitize(
										marked.parse(
											sanitizeResponseContent(selectedModelDescription).replaceAll('\n', '<br>')
										)
									)}
								</div>
							</Tooltip>

							{#if models[selectedModelIdx]?.info?.meta?.user && (!models[selectedModelIdx]?.info?.meta?.user.community || $config?.features.enable_community_sharing)}
								<div class="mt-0.5 text-sm font-normal text-base-400 dark:text-base-500">
									{$i18n.t('By')}
									{#if models[selectedModelIdx]?.info?.meta?.user.community}
										<a
											href="https://openwebui.com/m/{models[selectedModelIdx]?.info?.meta?.user
												.username}"
											>{models[selectedModelIdx]?.info?.meta?.user.name
												? models[selectedModelIdx]?.info?.meta?.user.name
												: `@${models[selectedModelIdx]?.info?.meta?.user.username}`}</a
										>
									{:else}
										{models[selectedModelIdx]?.info?.meta?.user.name}
									{/if}
								</div>
							{/if}
						{/if}
					</div>
				</div>
			</div>
		</div>

		<div
			class="dana-empty-composer relative text-base font-normal mx-auto @md:max-w-3xl py-3 w-full {atSelectedModel
				? 'mt-2'
				: ''}"
		>
			<!-- Soft halo, like the denser fade around the in-chat composer, so it doesn't float on a vivid background. -->
			<div
				aria-hidden="true"
				class="pointer-events-none absolute -inset-x-8 -inset-y-3 rounded-[3rem] bg-base-0/40 blur-2xl dark:bg-base-900/40"
			></div>
			<div class="relative">
				{@render composer($i18n.t('How can I help you today?'))}
			</div>
		</div>

		<div class="dana-empty-suggest mx-auto max-w-3xl mt-3 w-full" in:fade={{ duration: 200, delay: 200 }}>
			{#if !$temporary}
				<ContinueFolders />
			{/if}
			<Suggestions
				suggestionPrompts={selectedSuggestionPrompts}
				inputValue={prompt}
				{onSelect}
				hideWhenTyping
				fillOnly
				max={$mobile ? PHONE_SUGGESTION_LIMIT : null}
			/>
		</div>
	{/if}
</div>
