<script lang="ts">
	import type { GenUINode, ResolvedProps } from '../../protocol/types';
	import Icon from '../content/Icon.svelte';

	export let node: GenUINode;
	export let props: ResolvedProps;
	$: void node;

	$: cols = Math.min(Math.max(Number(props.cols) || 1, 1), 3);
	$: items = (props.items ?? []) as { label: string; value: string | number; icon?: string }[];
</script>

<dl
	class="genui-grid genui-gap-sm"
	style="--g-cols-base:1;--g-cols-sm:{Math.min(cols, 2)};--g-cols-md:{cols};--g-cols-lg:{cols}"
>
	{#each items as item, index (index)}
		<div class="flex min-w-0 items-start gap-2 rounded-lg px-3 py-2" style="background: var(--g-elevated)">
			{#if item.icon}<Icon name={item.icon} size="sm" className="mt-0.5 genui-muted" />{/if}
			<div class="min-w-0">
				<dt class="text-xs genui-muted" dir="auto">{item.label}</dt>
				<dd class="text-sm font-medium" dir="auto"><bdi>{item.value}</bdi></dd>
			</div>
		</div>
	{/each}
</dl>
