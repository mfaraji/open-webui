<script lang="ts">
	import { danaToken } from '$dana/lib/auth';
	// The person's own assistant, in sections: identity and personality, AI model, standing
	// instructions, how approvals work, and notifications. Only what the server stores or enforces is here.
	import { getContext, onMount } from 'svelte';
	import type { Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';

	import { settings, showSettings } from '$lib/stores';
	import { updateUserSettings } from '$lib/apis/users';
	import { toast } from 'svelte-sonner';
	import { CALENDAR_SETTING, formatDay, type CalendarPref } from '$dana/lib/dates';
	import { calendarPref } from '$dana/lib/stores/calendar';
	import Spinner from '$lib/components/common/Spinner.svelte';
	import AgentPageShell from '$dana/components/agent/AgentPageShell.svelte';
	import AgentUnavailable from '$dana/components/agent/AgentUnavailable.svelte';
	import Icon from '$dana/components/ui/Icon.svelte';
	import ConnectionsSection from '$dana/components/agent/ConnectionsSection.svelte';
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
	import { disable, enable, getStatus, type PushStatus } from '$dana/lib/push';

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

	// Phone notifications on this device (the one notification preference that is per person and enforced).
	let pushStatus: PushStatus | null = null;
	let pushBusy = false;
	const refreshPush = async () => {
		try {
			pushStatus = await getStatus(danaToken());
		} catch {
			pushStatus = null;
		}
	};
	const togglePush = async () => {
		if (pushBusy || !pushStatus) return;
		pushBusy = true;
		try {
			if (pushStatus === 'on') {
				await disable(danaToken());
				pushStatus = 'off';
			} else {
				// Straight from the click so the browser allows its permission prompt.
				pushStatus = await enable(danaToken());
			}
		} catch (e) {
			error = e instanceof Error ? e.message : String(e);
		} finally {
			pushBusy = false;
		}
	};
	const PUSH_LABEL: Record<PushStatus, string> = {
		on: 'On for this device',
		off: 'Off',
		blocked: 'Blocked in the browser',
		unsupported: 'Not supported on this device',
		'ios-needs-home-screen': 'Add Dana to the Home Screen first',
		'disabled-by-server': 'Not available on this server'
	};
	$: pushCanToggle = pushStatus === 'on' || pushStatus === 'off';

	onMount(async () => {
		void refreshPush();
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

	// Dates on the assistant's pages: Gregorian (the default) or Jalali. It changes how dates are shown
	// and nothing that is stored or scheduled; it applies at once, apart from the form's Save.
	let savingCalendar = false;
	const chooseCalendar = async (choice: CalendarPref) => {
		if (choice === $calendarPref || savingCalendar) return;
		savingCalendar = true;
		const before = $settings;
		settings.set({ ...$settings, [CALENDAR_SETTING]: choice } as typeof $settings);
		try {
			await updateUserSettings(danaToken(), { ui: { [CALENDAR_SETTING]: choice } });
		} catch (e) {
			settings.set(before);
			toast.error(
				typeof e === 'string'
					? e
					: e instanceof Error
						? e.message
						: $i18n.t('Could not save the calendar')
			);
		} finally {
			savingCalendar = false;
		}
	};
	const today = new Date();

	const sectionClass = 'flex flex-col gap-3 border-t border-border py-5';
	const sectionTitle = 'text-sm font-semibold';
	const buttonClass =
		'inline-flex min-h-9 shrink-0 items-center justify-center gap-1.5 rounded-lg border border-border px-3 text-xs font-medium transition hover:bg-black/[0.035] disabled:opacity-60 dark:hover:bg-white/[0.045] pointer-coarse:min-h-11 focus-ring';
	const inputClass =
		'w-full rounded-xl border border-border bg-surface px-3 py-2 text-sm leading-6 placeholder:text-muted focus-visible:outline-2 focus-visible:outline-offset-0 focus-visible:outline-(--dana-focus) disabled:opacity-60';
</script>

<AgentPageShell title={$i18n.t('Assistant settings')}>
	{#if !loaded && !$danaAgent}
		<div class="flex justify-center py-10 text-muted" role="status">
			<Spinner className="size-5" />
		</div>
	{:else if !$danaAgent?.available}
		<AgentUnavailable />
	{:else}
		<form class="flex flex-col" on:submit|preventDefault={save}>
			<p class="px-1 pb-4 text-xs leading-5 text-muted">
				{$i18n.t('Give your agent a name and tell it how you like it to work.')}
			</p>

			<!-- Identity and personality -->
			<section class={sectionClass} aria-labelledby="settings-identity">
				<div>
					<h2 id="settings-identity" class={sectionTitle}>{$i18n.t('Identity and personality')}</h2>
				</div>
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
			</section>

			<!-- AI model -->
			<section class={sectionClass} aria-labelledby="settings-model">
				<h2 id="settings-model" class={sectionTitle}>{$i18n.t('AI model')}</h2>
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
			</section>

			<!-- Standing instructions -->
			<section class={sectionClass} aria-labelledby="settings-instructions">
				<h2 id="settings-instructions" class={sectionTitle}>{$i18n.t('Standing instructions')}</h2>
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
			</section>

			<!-- Dates -->
			<section class={sectionClass} aria-labelledby="settings-dates">
				<h2 id="settings-dates" class={sectionTitle}>{$i18n.t('Dates')}</h2>
				<fieldset class="flex flex-col gap-2" disabled={savingCalendar}>
					<legend class="pb-1 text-xs leading-5 text-muted">
						{$i18n.t(
							'The calendar used for dates on the assistant’s pages. Reminders and schedules are not affected.'
						)}
					</legend>
					{#each [{ id: 'gregorian', label: 'Gregorian' }, { id: 'persian', label: 'Jalali (Solar Hijri)' }] as choice (choice.id)}
						<label
							class="flex min-h-9 cursor-pointer items-center gap-2.5 text-sm pointer-coarse:min-h-11"
						>
							<input
								type="radio"
								name="calendar"
								class="size-4 accent-(--dana-primary)"
								checked={$calendarPref === choice.id}
								on:change={() => chooseCalendar(choice.id === 'persian' ? 'persian' : 'gregorian')}
							/>
							<span>{$i18n.t(choice.label)}</span>
							<span class="ms-auto text-xs text-muted"
								><bdi
									>{formatDay(today, lang, choice.id === 'persian' ? 'persian' : 'gregorian')}</bdi
								></span
							>
						</label>
					{/each}
				</fieldset>
			</section>

			{#if error}
				<p class="break-words pt-3 text-xs text-danger" role="alert" dir="auto">{error}</p>
			{/if}

			<div
				class="sticky bottom-0 -mx-1 flex items-center justify-end gap-3 bg-canvas/90 px-1 py-2 backdrop-blur"
			>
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

		<!-- Permissions and approvals: fixed behaviour, not a setting -->
		<section class={sectionClass} aria-labelledby="settings-approvals">
			<h2 id="settings-approvals" class={sectionTitle}>{$i18n.t('Permissions and approvals')}</h2>
			<p class="text-sm leading-6" dir="auto">
				{$i18n.t(
					'Changes to your tasks and calendar, and actions in external services from scheduled work, are shown to you first. Nothing changes until you approve it.'
				)}
			</p>
			<p class="text-xs leading-5 text-muted" dir="auto">
				{$i18n.t('This always applies and cannot be turned off.')}
			</p>
			<a
				href="/agent/attention"
				class="inline-flex min-h-8 w-fit items-center gap-1 text-xs font-medium text-content underline-offset-2 hover:underline pointer-coarse:min-h-11 focus-ring"
			>
				{$i18n.t('Review waiting approvals')}
				<Icon name="chevron-right" size={14} strokeWidth={2} directional />
			</a>
		</section>

		<ConnectionsSection {sectionClass} {sectionTitle} />

		<!-- Notification preferences -->
		<section class={sectionClass} aria-labelledby="settings-notifications">
			<h2 id="settings-notifications" class={sectionTitle}>
				{$i18n.t('Notification preferences')}
			</h2>
			<div class="flex items-center justify-between gap-3">
				<div class="min-w-0">
					<p class="text-sm font-medium">{$i18n.t('Phone notifications')}</p>
					<p class="text-xs text-muted" data-push-status={pushStatus ?? 'unknown'}>
						{pushStatus ? $i18n.t(PUSH_LABEL[pushStatus]) : $i18n.t('Checking…')}
					</p>
				</div>
				<button
					type="button"
					class={buttonClass}
					disabled={!pushCanToggle || pushBusy}
					on:click={togglePush}
				>
					{#if pushBusy}<Spinner className="size-3.5" />{/if}
					{pushStatus === 'on' ? $i18n.t('Turn off') : $i18n.t('Turn on')}
				</button>
			</div>
			<button
				type="button"
				class="inline-flex min-h-8 w-fit items-center gap-1 text-xs font-medium text-content underline-offset-2 hover:underline pointer-coarse:min-h-11 focus-ring"
				on:click={() => showSettings.set('notifications')}
			>
				{$i18n.t('More notification settings')}
				<Icon name="chevron-right" size={14} strokeWidth={2} directional />
			</button>
		</section>
	{/if}
</AgentPageShell>
