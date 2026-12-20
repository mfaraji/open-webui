<script lang="ts">
	import { danaToken } from '$dana/lib/auth';
	// Admin: which models a person may pick as the base of their own Dana agent.
	import { getContext, onMount } from 'svelte';
	import type { Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';
	import { toast } from 'svelte-sonner';

	import { WEBUI_NAME } from '$lib/stores';
	import PageTitle from '$lib/components/common/PageTitle.svelte';
	import Spinner from '$lib/components/common/Spinner.svelte';
	import Icon from '$dana/components/ui/Icon.svelte';
	import {
		getAgentAdminConfig,
		setAgentAdminConfig,
		type AgentAdminConfig
	} from '$dana/lib/apis/dana';
	import { sameSelection, selectableIds } from '$dana/lib/agentAdmin';

	const i18n = getContext<Writable<i18nType>>('i18n');

	let config: AgentAdminConfig | null = null;
	let selected = new Set<string>();
	let loading = true;
	let loadError = '';
	let saving = false;
	let saved = false;
	let error = '';
	let savedTimer: ReturnType<typeof setTimeout>;

	const fill = (next: AgentAdminConfig) => {
		config = next;
		selected = new Set(selectableIds(next.candidates, next.allowed_models));
	};

	const load = async () => {
		loading = true;
		loadError = '';
		try {
			fill(await getAgentAdminConfig(danaToken()));
		} catch (e) {
			loadError = e instanceof Error ? e.message : String(e);
		} finally {
			loading = false;
		}
	};
	onMount(load);

	$: dirty =
		!!config &&
		!sameSelection([...selected], selectableIds(config.candidates, config.allowed_models));
	$: defaultName = (() => {
		const id = config?.default_base_model_id;
		return id ? (config?.candidates.find((item) => item.id === id)?.name ?? id) : '';
	})();

	const toggle = (id: string) => {
		const next = new Set(selected);
		if (next.has(id)) next.delete(id);
		else next.add(id);
		selected = next;
		saved = false;
	};

	const save = async () => {
		if (!config || saving || !dirty) return;
		saving = true;
		saved = false;
		error = '';
		try {
			const ids = config.candidates.filter((item) => selected.has(item.id)).map((item) => item.id);
			fill(await setAgentAdminConfig(danaToken(), { allowed_models: ids }));
			saved = true;
			clearTimeout(savedTimer);
			savedTimer = setTimeout(() => (saved = false), 2500);
		} catch (e) {
			error = e instanceof Error ? e.message : String(e);
			toast.error(error);
		} finally {
			saving = false;
		}
	};
</script>

<PageTitle title={`${$i18n.t('Agent models')} / ${$WEBUI_NAME}`} />

<div class="mx-auto w-full max-w-2xl px-3 pb-8 md:px-4">
	<h2 class="px-1 pb-1 text-base font-medium">{$i18n.t('Agent models')}</h2>
	<p class="px-1 pb-3 text-xs leading-5 text-muted">
		{$i18n.t('Choose which models people can use as the base of their own agent.')}
	</p>

	<div
		class="mb-4 flex items-start gap-2 rounded-xl border border-border bg-elevated px-3 py-2.5 text-xs leading-5"
		role="note"
	>
		<span class="mt-0.5 shrink-0 text-warning"><Icon name="alert" size={16} /></span>
		<p>
			{$i18n.t(
				'The agent acts on its own with tools, so it needs a model with reliable tool use and native function calling. Models without it are listed but cannot be chosen.'
			)}
		</p>
	</div>

	{#if loading}
		<div class="flex justify-center py-10 text-muted" role="status"><Spinner className="size-5" /></div>
	{:else if loadError}
		<div class="rounded-2xl border border-border bg-surface px-4 py-5 text-sm" role="alert">
			<p class="text-danger">{$i18n.t('Could not load the agent settings.')}</p>
			<p class="mt-0.5 break-words text-xs text-muted" dir="auto">{loadError}</p>
			<button
				type="button"
				class="mt-3 rounded-lg border border-border px-3 py-1.5 text-xs font-medium transition hover:bg-elevated pointer-coarse:min-h-11"
				on:click={load}>{$i18n.t('Retry')}</button
			>
		</div>
	{:else if config}
		<form class="space-y-4" on:submit|preventDefault={save}>
			{#if config.candidates.length}
				<fieldset class="min-w-0">
					<legend class="sr-only">{$i18n.t('Agent models')}</legend>
					<ul
						class="divide-y divide-border overflow-hidden rounded-2xl border border-border bg-surface"
					>
						{#each config.candidates as item (item.id)}
							<li>
								<label
									class="flex items-start gap-3 px-3 py-2.5 pointer-coarse:min-h-12 {item.compatible
										? 'cursor-pointer hover:bg-elevated'
										: 'cursor-not-allowed opacity-60'}"
								>
									<input
										type="checkbox"
										class="mt-1 size-4 shrink-0 accent-(--dana-primary)"
										checked={selected.has(item.id)}
										disabled={!item.compatible || saving}
										on:change={() => toggle(item.id)}
									/>
									<span class="flex min-w-0 flex-col gap-0.5">
										<span class="flex flex-wrap items-center gap-x-2 gap-y-0.5">
											<bdi dir="auto" class="truncate text-sm font-medium">{item.name}</bdi>
											{#if config.default_base_model_id === item.id}
												<span
													class="rounded-full border border-border bg-elevated px-2 py-px text-[0.6875rem] text-muted"
													>{$i18n.t('Default')}</span
												>
											{/if}
										</span>
										<bdi dir="ltr" class="truncate text-xs text-muted">{item.id}</bdi>
										{#if !item.compatible}
											<span class="text-xs text-warning">
												{$i18n.t('No native function calling, so the agent cannot use it.')}
											</span>
										{/if}
									</span>
								</label>
							</li>
						{/each}
					</ul>
				</fieldset>
			{:else}
				<p class="rounded-2xl border border-dashed border-border px-4 py-6 text-center text-xs text-muted">
					{$i18n.t('No models available.')}
				</p>
			{/if}

			{#if defaultName}
				<p class="px-1 text-xs text-muted">
					{$i18n.t('People who do not choose a model get')}
					<bdi dir="auto" class="font-medium text-content">{defaultName}</bdi>.
				</p>
			{/if}

			{#if error}
				<p class="break-words text-xs text-danger" role="alert" dir="auto">{error}</p>
			{/if}

			<div class="flex items-center justify-end gap-3">
				<span class="text-xs text-muted" role="status">
					{#if saved}
						<span class="inline-flex items-center gap-1 text-(--dana-success)">
							<Icon name="check" size={14} strokeWidth={2.2} />
							{$i18n.t('Saved')}
						</span>
					{/if}
				</span>
				<button
					type="submit"
					class="inline-flex min-h-10 items-center justify-center gap-1.5 rounded-xl bg-primary px-5 py-2 text-sm font-medium text-(--dana-on-primary) transition hover:bg-primary-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--dana-focus) disabled:opacity-50 pointer-coarse:min-h-11"
					disabled={saving || !dirty}
				>
					{#if saving}<Spinner className="size-4" />{/if}
					{$i18n.t('Save')}
				</button>
			</div>
		</form>
	{/if}
</div>
