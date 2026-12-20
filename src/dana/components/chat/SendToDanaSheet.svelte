<script lang="ts">
	import { danaToken } from '$dana/lib/auth';
	// "Send to Dana": hands a reply, or the whole conversation, to Dana. The server makes a linked
	// Dana chat and runs Dana there; the source chat keeps its model. "Continue with Dana" does the
	// same and then opens the linked chat. Mounted once (DanaHandoffHost) and opened through
	// `sendToDanaRequest`. Optionally, the outcome is also reported in one of the agent's channels.
	import { getContext, tick } from 'svelte';
	import type { Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';
	import { goto } from '$app/navigation';
	import { toast } from 'svelte-sonner';

	import { chatId as openChatId, mobile } from '$lib/stores';
	import Spinner from '$lib/components/common/Spinner.svelte';
	import Sheet from '$dana/components/ui/Sheet.svelte';
	import Icon from '$dana/components/ui/Icon.svelte';
	import {
		createDelegation,
		draftHandoffSummary,
		type DelegationMode,
		type HandoffSummary
	} from '$dana/lib/apis/dana';
	import {
		SUMMARY_FIELDS,
		formFromSummary,
		reviewByDefault,
		summaryFromForm,
		type SummaryForm
	} from '$dana/lib/chat/handoffSummary';
	import { scopeLabel } from '$dana/lib/chat/danaContext';
	import { scopeFiles, scopeMessages, type HistoryLike } from '$dana/lib/chat/handoff';
	import { danaAgent, displayAgentName } from '$dana/lib/stores/agent';
	import { activeChannels, danaChannels, loadChannels } from '$dana/lib/stores/channels';
	import { sendToDanaRequest, upsertDelegation } from '$dana/lib/stores/delegations';
	import { getActiveLocale } from '$dana/lib/i18n/locale';
	import { localizeDigits } from '$dana/lib/utils/digits';

	/** The open chat's history, to work out which files are in scope. */
	export let history: HistoryLike | null | undefined = null;

	const i18n = getContext<Writable<i18nType>>('i18n');

	let show = false;
	let instruction = '';
	let error = '';
	let busy: DelegationMode | null = null;
	let field: HTMLTextAreaElement;
	/** The channel to report in; '' keeps the work in its own linked chat only. */
	let channelId = '';
	// The review step: Dana drafts a summary of what is handed over, the person reads and edits it, then sends.
	// Skippable; when the draft cannot be written, the step says so and the handoff goes as it is.
	let reviewFirst = false;
	let step: 'compose' | 'review' = 'compose';
	let drafting = false;
	let summaryForm: SummaryForm = formFromSummary(null);
	let draftFailed = '';
	let pendingMode: DelegationMode = 'send';

	$: channels = activeChannels($danaChannels);

	$: request = $sendToDanaRequest;
	let shown: typeof request = null;
	$: if (request !== shown) {
		shown = request;
		if (request) open();
		else show = false;
	}

	const open = () => {
		instruction = '';
		error = '';
		busy = null;
		channelId = '';
		reviewFirst = request ? reviewByDefault(request.scope) : false;
		step = 'compose';
		drafting = false;
		draftFailed = '';
		summaryForm = formFromSummary(null);
		show = true;
		void loadChannels();
		void tick().then(() => {
			if (!$mobile) field?.focus({ preventScroll: true });
		});
	};

	// The chat changed under an open sheet: drop it rather than send to the wrong chat.
	$: if (request && $openChatId !== request.chatId) sendToDanaRequest.set(null);

	$: lang = $i18n ? getActiveLocale() : 'en-US';
	$: tr = (key: string, options?: Record<string, unknown>) => $i18n.t(key, options) as string;
	// The person's own name for the agent ("Dana" until they pick one).
	$: name = displayAgentName($danaAgent, (key) => $i18n.t(key) as string);
	$: messages = request ? scopeMessages(history, request.messageId, request.scope) : [];
	$: files = request ? scopeFiles(history, request.messageId, request.scope) : [];
	$: chip = request
		? scopeLabel(request.scope, messages.length, tr, (value) => localizeDigits(value, lang))
		: '';

	// Labels say what is passed and where you end up: one reply is sent ("Send to Dana", you stay
	// here); the conversation continues in Dana (its linked chat opens).
	$: conversation = request?.scope === 'conversation';
	$: primaryMode = (conversation ? 'continue' : 'send') as DelegationMode;
	$: title = conversation ? tr('Continue in {{name}}', { name }) : tr('Send to {{name}}', { name });

	const SUGGESTIONS = ['Turn the follow-ups into tasks', 'Find time on my calendar for this'];

	const send = async (mode: DelegationMode, summary: HandoffSummary | null) => {
		const target = request;
		if (!target || busy) return;
		const text = instruction.trim();
		if (!text) {
			error = tr('Tell {{name}} what to do', { name });
			field?.focus();
			return;
		}
		busy = mode;
		error = '';
		try {
			const delegation = await createDelegation(danaToken(), {
				source_chat_id: target.chatId,
				source_message_id: target.messageId,
				scope: target.scope,
				mode,
				instruction: text,
				channel_id: channelId || null,
				summary
			});
			sendToDanaRequest.set(null);
			if (mode === 'continue' && delegation.dana_chat_id) {
				await goto(`/c/${delegation.dana_chat_id}`);
			} else {
				upsertDelegation(delegation);
				toast.success(tr('Sent to {{name}}', { name }));
			}
		} catch (e) {
			error = e instanceof Error ? e.message : String(e);
		} finally {
			busy = null;
		}
	};

	/** From the first step: with a review, draft the summary and show it; without, send. */
	const submit = async (mode: DelegationMode) => {
		const target = request;
		if (!target || busy || drafting) return;
		if (!instruction.trim()) return send(mode, null);
		if (!reviewFirst) return send(mode, null);
		pendingMode = mode;
		drafting = true;
		error = '';
		draftFailed = '';
		try {
			const draft = await draftHandoffSummary(danaToken(), {
				source_chat_id: target.chatId,
				source_message_id: target.messageId,
				scope: target.scope
			});
			summaryForm = formFromSummary(draft.summary);
		} catch (e) {
			// Nothing is sent until the person confirms: the step says the summary is missing.
			summaryForm = formFromSummary(null);
			draftFailed = e instanceof Error ? e.message : String(e);
		} finally {
			drafting = false;
			step = 'review';
		}
	};

	const confirm = () => send(pendingMode, draftFailed ? null : summaryFromForm(summaryForm));

	const onKeydown = (event: KeyboardEvent) => {
		if (event.key === 'Enter' && (event.metaKey || event.ctrlKey) && !event.isComposing) {
			event.preventDefault();
			void submit(primaryMode);
		}
	};

	const fill = (text: string) => {
		instruction = text;
		error = '';
		field?.focus();
	};
</script>

<Sheet bind:show {title} label={title} on:close={() => sendToDanaRequest.set(null)}>
	{#if step === 'review'}
		<div class="flex flex-col gap-3 px-3 pb-1" data-handoff-review>
			<p class="text-sm font-medium">{tr('Review what {{name}} will receive', { name })}</p>
			{#if draftFailed}
				<p
					class="rounded-lg border border-border bg-elevated px-3 py-2 text-xs leading-5"
					role="status"
					dir="auto"
					data-summary-failed
				>
					{tr(
						'The summary could not be written ({{reason}}), so this will be sent as it is, with the conversation itself.',
						{ reason: draftFailed }
					)}
				</p>
			{:else}
				<p class="text-xs leading-5 text-muted">
					{tr(
						'{{name}} wrote this from the conversation. Change anything that is wrong or leave out what you do not want passed on. The conversation itself goes with it.',
						{ name }
					)}
				</p>
				{#each SUMMARY_FIELDS as field (field.key)}
					<label class="flex flex-col gap-1">
						<span class="text-xs font-medium">{tr(field.label)}</span>
						<textarea
							class="w-full resize-y rounded-xl border border-border bg-surface px-3 py-2 text-sm leading-6 focus-visible:outline-2 focus-visible:outline-offset-0 focus-visible:outline-(--dana-focus)"
							dir="auto"
							rows={field.list ? 3 : 2}
							maxlength="2000"
							disabled={!!busy}
							bind:value={summaryForm[field.key]}
						></textarea>
						{#if field.list}<span class="text-xs text-muted">{tr('One per line')}</span>{/if}
					</label>
				{/each}
			{/if}
			{#if error}
				<p class="text-xs text-danger break-words" role="alert" dir="auto">{error}</p>
			{/if}
			<div class="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
				<button
					type="button"
					class="inline-flex min-h-10 items-center justify-center gap-1.5 rounded-xl border border-border px-4 py-2 text-sm font-medium transition hover:bg-elevated focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--dana-focus) disabled:opacity-50 pointer-coarse:min-h-11"
					disabled={!!busy}
					on:click={() => (step = 'compose')}>{tr('Back')}</button
				>
				{#if !draftFailed}
					<button
						type="button"
						class="inline-flex min-h-10 items-center justify-center gap-1.5 rounded-xl border border-border px-4 py-2 text-sm font-medium transition hover:bg-elevated focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--dana-focus) disabled:opacity-50 pointer-coarse:min-h-11"
						disabled={!!busy}
						on:click={() => send(pendingMode, null)}>{tr('Skip the summary')}</button
					>
				{/if}
				<button
					type="button"
					class="inline-flex min-h-10 items-center justify-center gap-1.5 rounded-xl bg-primary px-4 py-2 text-sm font-medium text-(--dana-on-primary) transition hover:bg-primary-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--dana-focus) disabled:opacity-50 pointer-coarse:min-h-11"
					disabled={!!busy}
					on:click={confirm}
				>
					{#if busy}<Spinner className="size-4" />{/if}
					{pendingMode === 'continue'
						? tr('Send and open {{name}}', { name })
						: tr('Send to {{name}}', { name })}
				</button>
			</div>
		</div>
	{:else}
		<form
			class="flex flex-col gap-3 px-3 pb-1"
			on:submit|preventDefault={() => submit(primaryMode)}
		>
			<div
				class="flex flex-wrap items-center gap-1.5"
				role="group"
				aria-labelledby="send-to-dana-scope"
			>
				<span id="send-to-dana-scope" class="text-xs text-muted"
					>{tr('What {{name}} will receive', { name })}:</span
				>
				<span
					class="inline-flex max-w-full items-center gap-1 rounded-full border border-border bg-elevated px-2.5 py-1 text-xs"
				>
					<Icon name="doc" size={14} />
					{chip}
				</span>
				{#each files as file (file.id)}
					<span
						class="inline-flex max-w-full items-center gap-1 rounded-full border border-border bg-elevated px-2.5 py-1 text-xs"
					>
						<Icon name="paperclip" size={14} />
						<bdi dir="auto" class="truncate">{file.name}</bdi>
					</span>
				{/each}
			</div>

			<label class="flex flex-col gap-1.5">
				<span class="text-sm font-medium">{tr('What should {{name}} do with this?', { name })}</span
				>
				<textarea
					bind:this={field}
					bind:value={instruction}
					dir="auto"
					rows="3"
					class="w-full resize-y rounded-xl border border-border bg-surface px-3 py-2 text-sm leading-6 focus-visible:outline-2 focus-visible:outline-offset-0 focus-visible:outline-(--dana-focus)"
					disabled={!!busy}
					aria-invalid={!!error}
					aria-describedby={error ? 'send-to-dana-error' : undefined}
					data-autofocus={$mobile ? undefined : ''}
					on:keydown={onKeydown}
				></textarea>
			</label>

			<div class="flex flex-wrap gap-1.5">
				{#each SUGGESTIONS as suggestion}
					<button
						type="button"
						class="rounded-full border border-border px-3 py-1.5 text-xs transition hover:bg-elevated focus-visible:outline-2 focus-visible:outline-(--dana-focus) disabled:opacity-50 pointer-coarse:min-h-10"
						disabled={!!busy}
						on:click={() => fill(tr(suggestion))}>{tr(suggestion)}</button
					>
				{/each}
			</div>

			{#if channels.length}
				<label class="flex flex-col gap-1.5">
					<span class="text-sm font-medium">{tr('Report in a channel')}</span>
					<select
						id="send-to-dana-channel"
						bind:value={channelId}
						dir="auto"
						class="w-full rounded-xl border border-border bg-surface px-3 py-2 text-sm pointer-coarse:min-h-11 focus-visible:outline-2 focus-visible:outline-offset-0 focus-visible:outline-(--dana-focus)"
						disabled={!!busy}
					>
						<option value="">{tr('No channel')}</option>
						{#each channels as channel (channel.id)}
							<option value={channel.id}># {channel.name}</option>
						{/each}
					</select>
				</label>
			{/if}

			<label class="flex cursor-pointer items-start gap-2.5 text-sm pointer-coarse:min-h-11">
				<input
					type="checkbox"
					class="mt-1 size-4 accent-(--dana-primary)"
					bind:checked={reviewFirst}
					disabled={!!busy || drafting}
				/>
				<span>
					{tr('Review a summary first')}
					<span class="block text-xs text-muted"
						>{tr(
							'{{name}} writes a short summary of what is being handed over, and you can edit it before it is sent.',
							{ name }
						)}</span
					>
				</span>
			</label>

			{#if error}
				<p id="send-to-dana-error" class="text-xs text-danger break-words" role="alert" dir="auto">
					{error}
				</p>
			{/if}

			<div class="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
				<button
					type="button"
					class="inline-flex min-h-10 items-center justify-center gap-1.5 rounded-xl border border-border px-4 py-2 text-sm font-medium transition hover:bg-elevated focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--dana-focus) disabled:opacity-50 pointer-coarse:min-h-11"
					disabled={!!busy || drafting}
					on:click={() => submit(conversation ? 'send' : 'continue')}
				>
					{#if (busy && busy !== primaryMode) || (drafting && pendingMode !== primaryMode)}<Spinner
							className="size-4"
						/>{/if}
					{conversation
						? tr('Send without opening {{name}}', { name })
						: tr('Send and open {{name}}', { name })}
				</button>
				<button
					type="submit"
					class="inline-flex min-h-10 items-center justify-center gap-1.5 rounded-xl bg-primary px-4 py-2 text-sm font-medium text-(--dana-on-primary) transition hover:bg-primary-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--dana-focus) disabled:opacity-50 pointer-coarse:min-h-11"
					disabled={!!busy}
				>
					{#if busy === primaryMode || (drafting && pendingMode === primaryMode)}<Spinner
							className="size-4"
						/>{/if}
					{title}
				</button>
			</div>
		</form>
	{/if}
</Sheet>
