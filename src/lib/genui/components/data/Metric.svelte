<script lang="ts">
	import { getContext } from 'svelte';

	import { formatValue, showsUnit } from '../../protocol/format';
	import type { GenUINode, ResolvedProps } from '../../protocol/types';
	import type { GenUIRuntime } from '../../runtime';
	import Icon from '../content/Icon.svelte';

	export let node: GenUINode;
	export let props: ResolvedProps;
	$: void node;

	const rt = getContext<GenUIRuntime>('genui');

	$: locale = rt.host.locale();
	$: value = formatValue(props.value, props.format, locale, props.unit);
	$: unit = props.unit && showsUnit(props.format) ? props.unit : '';
	$: trend = props.trend as 'up' | 'down' | 'flat' | undefined;
	$: sentiment =
		props.sentiment ?? (trend === 'up' ? 'positive' : trend === 'down' ? 'negative' : 'neutral');
	$: deltaTone = sentiment === 'positive' ? 'success' : sentiment === 'negative' ? 'danger' : 'muted';
	$: trendIcon = trend === 'up' ? 'trend-up' : trend === 'down' ? 'trend-down' : trend === 'flat' ? 'minus' : undefined;
</script>

<div class="flex min-w-0 flex-col gap-1 {props.tone ? `genui-tone-${props.tone}` : ''}">
	<div class="flex items-center gap-1.5 text-sm genui-muted">
		{#if props.icon}<Icon name={props.icon} size="sm" tone={props.tone} />{/if}
		<span class="truncate" dir="auto">{props.label}</span>
	</div>
	<div class="flex flex-wrap items-baseline gap-x-1.5">
		<span
			class="text-2xl font-semibold leading-tight tabular-nums {props.tone ? 'genui-toned' : ''}"
			dir="auto"
		>
			<bdi>{value}</bdi>
		</span>
		{#if unit}<span class="text-sm genui-muted" dir="auto">{unit}</span>{/if}
	</div>
	{#if props.delta}
		<div class="flex items-center gap-1 text-xs font-medium genui-tone-{deltaTone} genui-toned">
			{#if trendIcon}<Icon name={trendIcon} size="sm" />{/if}
			<span dir="auto"><bdi>{props.delta}</bdi></span>
		</div>
	{/if}
	{#if props.caption}
		<div class="text-xs genui-muted" dir="auto">{props.caption}</div>
	{/if}
</div>
