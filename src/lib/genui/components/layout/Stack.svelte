<script lang="ts">
	import { getContext } from 'svelte';

	import type { GenUINode, ResolvedProps } from '../../protocol/types';
	import type { GenUIRuntime } from '../../runtime';

	export let node: GenUINode;
	export let props: ResolvedProps;

	const rt = getContext<GenUIRuntime>('genui');
	const ALIGN: Record<string, string> = {
		start: 'items-start',
		center: 'items-center',
		end: 'items-end',
		stretch: 'items-stretch'
	};
</script>

<div class="flex flex-col genui-gap-{props.gap ?? 'md'} {ALIGN[props.align ?? 'stretch']}">
	{#each node.children ?? [] as child, index (child.id ?? index)}
		<svelte:component this={rt.Node} node={child} />
	{/each}
</div>
