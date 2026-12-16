<script lang="ts">
	import { getContext } from 'svelte';
	import { get, type Readable } from 'svelte/store';

	import { formatValue, showsUnit } from '../../protocol/format';
	import { knownSources, verifiedSource } from '../../protocol/sources';
	import type { GenUINode, ResolvedProps } from '../../protocol/types';
	import type { GenUIRuntime } from '../../runtime';
	import Icon from '../content/Icon.svelte';

	export let node: GenUINode;
	export let props: ResolvedProps;
	$: void node;

	const rt = getContext<GenUIRuntime>('genui');
	// The message's citations (ContentRenderer); a figure links only to a page this response researched.
	const citations = getContext<Readable<unknown[]> | undefined>('citations');

	$: locale = rt.host.locale();
	$: value = formatValue(props.value, props.format, locale, props.unit);
	$: unit = props.unit && showsUnit(props.format) ? props.unit : '';
	$: trend = props.trend as 'up' | 'down' | 'flat' | undefined;
	$: sentiment =
		props.sentiment ?? (trend === 'up' ? 'positive' : trend === 'down' ? 'negative' : 'neutral');
	$: deltaTone = sentiment === 'positive' ? 'success' : sentiment === 'negative' ? 'danger' : 'muted';
	$: source = props.source
		? verifiedSource(props.source, knownSources(rt.tools, citations ? get(citations) : []))
		: null;
	$: trendIcon = trend === 'up' ? 'trend-up' : trend === 'down' ? 'trend-down' : trend === 'flat' ? 'minus' : undefined;
</script>

<div class="flex min-w-0 flex-col gap-1 {props.tone ? `genui-tone-${props.tone}` : ''}">
	<div class="flex items-center gap-1.5 text-sm genui-muted">
		{#if props.icon}<Icon name={props.icon} size="sm" tone={props.tone} />{/if}
		<span class="truncate" dir="auto">{props.label}</span>
	</div>
	<!-- Value, qualifier and unit read as one phrase ("کمتر از ۸۵ دلار"): the unit never wraps away. -->
	<div class="leading-tight" dir="auto">
		<bdi class="text-2xl font-semibold tabular-nums {props.tone ? 'genui-toned' : ''}">{value}</bdi
		>{#if unit}&nbsp;<bdi class="text-sm genui-muted">{unit}</bdi>{/if}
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
	{#if source}
		<a
			class="genui-source"
			href={source.url}
			target="_blank"
			rel="noopener noreferrer"
			title={source.url}
			aria-label={rt.host.t('Source: {{host}}', { host: source.host })}
			><Icon name="external" size={12} /><bdi dir="ltr">{source.host}</bdi></a
		>
	{/if}
</div>
