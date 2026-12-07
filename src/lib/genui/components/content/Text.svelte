<script lang="ts">
	import type { GenUINode, ResolvedProps } from '../../protocol/types';

	export let node: GenUINode;
	export let props: ResolvedProps;
	$: void node;

	const SIZE: Record<string, string> = {
		xs: 'text-xs',
		sm: 'text-sm',
		md: 'text-base',
		lg: 'text-lg',
		xl: 'text-2xl'
	};
	const WEIGHT: Record<string, string> = { normal: 'font-normal', medium: 'font-medium', bold: 'font-semibold' };
	const ALIGN: Record<string, string> = { start: 'text-start', center: 'text-center', end: 'text-end' };
</script>

<p
	class="m-0 whitespace-pre-line {SIZE[props.size ?? 'sm']} {WEIGHT[props.weight ?? 'normal']} {ALIGN[
		props.align ?? 'start'
	]} {props.tone ? `genui-tone-${props.tone} genui-toned` : ''}"
	dir="auto"
>
	{props.value ?? ''}
</p>
