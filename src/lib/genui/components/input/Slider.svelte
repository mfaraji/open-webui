<script lang="ts">
	import { getContext } from 'svelte';

	import { formatValue, showsUnit } from '../../protocol/format';
	import type { GenUINode, ResolvedProps } from '../../protocol/types';
	import type { GenUIRuntime } from '../../runtime';
	import { uid } from './uid';

	export let node: GenUINode;
	export let props: ResolvedProps;
	$: void node;

	const rt = getContext<GenUIRuntime>('genui');
	const uiState = rt.state;
	const id = uid('slider');

	$: min = typeof props.min === 'number' ? props.min : 0;
	$: max = typeof props.max === 'number' && props.max > min ? props.max : Math.max(min + 1, 100);
	$: step = typeof props.step === 'number' && props.step > 0 ? props.step : 1;
	$: raw = Number($uiState[props.bind]);
	$: value = Number.isFinite(raw) ? Math.min(max, Math.max(min, raw)) : min;
	$: display = `${formatValue(value, props.format, rt.host.locale(), props.unit)}${
		props.unit && showsUnit(props.format) ? ` ${props.unit}` : ''
	}`;

	const onInput = (event: Event) => rt.setState(props.bind, Number((event.currentTarget as HTMLInputElement).value));
	const onChange = () => {
		if (props.on?.change) rt.run(props.on.change);
	};
</script>

<div class="flex flex-col gap-1">
	<div class="flex items-baseline justify-between gap-2">
		{#if props.label}<label for={id} class="genui-label !mb-0" dir="auto">{props.label}</label>{/if}
		<output for={id} class="text-sm font-medium tabular-nums">{display}</output>
	</div>
	<input
		{id}
		type="range"
		class="h-9 w-full cursor-pointer"
		style="accent-color: var(--g-accent)"
		{min}
		{max}
		{step}
		{value}
		aria-valuetext={display}
		on:input={onInput}
		on:change={onChange}
	/>
</div>
