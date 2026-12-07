<script lang="ts">
	import { getContext } from 'svelte';

	import { formatValue } from '../../protocol/format';
	import type { GenUINode, ResolvedProps } from '../../protocol/types';
	import type { GenUIRuntime } from '../../runtime';

	export let node: GenUINode;
	export let props: ResolvedProps;
	$: void node;

	const rt = getContext<GenUIRuntime>('genui');

	$: max = typeof props.max === 'number' && props.max > 0 ? props.max : 100;
	$: value = typeof props.value === 'number' ? Math.min(Math.max(props.value, 0), max) : 0;
	$: percent = (value / max) * 100;
	$: display =
		props.format
			? `${formatValue(value, props.format, rt.host.locale())}`
			: formatValue(percent / 100, 'percent', rt.host.locale());
</script>

<div class="flex flex-col gap-1.5 {props.tone ? `genui-tone-${props.tone}` : 'genui-tone-accent'}">
	{#if props.label || props.showValue !== false}
		<div class="flex items-center justify-between gap-2 text-sm">
			<span class="genui-muted" dir="auto">{props.label ?? ''}</span>
			{#if props.showValue !== false}<span class="font-medium tabular-nums"><bdi>{display}</bdi></span>{/if}
		</div>
	{/if}
	<div
		class="h-2 w-full overflow-hidden rounded-full"
		style="background: var(--g-elevated)"
		role="progressbar"
		aria-label={props.label ?? rt.host.t('Progress')}
		aria-valuenow={value}
		aria-valuemin={0}
		aria-valuemax={max}
		aria-valuetext={display}
	>
		<div
			class="h-full rounded-full transition-[width] duration-300 motion-reduce:transition-none"
			style="width: {percent}%; background: var(--g-tone)"
		></div>
	</div>
</div>
