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
	const id = uid('checkbox');

	$: checked = $uiState[props.bind] === true;

	const onChange = (event: Event) => {
		rt.setState(props.bind, (event.currentTarget as HTMLInputElement).checked);
		if (props.on?.change) rt.run(props.on.change);
	};
</script>

<label for={id} class="inline-flex min-h-9 cursor-pointer items-center gap-2 text-sm">
	<input
		{id}
		type="checkbox"
		class="size-4 shrink-0 cursor-pointer"
		style="accent-color: var(--g-accent)"
		{checked}
		on:change={onChange}
	/>
	<span dir="auto">{props.label ?? ''}</span>
</label>
