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
	const id = uid('input');

	$: numeric = props.inputType === 'number';
	$: current = $uiState[props.bind];
	$: value = current === undefined || current === null ? '' : String(current);
	$: maxlength = typeof props.maxLength === 'number' ? props.maxLength : 2000;

	const onInput = (event: Event) => {
		const raw = (event.currentTarget as HTMLInputElement | HTMLTextAreaElement).value;
		if (numeric) {
			const number = raw.trim() === '' ? null : Number(raw);
			rt.setState(props.bind, number !== null && Number.isFinite(number) ? number : null);
		} else {
			rt.setState(props.bind, raw.slice(0, maxlength));
		}
	};
</script>

<div class="flex flex-col">
	{#if props.label}<label for={id} class="genui-label" dir="auto">{props.label}</label>{/if}
	{#if props.multiline && !numeric}
		<textarea
			{id}
			class="genui-field min-h-20 resize-y"
			dir="auto"
			rows="3"
			placeholder={props.placeholder}
			{maxlength}
			{value}
			on:input={onInput}
		></textarea>
	{:else}
		<input
			{id}
			type={numeric ? 'number' : 'text'}
			inputmode={numeric ? 'decimal' : undefined}
			class="genui-field"
			dir="auto"
			placeholder={props.placeholder}
			{maxlength}
			{value}
			on:input={onInput}
		/>
	{/if}
</div>
