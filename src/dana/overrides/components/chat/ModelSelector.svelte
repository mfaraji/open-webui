<script lang="ts">
	import { modelPickerName } from '$dana/lib/utils/modelNames';
	import { pinnedModels, settings, user } from '$lib/stores';
	import { getContext } from 'svelte';
	import { toast } from 'svelte-sonner';
	import ModelSheet from '$dana/components/ModelSheet.svelte';
	import { modelSheetOpen, pickedModels } from '$dana/lib/stores/chatChrome';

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

	// The sheet is the picker; the top bar's model pill opens it.
	export const open = () => modelSheetOpen.set(true);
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
		await updateUserSettings(localStorage.token, { ui: { models: selectedModels } });

		toast.success($i18n.t('Default model updated'));
	};

	const pinModelHandler = async (modelId) => {
		settings.set({
			...$settings,
			pinnedModels: $pinnedModels.includes(modelId)
				? $pinnedModels.filter((id) => id !== modelId)
				: [...$pinnedModels, modelId]
		});
		await updateUserSettings(localStorage.token, { ui: { pinnedModels: $settings.pinnedModels } });
	};

	$: if (selectedModels.length > 0 && ($models ?? []).length > 0) {
		const _selectedModels = selectedModels.map((model) =>
			model.startsWith('agent:') || ($models ?? []).map((m) => m.id).includes(model) ? model : ''
		);

		if (!equal(_selectedModels, selectedModels)) {
			selectedModels = _selectedModels;
		}
	}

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

<ModelSheet
	bind:show={$modelSheetOpen}
	models={$models ?? []}
	selected={selectedModels}
	defaultModelId={$settings?.models?.[0] ?? null}
	onSelect={selectModel}
	onSetDefault={showSetDefault ? saveDefaultModel : null}
	temporary={$temporary ?? false}
	{onTemporaryChange}
/>
