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
		stretch: 'items-stretch',
		baseline: 'items-baseline'
	};
	// Content-sized controls keep their width; data and containers share the row's space.
	const FIXED = new Set(['button', 'badge', 'icon', 'link', 'checkbox', 'segmented', 'divider']);

	const JUSTIFY: Record<string, string> = {
		start: 'justify-start',
		center: 'justify-center',
		end: 'justify-end',
		between: 'justify-between',
		around: 'justify-around'
	};
</script>

<!-- Logical flex direction follows the document direction, so rows mirror under RTL. -->
<div
	class="flex flex-row genui-gap-{props.gap ?? 'md'} {ALIGN[props.align ?? 'center']} {JUSTIFY[
		props.justify ?? 'start'
	]} {props.wrap === false ? 'flex-nowrap overflow-x-auto' : 'flex-wrap'}"
>
	{#each node.children ?? [] as child, index (child.id ?? index)}
		<div class={FIXED.has(child.type) ? 'shrink-0' : 'min-w-0 flex-[1_1_11rem]'}>
			<svelte:component this={rt.Node} node={child} />
		</div>
	{/each}
</div>
