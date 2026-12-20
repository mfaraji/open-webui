<script lang="ts">
	import { danaToken } from '$dana/lib/auth';
	// The person's own agent: its name, model, personality and standing instructions.
	import { getContext, onMount } from 'svelte';
	import type { Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';

	import { WEBUI_NAME, mobile, showSidebar } from '$lib/stores';
	import PageTitle from '$lib/components/common/PageTitle.svelte';
	import Spinner from '$lib/components/common/Spinner.svelte';
	import SidebarIcon from '$lib/components/icons/Sidebar.svelte';
	import Icon from '$dana/components/ui/Icon.svelte';
	import { updateDanaAgent } from '$dana/lib/apis/dana';
	import {
		DEFAULT_LIMITS,
		buildAgentUpdate,
		defaultModelName,
		formFromAgent,
		isDirty,
		modelUnavailable,
		overLimit,
		type AgentForm
	} from '$dana/lib/agentSettings';
	import { getActiveLocale } from '$dana/lib/i18n/locale';
	import { danaAgent, displayAgentName, loadDanaAgent } from '$dana/lib/stores/agent';
	import { localizeDigits } from '$dana/lib/utils/digits';

	const i18n = getContext<Writable<i18nType>>('i18n');

	let loaded = false;
	let form: AgentForm = formFromAgent(null);
	// The agent the form was last filled from; a reload does not overwrite unsaved edits.
	let filledFrom: typeof $danaAgent = null;
	let saving = false;
	let saved = false;
	let error = '';
	let savedTimer: ReturnType<typeof setTimeout>;

	$: lang = $i18n ? getActiveLocale() : 'en-US';
	$: count = (value: number) => localizeDigits(value, lang);
	$: defaultName = displayAgentName(null, (key) => $i18n.t(key) as string);
	$: limits = $danaAgent?.limits ?? DEFAULT_LIMITS;
	$: dirty = isDirty(form, $danaAgent);
	$: tooLong =
		overLimit(form.name.trim(), limits.name) ||
		overLimit(form.personality.trim(), limits.personality) ||
		overLimit(form.instructions.trim(), limits.instructions);
	$: unavailable = modelUnavailable($danaAgent);

	// Fill the form from the agent the first time, and again after a save or when nothing is edited.
	$: if ($danaAgent && $danaAgent !== filledFrom) {
		const untouched = !filledFrom || !isDirty(form, filledFrom);
		filledFrom = $danaAgent;
		if (untouched) form = formFromAgent($danaAgent);
	}

	$: models = (() => {
		const list = $danaAgent?.models ?? [];
		// A model that was chosen earlier but is no longer on the list stays selectable so the
		// select shows what is stored; the note below says it is not being used.
		return form.baseModelId && !list.some((model) => model.id === form.baseModelId)
			? [...list, { id: form.baseModelId, name: form.baseModelId }]
			: list;
	})();
	$: selectedModelId = form.baseModelId || $danaAgent?.default_base_model_id || '';
	$: defaultModel = defaultModelName($danaAgent);

	onMount(async () => {
		await loadDanaAgent(danaToken());
		loaded = true;
	});

	const save = async () => {
		if (saving || !dirty || tooLong) return;
		saving = true;
		saved = false;
		error = '';
		try {
			const next = await updateDanaAgent(danaToken(), buildAgentUpdate(form, $danaAgent));
			filledFrom = next;
			danaAgent.set(next);
			form = formFromAgent(next);
			saved = true;
			clearTimeout(savedTimer);
			savedTimer = setTimeout(() => (saved = false), 2500);
		} catch (e) {
			error = e instanceof Error ? e.message : String(e);
		} finally {
			saving = false;
		}
	};

	const inputClass =
		'w-full rounded-xl border border-border bg-surface px-3 py-2 text-sm leading-6 placeholder:text-muted focus-visible:outline-2 focus-visible:outline-offset-0 focus-visible:outline-(--dana-focus) disabled:opacity-60';
</script>

<PageTitle title={`${$i18n.t('Agent settings')} / ${$WEBUI_NAME}`} />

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
		<h1 class="px-1 text-sm font-medium">{$i18n.t('Agent settings')}</h1>
	</nav>

	<div class="min-h-0 flex-1 overflow-y-auto overscroll-contain px-3 pb-8 md:px-4">
		<div class="mx-auto w-full max-w-2xl">
			{#if !loaded && !$danaAgent}
				<div class="flex justify-center py-10 text-muted" role="status">
					<Spinner className="size-5" />
				</div>
			{:else if !$danaAgent?.available}
				<div class="flex flex-col items-center gap-2 px-4 py-12 text-center">
					<span class="text-muted"><Icon name="alert" size={32} strokeWidth={1.5} /></span>
					<p class="text-sm font-medium">{$i18n.t('Your agent is not available')}</p>
					<p class="max-w-xs text-xs text-muted">
						{$i18n.t('It has not been set up for your account yet. Ask an administrator.')}
					</p>
				</div>
			{:else}
				<form class="space-y-5" on:submit|preventDefault={save}>
					<p class="px-1 text-xs leading-5 text-muted">
						{$i18n.t('Give your agent a name and tell it how you like it to work.')}
					</p>

					<div class="flex flex-col gap-1.5">
						<div class="flex items-baseline justify-between gap-2">
							<label for="agent-name" class="text-sm font-medium">{$i18n.t('Name')}</label>
							<span
								class="text-xs {overLimit(form.name.trim(), limits.name)
									? 'text-danger'
									: 'text-muted'}"
								aria-live="polite"
							>
								<bdi>{count(form.name.length)} / {count(limits.name)}</bdi>
							</span>
						</div>
						<input
							id="agent-name"
							type="text"
							class={inputClass}
							dir="auto"
							maxlength={limits.name}
							placeholder={defaultName}
							autocomplete="off"
							disabled={saving}
							bind:value={form.name}
						/>
					</div>

					<div class="flex flex-col gap-1.5">
						<label for="agent-model" class="text-sm font-medium">{$i18n.t('Model')}</label>
						<select
							id="agent-model"
							class={inputClass}
							disabled={saving}
							aria-describedby={unavailable ? 'agent-model-note' : 'agent-model-id'}
							bind:value={form.baseModelId}
						>
							<option value="">
								{defaultModel
									? $i18n.t('Default ({{model}})', { model: defaultModel })
									: $i18n.t('Default')}
							</option>
							{#each models as model (model.id)}
								<option value={model.id}>{model.name}</option>
							{/each}
						</select>
						{#if selectedModelId}
							<p id="agent-model-id" class="text-xs text-muted">
								<bdi dir="ltr" class="select-all">{selectedModelId}</bdi>
							</p>
						{/if}
						{#if unavailable}
							<p
								id="agent-model-note"
								class="rounded-lg border border-border bg-elevated px-3 py-2 text-xs leading-5 text-warning"
								role="note"
							>
								{$i18n.t('This model is no longer available; using the default.')}
							</p>
						{/if}
					</div>

					<div class="flex flex-col gap-1.5">
						<div class="flex items-baseline justify-between gap-2">
							<label for="agent-personality" class="text-sm font-medium"
								>{$i18n.t('Personality')}</label
							>
							<span
								class="text-xs {overLimit(form.personality.trim(), limits.personality)
									? 'text-danger'
									: 'text-muted'}"
								aria-live="polite"
							>
								<bdi>{count(form.personality.length)} / {count(limits.personality)}</bdi>
							</span>
						</div>
						<textarea
							id="agent-personality"
							class="{inputClass} min-h-28 resize-y"
							dir="auto"
							rows="4"
							disabled={saving}
							placeholder={$i18n.t('How it should sound: tone, style, how formal.')}
							bind:value={form.personality}
						></textarea>
					</div>

					<div class="flex flex-col gap-1.5">
						<div class="flex items-baseline justify-between gap-2">
							<label for="agent-instructions" class="text-sm font-medium"
								>{$i18n.t('Instructions')}</label
							>
							<span
								class="text-xs {overLimit(form.instructions.trim(), limits.instructions)
									? 'text-danger'
									: 'text-muted'}"
								aria-live="polite"
							>
								<bdi>{count(form.instructions.length)} / {count(limits.instructions)}</bdi>
							</span>
						</div>
						<textarea
							id="agent-instructions"
							class="{inputClass} min-h-40 resize-y"
							dir="auto"
							rows="7"
							disabled={saving}
							placeholder={$i18n.t('Standing rules it should always follow.')}
							bind:value={form.instructions}
						></textarea>
					</div>

					{#if error}
						<p class="break-words text-xs text-danger" role="alert" dir="auto">{error}</p>
					{/if}

					<div class="sticky bottom-0 -mx-1 flex items-center justify-end gap-3 bg-canvas/90 px-1 py-2 backdrop-blur">
						<span class="text-xs text-muted" role="status">
							{#if saving}
								{$i18n.t('Saving…')}
							{:else if saved}
								<span class="inline-flex items-center gap-1 text-(--dana-success)">
									<Icon name="check" size={14} strokeWidth={2.2} />
									{$i18n.t('Saved')}
								</span>
							{/if}
						</span>
						<button
							type="submit"
							class="inline-flex min-h-10 items-center justify-center gap-1.5 rounded-xl bg-primary px-5 py-2 text-sm font-medium text-(--dana-on-primary) transition hover:bg-primary-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--dana-focus) disabled:opacity-50 pointer-coarse:min-h-11"
							disabled={saving || !dirty || tooLong}
						>
							{#if saving}<Spinner className="size-4" />{/if}
							{$i18n.t('Save')}
						</button>
					</div>
				</form>
			{/if}
		</div>
	</div>
</div>
