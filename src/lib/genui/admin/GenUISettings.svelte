<script lang="ts">
	// Admin > Settings > Generative UI. Host-specific glue (uses Open WebUI admin components);
	// the renderer itself lives in src/lib/genui and does not depend on this file.
	import { getContext, onMount } from 'svelte';
	import type { Readable } from 'svelte/store';
	import { toast } from 'svelte-sonner';

	import AdminSettingField from '$lib/components/admin/Settings/AdminSettingField.svelte';
	import AdminSettingRow from '$lib/components/admin/Settings/AdminSettingRow.svelte';
	import AdminSettingSection from '$lib/components/admin/Settings/AdminSettingSection.svelte';
	import Spinner from '$lib/components/common/Spinner.svelte';
	import Switch from '$lib/components/common/Switch.svelte';
	import { models } from '$lib/stores';

	import { loadPolicy } from '../adapter/openwebui';
	import {
		getGenUIInstructions,
		getGenUISettings,
		saveGenUISettings,
		type GenUISettings,
		type GenUIStatus
	} from '../adapter/api';
	import { catalog } from '../protocol/catalog';

	export let saveHandler: () => void = () => {};

	const i18n = getContext<Readable<{ t: (key: string, vars?: Record<string, unknown>) => string }>>('i18n');

	const inputClass =
		'w-full h-7 rounded-lg border border-gray-100/50 bg-gray-50/40 px-2 text-xs text-gray-700 outline-hidden transition-colors placeholder:text-gray-300 focus:border-blue-400 dark:border-white/[0.04] dark:bg-white/[0.03] dark:text-gray-300 dark:placeholder:text-gray-700 dark:focus:border-blue-500';
	const selectClass = `${inputClass} pe-6`;
	const textareaClass =
		'w-full rounded-lg border border-gray-100/50 bg-gray-50/40 px-2 py-1.5 text-xs text-gray-700 outline-hidden transition-colors placeholder:text-gray-300 focus:border-blue-400 dark:border-white/[0.04] dark:bg-white/[0.03] dark:text-gray-300 dark:placeholder:text-gray-700 dark:focus:border-blue-500';

	const CATEGORIES: { id: string; label: string }[] = [
		{ id: 'layout', label: 'Layout' },
		{ id: 'data', label: 'Data visualization' },
		{ id: 'content', label: 'Content' },
		{ id: 'input', label: 'Interaction' }
	];
	const LIMIT_FIELDS: { key: string; label: string }[] = [
		{ key: 'maxNodes', label: 'Maximum components per view' },
		{ key: 'maxDepth', label: 'Maximum nesting depth' },
		{ key: 'maxRows', label: 'Maximum table rows' },
		{ key: 'maxPoints', label: 'Maximum chart points' },
		{ key: 'maxBytes', label: 'Maximum view size (bytes)' }
	];

	let settings: GenUISettings | null = null;
	let status: GenUIStatus = {};
	let saving = false;
	let domainsText = '';
	let appServersText = '';
	let modelFilter = '';
	let instructions: { text: string; approx_tokens: number } | null = null;

	const componentNames = Object.keys(catalog.components);

	onMount(async () => {
		try {
			const response = await getGenUISettings();
			settings = response.settings;
			status = response.status ?? {};
			domainsText = settings.resources.domains.join('\n');
			appServersText = settings.app_servers.join(', ');
		} catch (error) {
			toast.error(String(error));
		}
	});

	type ModelOption = { id: string; name?: string; info?: { meta?: { hidden?: boolean } } };
	$: chatModels = (($models ?? []) as ModelOption[]).filter((model) => !model?.info?.meta?.hidden);
	$: filteredModels = chatModels.filter((model) =>
		`${model.name ?? ''} ${model.id}`.toLowerCase().includes(modelFilter.toLowerCase())
	);

	const isComponentOn = (name: string, current: GenUISettings) =>
		current.components === null || current.components.includes(name);

	const toggleComponent = (name: string) => {
		if (!settings) return;
		const enabled = settings.components ?? [...componentNames];
		settings.components = enabled.includes(name)
			? enabled.filter((item) => item !== name)
			: [...enabled, name];
		if (settings.components.length === componentNames.length) settings.components = null;
	};

	const toggleInList = (list: string[], id: string) =>
		list.includes(id) ? list.filter((item) => item !== id) : [...list, id];

	const splitList = (text: string) =>
		text
			.split(/[\s,]+/)
			.map((item) => item.trim())
			.filter(Boolean);

	const save = async () => {
		if (!settings) return;
		saving = true;
		try {
			settings.resources.domains = splitList(domainsText).map((domain) => domain.toLowerCase());
			settings.app_servers = splitList(appServersText);
			const response = await saveGenUISettings(settings);
			settings = response.settings;
			status = response.status ?? {};
			domainsText = settings.resources.domains.join('\n');
			appServersText = settings.app_servers.join(', ');
			if (status.error) toast.error(status.error);
			instructions = null;
			await loadPolicy(true);
			if (status.skipped_models?.length) {
				toast.warning(
					$i18n.t('Could not update these models: {{models}}', { models: status.skipped_models.join(', ') })
				);
			}
			toast.success($i18n.t('Settings saved successfully!'));
			saveHandler();
		} catch (error) {
			toast.error(String(error));
		}
		saving = false;
	};

	const previewInstructions = async () => {
		try {
			instructions = await getGenUIInstructions();
		} catch (error) {
			toast.error(String(error));
		}
	};
</script>

<form class="flex h-full flex-col justify-between text-sm" on:submit|preventDefault={save}>
	<h2 class="mb-4 text-sm font-medium text-gray-900 dark:text-white">{$i18n.t('Generative UI')}</h2>

	<div class="min-h-0 flex-1 overflow-y-auto scrollbar-hover pe-1.5">
		{#if settings}
			<AdminSettingSection first title={$i18n.t('General')}>
				<AdminSettingRow
					label={$i18n.t('Enable Generative UI')}
					description={$i18n.t(
						'Models may answer with interactive views (charts, tables, forms) built from safe components. Turning this off shows existing views as text.'
					)}
				>
					<Switch bind:state={settings.enabled} ariaLabel={$i18n.t('Enable Generative UI')} />
				</AdminSettingRow>
				<AdminSettingField label={$i18n.t('When to visualize')} forId="genui-mode">
					<select id="genui-mode" class={selectClass} bind:value={settings.mode}>
						<option value="auto">{$i18n.t('Automatic: the model decides when a view helps')}</option>
						<option value="on_request">{$i18n.t('Only when the user asks for a chart, table or view')}</option>
					</select>
				</AdminSettingField>
				<AdminSettingRow
					label={$i18n.t('Compact earlier views in history')}
					description={$i18n.t('Replays earlier views to the model as short text summaries to save tokens.')}
				>
					<Switch bind:state={settings.compact_history} ariaLabel={$i18n.t('Compact earlier views in history')} />
				</AdminSettingRow>
				<p class="text-[0.6875rem] text-gray-400 dark:text-gray-600">
					{#if status.filter_installed}
						{status.filter_active
							? $i18n.t('Generative UI filter is installed and active.')
							: $i18n.t('Generative UI filter is installed but inactive.')}
					{:else}
						{$i18n.t('The Generative UI filter is installed when you save with Generative UI enabled.')}
					{/if}
				</p>
			</AdminSettingSection>

			<AdminSettingSection title={$i18n.t('Models')}>
				<p class="text-[0.6875rem] text-gray-400 dark:text-gray-600">
					{$i18n.t(
						'Generative UI is on by default for the selected models. Users can switch it off per chat from the composer.'
					)}
				</p>
				<input class={inputClass} placeholder={$i18n.t('Search models')} bind:value={modelFilter} aria-label={$i18n.t('Search models')} />
				<div class="max-h-48 overflow-y-auto rounded-lg border border-gray-100/50 p-1 dark:border-white/[0.04]">
					{#each filteredModels as model (model.id)}
						<label class="flex cursor-pointer items-center gap-2 rounded px-1.5 py-1 text-xs hover:bg-gray-50 dark:hover:bg-white/[0.03]">
							<input
								type="checkbox"
								checked={settings.default_models.includes(model.id)}
								on:change={() => settings && (settings.default_models = toggleInList(settings.default_models, model.id))}
							/>
							<span class="truncate">{model.name ?? model.id}</span>
							<span class="ms-auto truncate text-gray-400" dir="ltr">{model.id}</span>
						</label>
					{:else}
						<p class="px-1.5 py-1 text-xs text-gray-400">{$i18n.t('No models found')}</p>
					{/each}
				</div>
			</AdminSettingSection>

			<AdminSettingSection title={$i18n.t('Components')}>
				{#each CATEGORIES as category}
					<div>
						<div class="mb-1 text-xs text-gray-500">{$i18n.t(category.label)}</div>
						<div class="flex flex-wrap gap-1.5">
							{#each componentNames.filter((name) => catalog.components[name].category === category.id) as name}
								<button
									type="button"
									class="rounded-full border px-2 py-0.5 text-xs transition {isComponentOn(name, settings)
										? 'border-gray-300 bg-gray-100 text-gray-800 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-100'
										: 'border-gray-100 text-gray-400 line-through dark:border-gray-800'}"
									aria-pressed={isComponentOn(name, settings)}
									title={catalog.components[name].desc}
									on:click={() => toggleComponent(name)}
								>
									{name}
								</button>
							{/each}
						</div>
					</div>
				{/each}
			</AdminSettingSection>

			<AdminSettingSection title={$i18n.t('Maximum complexity')}>
				{#each LIMIT_FIELDS as field}
					<AdminSettingRow label={$i18n.t(field.label)}>
						<input
							type="number"
							class="{inputClass} w-24 text-end"
							min="1"
							max={catalog.limits[field.key as keyof typeof catalog.limits]}
							placeholder={String(catalog.limits[field.key as keyof typeof catalog.limits])}
							value={settings.limits[field.key] ?? ''}
							on:input={(event) => {
								if (!settings) return;
								const value = Number((event.currentTarget as HTMLInputElement).value);
								settings.limits = { ...settings.limits, [field.key]: value };
								if (!value) delete settings.limits[field.key];
							}}
							aria-label={$i18n.t(field.label)}
						/>
					</AdminSettingRow>
				{/each}
			</AdminSettingSection>

			<AdminSettingSection title={$i18n.t('Interaction permissions')}>
				<AdminSettingField
					label={$i18n.t('Prompt buttons and forms')}
					description={$i18n.t('Views never run tools themselves; they can only prepare a message for the user.')}
					forId="genui-prompt"
				>
					<select id="genui-prompt" class={selectClass} bind:value={settings.actions.prompt}>
						<option value="fill">{$i18n.t('Fill the composer; the user sends')}</option>
						<option value="fill_or_send">{$i18n.t('May send after the user confirms the exact text')}</option>
						<option value="off">{$i18n.t('Disabled')}</option>
					</select>
				</AdminSettingField>
				<AdminSettingField label={$i18n.t('Links')} forId="genui-links">
					<select id="genui-links" class={selectClass} bind:value={settings.actions.link}>
						<option value="confirm">{$i18n.t('Ask before opening sites outside the allowlist')}</option>
						<option value="allowlist">{$i18n.t('Only allowlisted sites')}</option>
						<option value="allow">{$i18n.t('Any https site')}</option>
						<option value="off">{$i18n.t('Disabled')}</option>
					</select>
				</AdminSettingField>
				<AdminSettingRow label={$i18n.t('Allow forms')}>
					<Switch bind:state={settings.actions.forms} ariaLabel={$i18n.t('Allow forms')} />
				</AdminSettingRow>
				<AdminSettingRow
					label={$i18n.t('Allow tool requests')}
					description={$i18n.t('Buttons may ask the assistant to run a tool from the chat, such as refreshing data. The request goes through the normal chat, so tool permissions and approvals still apply.')}
				>
					<Switch bind:state={settings.actions.tools} ariaLabel={$i18n.t('Allow tool requests')} />
				</AdminSettingRow>
				<AdminSettingRow label={$i18n.t('Allow copy to clipboard')}>
					<Switch bind:state={settings.actions.copy} ariaLabel={$i18n.t('Allow copy to clipboard')} />
				</AdminSettingRow>
			</AdminSettingSection>

			<AdminSettingSection title={$i18n.t('External resources')}>
				<AdminSettingField label={$i18n.t('Images')} forId="genui-images">
					<select id="genui-images" class={selectClass} bind:value={settings.resources.images}>
						<option value="https">{$i18n.t('Any https image')}</option>
						<option value="allowlist">{$i18n.t('Only allowlisted sites')}</option>
						<option value="off">{$i18n.t('Disabled')}</option>
					</select>
				</AdminSettingField>
				<AdminSettingField
					label={$i18n.t('Allowlisted domains')}
					description={$i18n.t('One per line; subdomains are included.')}
					forId="genui-domains"
				>
					<textarea id="genui-domains" class={textareaClass} rows="3" dir="ltr" bind:value={domainsText}></textarea>
				</AdminSettingField>
				<AdminSettingField
					label={$i18n.t('MCP servers with their own apps')}
					description={$i18n.t('Tool connection IDs whose MCP Apps already show UI; the model will not duplicate it.')}
					forId="genui-app-servers"
				>
					<input id="genui-app-servers" class={inputClass} dir="ltr" bind:value={appServersText} />
				</AdminSettingField>
			</AdminSettingSection>

			<AdminSettingSection title={$i18n.t('Presentation model (optional)')}>
				<AdminSettingRow
					label={$i18n.t('Use a presentation model')}
					description={$i18n.t(
						'Off by default. Adds one extra model call, only when needed, for models that cannot produce valid views.'
					)}
				>
					<Switch bind:state={settings.presentation.enabled} ariaLabel={$i18n.t('Use a presentation model')} />
				</AdminSettingRow>
				{#if settings.presentation.enabled}
					<AdminSettingField label={$i18n.t('Presentation model')} forId="genui-presentation-model">
						<select id="genui-presentation-model" class={selectClass} bind:value={settings.presentation.model_id}>
							<option value="">{$i18n.t('Select a model')}</option>
							{#each chatModels as model (model.id)}
								<option value={model.id}>{model.name ?? model.id}</option>
							{/each}
						</select>
					</AdminSettingField>
					<AdminSettingField label={$i18n.t('Mode')} forId="genui-presentation-mode">
						<select id="genui-presentation-mode" class={selectClass} bind:value={settings.presentation.mode}>
							<option value="repair">{$i18n.t('Repair invalid views only')}</option>
							<option value="delegate">{$i18n.t('Create views for the models below')}</option>
						</select>
					</AdminSettingField>
					{#if settings.presentation.mode === 'delegate'}
						<div class="max-h-40 overflow-y-auto rounded-lg border border-gray-100/50 p-1 dark:border-white/[0.04]">
							{#each chatModels as model (model.id)}
								<label class="flex cursor-pointer items-center gap-2 rounded px-1.5 py-1 text-xs hover:bg-gray-50 dark:hover:bg-white/[0.03]">
									<input
										type="checkbox"
										checked={settings.presentation.delegate_models.includes(model.id)}
										on:change={() =>
											settings &&
											(settings.presentation.delegate_models = toggleInList(settings.presentation.delegate_models, model.id))}
									/>
									<span class="truncate">{model.name ?? model.id}</span>
								</label>
							{/each}
						</div>
					{/if}
				{/if}
			</AdminSettingSection>

			<AdminSettingSection title={$i18n.t('Model instructions')}>
				<button
					type="button"
					class="self-start text-xs text-gray-600 underline underline-offset-2 dark:text-gray-400"
					on:click={previewInstructions}
				>
					{$i18n.t('Preview the saved instructions')}
				</button>
				{#if instructions}
					<p class="text-[0.6875rem] text-gray-400">
						{$i18n.t('About {{count}} tokens per request', { count: instructions.approx_tokens })}
					</p>
					<pre class="max-h-72 overflow-auto whitespace-pre-wrap rounded-lg bg-gray-50 p-2 text-[0.6875rem] dark:bg-white/[0.03]" dir="ltr">{instructions.text}</pre>
				{/if}
			</AdminSettingSection>
		{:else}
			<div class="flex h-full items-center justify-center"><Spinner className="size-5" /></div>
		{/if}
	</div>

	<div class="flex justify-end pt-6 text-sm font-normal">
		<button
			class="flex h-7 shrink-0 items-center justify-center gap-1.5 rounded-lg bg-gray-900 px-2.5 text-xs font-normal text-white transition hover:bg-black disabled:opacity-60 dark:bg-gray-100 dark:text-gray-900 dark:hover:bg-white"
			type="submit"
			disabled={!settings || saving}
		>
			{#if saving}<Spinner className="size-3" />{/if}
			{$i18n.t('Save')}
		</button>
	</div>
</form>
