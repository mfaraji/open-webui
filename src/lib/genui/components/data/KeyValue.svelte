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
		<!-- dt/dd must be direct children of the grouping div for valid definition-list semantics. -->
		<div class="min-w-0 rounded-lg px-3 py-2" style="background: var(--g-elevated)">
			<dt class="flex min-w-0 items-center gap-1.5 text-xs genui-muted">
				{#if item.icon}<Icon name={item.icon} size="sm" className="shrink-0" />{/if}
				<span dir="auto">{item.label}</span>
			</dt>
			<dd class="text-sm font-medium" dir="auto"><bdi>{item.value}</bdi></dd>
		</div>
	{/each}
</dl>
