<script lang="ts">
	import { getContext } from 'svelte';

	import type { GenUINode, ResolvedProps } from '../../protocol/types';
	import type { GenUIRuntime } from '../../runtime';

	export let node: GenUINode;
	export let props: ResolvedProps;

	const rt = getContext<GenUIRuntime>('genui');

	/**
	 * Columns follow the block's own width (container queries in genui.css). A plain number
	 * means "up to N": one column on phones, growing with the available width.
	 */
	const columns = (cols: unknown) => {
		if (cols && typeof cols === 'object') {
			const value = cols as Record<string, number>;
			const base = value.base ?? 1;
			const sm = value.sm ?? base;
			const md = value.md ?? sm;
			const lg = value.lg ?? md;
			return { base, sm, md, lg };
		}
		const n = typeof cols === 'number' ? cols : 2;
		return { base: 1, sm: Math.min(n, 2), md: Math.min(n, 3), lg: n };
	};

	$: c = columns(props.cols);
</script>

<div
	class="genui-grid genui-gap-{props.gap ?? 'md'}"
	style="--g-cols-base:{c.base};--g-cols-sm:{c.sm};--g-cols-md:{c.md};--g-cols-lg:{c.lg}"
>
	{#each node.children ?? [] as child, index (child.id ?? index)}
		<svelte:component this={rt.Node} node={child} />
	{/each}
</div>
