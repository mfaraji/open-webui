<script lang="ts">
	import type { GenUINode, ResolvedProps } from '../../protocol/types';
	import Icon from './Icon.svelte';

	export let node: GenUINode;
	export let props: ResolvedProps;
	$: void node;
</script>

<span
	class="genui-tone-{props.tone ?? 'neutral'} inline-flex max-w-full items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-medium"
	style="background: color-mix(in srgb, var(--g-tone) 14%, transparent); color: var(--g-tone)"
>
	{#if props.icon}<Icon name={props.icon} size={14} />{/if}
	<span class="truncate" dir="auto">{props.text ?? ''}</span>
</span>
