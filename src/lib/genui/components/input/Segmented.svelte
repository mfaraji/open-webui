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
	const labelId = uid('segmented');

	$: options = (props.options ?? []) as { label: string; value: string }[];
	$: current = $uiState[props.bind];
	$: selected = options.findIndex((option) => option.value === (current === undefined || current === null ? undefined : String(current)));

	let buttons: HTMLButtonElement[] = [];

	const choose = (index: number) => {
		const option = options[index];
		if (!option) return;
		const changed = option.value !== (current === undefined || current === null ? undefined : String(current));
		rt.setState(props.bind, option.value);
		if (changed && props.on?.change) rt.run(props.on.change);
	};

	const onKeydown = (event: KeyboardEvent, index: number) => {
		const rtl = getComputedStyle(event.currentTarget as Element).direction === 'rtl';
		const forward = rtl ? 'ArrowLeft' : 'ArrowRight';
		const back = rtl ? 'ArrowRight' : 'ArrowLeft';
		let next = index;
		if (event.key === forward || event.key === 'ArrowDown') next = (index + 1) % options.length;
		else if (event.key === back || event.key === 'ArrowUp') next = (index - 1 + options.length) % options.length;
		else if (event.key === 'Home') next = 0;
		else if (event.key === 'End') next = options.length - 1;
		else return;
		event.preventDefault();
		choose(next);
		buttons[next]?.focus();
	};
</script>

<div class="flex flex-col">
	{#if props.label}<span id={labelId} class="genui-label" dir="auto">{props.label}</span>{/if}
	<div
		role="radiogroup"
		aria-labelledby={props.label ? labelId : undefined}
		class="inline-flex max-w-full flex-wrap gap-1 self-start rounded-full p-1"
		style="background: var(--g-elevated)"
	>
		{#each options as option, index}
			<button
				bind:this={buttons[index]}
				type="button"
				role="radio"
				aria-checked={selected === index}
				tabindex={selected === index || (selected === -1 && index === 0) ? 0 : -1}
				class="min-h-9 rounded-full px-3.5 text-sm font-medium transition-colors"
				style={selected === index
					? 'background: var(--g-surface); color: var(--g-text); box-shadow: var(--ashpazi-shadow-sm, 0 1px 2px rgb(0 0 0 / 0.08))'
					: 'color: var(--g-muted)'}
				on:click={() => choose(index)}
				on:keydown={(event) => onKeydown(event, index)}
			>
				<span dir="auto">{option.label}</span>
			</button>
		{/each}
	</div>
</div>
