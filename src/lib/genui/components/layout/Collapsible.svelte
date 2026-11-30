<script lang="ts">
	import { getContext } from 'svelte';

	import type { GenUINode, ResolvedProps } from '../../protocol/types';
	import type { GenUIRuntime } from '../../runtime';
	import Icon from '../content/Icon.svelte';

	export let node: GenUINode;
	export let props: ResolvedProps;

	const rt = getContext<GenUIRuntime>('genui');
	let open = props.open === true;
</script>

<!-- Native <details> keeps keyboard and screen-reader behaviour for free. -->
<details class="genui-surface group" bind:open>
	<summary
		class="flex cursor-pointer list-none items-center justify-between gap-2 px-4 py-3 text-sm font-medium [&::-webkit-details-marker]:hidden"
	>
		<span dir="auto">{props.title}</span>
		<Icon name="arrow-down" size="sm" className="transition-transform group-open:rotate-180" />
	</summary>
	{#if open}
		<div class="flex flex-col gap-3 px-4 pb-4">
			{#each node.children ?? [] as child, index (child.id ?? index)}
				<svelte:component this={rt.Node} node={child} />
			{/each}
		</div>
	{/if}
</details>
