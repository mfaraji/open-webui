<script lang="ts">
	import { getContext } from 'svelte';

	import type { GenUINode, ResolvedProps } from '../../protocol/types';
	import type { GenUIRuntime } from '../../runtime';
	import { uid } from './uid';

	export let node: GenUINode;
	export let props: ResolvedProps;
	$: void node;

	const rt = getContext<GenUIRuntime>('genui');
	const uiState = rt.state;
	const id = uid('select');

	$: options = (props.options ?? []) as { label: string; value: string }[];
	$: current = $uiState[props.bind];
	$: value = current === undefined || current === null ? '' : String(current);
	$: hasValue = options.some((option) => option.value === value);

	const onChange = (event: Event) => {
		rt.setState(props.bind, (event.currentTarget as HTMLSelectElement).value);
		if (props.on?.change) rt.run(props.on.change);
	};
</script>

<div class="flex flex-col">
	{#if props.label}<label for={id} class="genui-label" dir="auto">{props.label}</label>{/if}
	<select {id} class="genui-field cursor-pointer" value={hasValue ? value : ''} on:change={onChange}>
		{#if !hasValue}
			<option value="" disabled selected>{props.placeholder ?? rt.host.t('Select…')}</option>
		{/if}
		{#each options as option}
			<option value={option.value}>{option.label}</option>
		{/each}
	</select>
</div>
