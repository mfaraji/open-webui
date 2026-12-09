<script lang="ts">
	/** The model picker: a bottom sheet on phones, a dialog on larger screens. */
	import { getContext } from 'svelte';
	import Sheet from '$dana/components/ui/Sheet.svelte';
	import Icon from '$dana/components/ui/Icon.svelte';
	import { modelPickerName } from '$dana/lib/utils/modelNames';
	import { danaAgentName } from '$dana/lib/stores/agent';

	const i18n: any = getContext('i18n');

	export let show = false;
	export let models: any[] = [];
	export let selected: string[] = [];
	export let defaultModelId: string | null = null;
	export let onSelect: (id: string) => void = () => {};
	export let onSetDefault: (() => void) | null = null;
	export let temporary: boolean | null = null;
	export let onTemporaryChange: ((value: boolean) => void) | null = null;

	let query = '';
	$: visible = (models ?? []).filter((model) => !model?.info?.meta?.hidden);
	$: items = visible
		.map((model) => ({
			id: model.id,
			name: modelPickerName(model, $i18n.language, $danaAgentName),
			note: [
				model.owned_by ? model.owned_by[0].toUpperCase() + model.owned_by.slice(1) : '',
				model.id === defaultModelId ? $i18n.t('Default') : ''
			]
				.filter(Boolean)
				.join('، ')
		}))
		.filter((item) => !query.trim() || item.name.toLowerCase().includes(query.trim().toLowerCase()));
	$: if (!show) query = '';

	const pick = (id: string, close: () => void) => {
		onSelect(id);
		close();
	};
</script>

<Sheet bind:show title={$i18n.t('Select a model')} let:close>
	{#if visible.length > 7}
		<label class="dana-sheet-search">
			<Icon name="search" size={18} />
			<input
				dir="auto"
				bind:value={query}
				placeholder={$i18n.t('Search')}
				aria-label={$i18n.t('Search')}
			/>
		</label>
	{/if}

	<div class="dana-sheet-list" role="listbox" aria-label={$i18n.t('Select a model')}>
		{#each items as item (item.id)}
			{@const current = selected.includes(item.id)}
			<button
				type="button"
				role="option"
				class="dana-sheet-row"
				aria-selected={current}
				aria-current={current}
				on:click={() => pick(item.id, close)}
			>
				<span class="dana-sheet-row-text">
					<bdi dir="auto" class="dana-sheet-row-title">{item.name}</bdi>
					{#if item.note}<span class="dana-sheet-row-note">{item.note}</span>{/if}
				</span>
				{#if current}<Icon name="check" size={20} />{/if}
			</button>
		{/each}
	</div>

	{#if onSetDefault && selected.length === 1 && selected[0] !== defaultModelId}
		<div class="dana-sheet-rule"></div>
		<button
			type="button"
			class="dana-sheet-row dana-sheet-row-quiet"
			on:click={() => {
				onSetDefault?.();
				close();
			}}
		>
			<span class="dana-sheet-row-title">{$i18n.t('Set as default')}</span>
		</button>
	{/if}

	{#if onTemporaryChange !== null && temporary !== null}
		<div class="dana-sheet-rule"></div>
		<div class="dana-sheet-row dana-sheet-toggle">
			<span class="dana-sheet-row-text">
				<span class="dana-sheet-row-title">{$i18n.t('Temporary Chat')}</span>
				<span class="dana-sheet-row-note">{$i18n.t('Not saved to history')}</span>
			</span>
			<button
				type="button"
				role="switch"
				class="dana-switch"
				aria-checked={temporary}
				aria-label={$i18n.t('Temporary Chat')}
				on:click={() => onTemporaryChange?.(!temporary)}
			>
				<span></span>
			</button>
		</div>
	{/if}
</Sheet>
