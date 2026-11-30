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
	const id = uid('date');

	$: type = props.mode === 'time' ? 'time' : props.mode === 'datetime' ? 'datetime-local' : 'date';
	$: current = $uiState[props.bind];
	$: value = typeof current === 'string' ? current : '';

	const onChange = (event: Event) => {
		rt.setState(props.bind, (event.currentTarget as HTMLInputElement).value);
		if (props.on?.change) rt.run(props.on.change);
	};
</script>

<div class="flex flex-col">
	{#if props.label}<label for={id} class="genui-label" dir="auto">{props.label}</label>{/if}
	<input
		{id}
		{type}
		class="genui-field"
		dir="ltr"
		{value}
		min={props.min}
		max={props.max}
		on:change={onChange}
	/>
</div>
