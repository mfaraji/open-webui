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
	import { createDelegation, type DelegationMode } from '$dana/lib/apis/dana';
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

	const submit = async (mode: DelegationMode) => {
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
				channel_id: channelId || null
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

<Sheet
	bind:show
	{title}
	label={title}
	on:close={() => sendToDanaRequest.set(null)}
>
	<form class="flex flex-col gap-3 px-3 pb-1" on:submit|preventDefault={() => submit(primaryMode)}>
		<div class="flex flex-wrap items-center gap-1.5" role="group" aria-labelledby="send-to-dana-scope">
			<span id="send-to-dana-scope" class="text-xs text-muted">{tr('What {{name}} will receive', { name })}:</span>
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
			<span class="text-sm font-medium">{tr('What should {{name}} do with this?', { name })}</span>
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

		{#if error}
			<p id="send-to-dana-error" class="text-xs text-danger break-words" role="alert" dir="auto">
				{error}
			</p>
		{/if}

		<div class="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
			<button
				type="button"
				class="inline-flex min-h-10 items-center justify-center gap-1.5 rounded-xl border border-border px-4 py-2 text-sm font-medium transition hover:bg-elevated focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--dana-focus) disabled:opacity-50 pointer-coarse:min-h-11"
				disabled={!!busy}
				on:click={() => submit(conversation ? 'send' : 'continue')}
			>
				{#if busy && busy !== primaryMode}<Spinner className="size-4" />{/if}
				{conversation
					? tr('Send without opening {{name}}', { name })
					: tr('Send and open {{name}}', { name })}
			</button>
			<button
				type="submit"
				class="inline-flex min-h-10 items-center justify-center gap-1.5 rounded-xl bg-primary px-4 py-2 text-sm font-medium text-(--dana-on-primary) transition hover:bg-primary-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--dana-focus) disabled:opacity-50 pointer-coarse:min-h-11"
				disabled={!!busy}
			>
				{#if busy === primaryMode}<Spinner className="size-4" />{/if}
				{title}
			</button>
		</div>
	</form>
</Sheet>
