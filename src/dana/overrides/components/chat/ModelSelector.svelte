<script lang="ts">
	import { modelPickerName } from '$dana/lib/utils/modelNames';
	import { danaAgentName } from '$dana/lib/stores/agent';
	import { getAccessToken } from '$lib/stores/session';
	import { mobile, pinnedModels, settings, user } from '$lib/stores';
	import { getContext } from 'svelte';
	import { toast } from 'svelte-sonner';
	import Selector from '$lib/components/chat/ModelSelector/Selector.svelte';
	import ModelSheet from '$dana/components/ModelSheet.svelte';
	import { modelSheetOpen, pickedModels } from '$dana/lib/stores/chatChrome';
	import { chatPickable, experienceCapabilities } from '$dana/lib/experience';

	import { updateUserSettings } from '$lib/apis/users';

	import equal from 'fast-deep-equal';
	import { getChatContext } from '$lib/components/chat/context';
	const { models, temporary } = getChatContext();

	const i18n = getContext('i18n');

	export let selectedModels = [''];
	export let onModelSelect: (models: string[]) => void = () => {};
	export let disabled = false;
	export let multipleEnabled = true;

	export let showSetDefault = true;
	export let triggerClassName = 'text-lg';
	export let className = undefined;
	export let placement: 'top' | 'bottom' | 'auto' = 'bottom';
	export let align: 'start' | 'end' = 'start';

	export let onTemporaryChange: ((value: boolean) => void) | null = null;

	let compareModels = selectedModels.length > 1;

	let selector;

	// Phones pick from a sheet (the top bar's model pill opens it); larger screens keep the
	// composer dropdown, which also compares and pins models.
	export const open = () => ($mobile ? modelSheetOpen.set(true) : selector?.open());
	$: pickedModels.set(selectedModels.filter(Boolean));

	const selectModel = (id: string) => {
		selectedModels = [id];
		onModelSelect(selectedModels);
	};

	const saveDefaultModel = async () => {
		const hasEmptyModel = selectedModels.filter((it) => it === '');
		if (hasEmptyModel.length) {
			toast.error($i18n.t('Choose a model before saving...'));
			return;
		}
		settings.set({ ...$settings, models: selectedModels });
		await updateUserSettings(getAccessToken(), { ui: { models: selectedModels } });

		toast.success($i18n.t('Default model updated'));
	};

	const pinModelHandler = async (modelId) => {
		settings.set({
			...$settings,
			pinnedModels: $pinnedModels.includes(modelId)
				? $pinnedModels.filter((id) => id !== modelId)
				: [...$pinnedModels, modelId]
		});
		await updateUserSettings(getAccessToken(), { ui: { pinnedModels: $settings.pinnedModels } });
	};

	$: if (selectedModels.length > 0 && ($models ?? []).length > 0) {
		const _selectedModels = selectedModels.map((model) =>
			model.startsWith('agent:') || ($models ?? []).map((m) => m.id).includes(model) ? model : ''
		);

		if (!equal(_selectedModels, selectedModels)) {
			selectedModels = _selectedModels;
		}
	}

	$: pillLabel =
		selectedModels.filter(Boolean).length > 1
			? $i18n.t('{{count}} models', { count: selectedModels.filter(Boolean).length })
			: (() => {
					const model = ($models ?? []).find((m) => m.id === selectedModels[0]);
					return model ? modelPickerName(model, $i18n.language, $danaAgentName) : $i18n.t('Select a model');
				})();

	$: canCompare =
		multipleEnabled &&
		($user?.role === 'admin' || ($user?.permissions?.chat?.multiple_models ?? true));

	$: if (!canCompare && (compareModels || selectedModels.length > 1)) {
		compareModels = false;

		if (selectedModels.length > 1) {
			selectedModels = [selectedModels[0]];
			onModelSelect(selectedModels);
		}
	}

	$: if (canCompare && selectedModels.length > 1 && !compareModels) {
		compareModels = true;
	}
</script>

{#if $experienceCapabilities.modelSelection}
<ModelSheet
	bind:show={$modelSheetOpen}
	models={chatPickable($models)}
	selected={selectedModels}
	defaultModelId={$settings?.models?.[0] ?? null}
	onSelect={selectModel}
	onSetDefault={showSetDefault ? saveDefaultModel : null}
	temporary={$temporary ?? false}
	{onTemporaryChange}
/>

{#if $mobile}
	<!-- Phones: the composer's pill opens the model sheet (ChatGPT-style; the top bar stays free). -->
	<button
		type="button"
		class="dana-composer-model"
		aria-haspopup="dialog"
		on:click={() => modelSheetOpen.set(true)}
	>
		<bdi dir="auto" class="truncate">{pillLabel}</bdi>
		<svg
			viewBox="0 0 24 24"
			fill="none"
			stroke="currentColor"
			stroke-width="2"
			stroke-linecap="round"
			stroke-linejoin="round"
			aria-hidden="true"><path d="m6 9 6 6 6-6" /></svg
		>
	</button>
{:else}
	<div class="flex min-w-0 max-w-full flex-col items-start">
		<div class="flex min-w-0 max-w-full">
			<div class="min-w-0 max-w-full overflow-hidden">
				<div class="min-w-0 max-w-full">
					<Selector
						bind:this={selector}
						id="model"
						placeholder={$i18n.t('Select a model')}
						items={chatPickable($models).map((model) => ({
							value: model.id,
							label: modelPickerName(model, $i18n.language, $danaAgentName),
							model: model
						}))}
						{pinModelHandler}
						{className}
						{triggerClassName}
						{placement}
						{align}
						{showSetDefault}
						onSetDefault={saveDefaultModel}
						multipleEnabled={canCompare}
						{disabled}
						bind:compareEnabled={compareModels}
						bind:values={selectedModels}
						{onModelSelect}
					/>
				</div>
			</div>
		</div>
	</div>
{/if}
{/if}
