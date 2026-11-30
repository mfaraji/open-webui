<script lang="ts">
	import type { GenUINode, ResolvedProps } from '../../protocol/types';

	export let node: GenUINode;
	export let props: ResolvedProps;
	$: void node;

	// Generated UI headings sit below the message's own headings: level 2-4 -> h3-h5.
	$: level = Math.min(4, Math.max(2, Number(props.level ?? 3)));
	$: tag = `h${level + 1}`;
	const SIZE: Record<number, string> = { 2: 'text-lg', 3: 'text-base', 4: 'text-sm' };
</script>

<svelte:element this={tag} class="m-0 font-semibold leading-snug {SIZE[level]}" dir="auto">
	{props.text ?? ''}
</svelte:element>
