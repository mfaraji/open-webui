<script lang="ts">
	import { getContext } from 'svelte';

	import { formatValue, showsUnit } from '../../protocol/format';
	import type { GenUINode, ResolvedProps } from '../../protocol/types';
	import type { GenUIRuntime } from '../../runtime';

	export let node: GenUINode;
	export let props: ResolvedProps;
	$: void node;

	const rt = getContext<GenUIRuntime>('genui');

	const R = 40;
	const CX = 50;
	const CY = 50;

	$: min = typeof props.min === 'number' ? props.min : 0;
	$: max = typeof props.max === 'number' && props.max > min ? props.max : min + 100;
	$: value = typeof props.value === 'number' ? Math.min(Math.max(props.value, min), max) : min;
	$: fraction = (value - min) / (max - min);

	const point = (f: number) => {
		const angle = Math.PI * (1 - f);
		return [CX + R * Math.cos(angle), CY - R * Math.sin(angle)];
	};
	const arc = (from: number, to: number) => {
		const [x1, y1] = point(from);
		const [x2, y2] = point(to);
		return `M${x1.toFixed(2)} ${y1.toFixed(2)}A${R} ${R} 0 0 1 ${x2.toFixed(2)} ${y2.toFixed(2)}`;
	};

	// Threshold segments: each threshold's tone applies up to its value.
	$: segments = (() => {
		const list = ((props.thresholds ?? []) as { value: number; tone: string }[])
			.filter((t) => typeof t.value === 'number')
			.sort((a, b) => a.value - b.value);
		let start = 0;
		const out: { from: number; to: number; tone: string }[] = [];
		for (const t of list) {
			const end = Math.min(Math.max((t.value - min) / (max - min), 0), 1);
			if (end > start) out.push({ from: start, to: end, tone: t.tone });
			start = Math.max(start, end);
		}
		if (list.length && start < 1) out.push({ from: start, to: 1, tone: list[list.length - 1].tone });
		return out;
	})();

	$: activeTone =
		segments.find((s) => fraction >= s.from && fraction <= s.to)?.tone ?? 'accent';
	$: display = formatValue(value, props.format, rt.host.locale(), props.unit);
	$: unit = props.unit && showsUnit(props.format) ? props.unit : '';
</script>

<div class="flex flex-col items-center genui-tone-{activeTone}">
	<svg
		viewBox="0 0 100 58"
		class="w-full max-w-56"
		role="meter"
		aria-label={props.label ?? rt.host.t('Gauge')}
		aria-valuenow={value}
		aria-valuemin={min}
		aria-valuemax={max}
		aria-valuetext={`${display}${unit ? ` ${unit}` : ''}`}
	>
		<path d={arc(0, 1)} fill="none" stroke="var(--g-elevated)" stroke-width="8" stroke-linecap="round" />
		{#each segments as segment}
			<path
				d={arc(segment.from, segment.to)}
				fill="none"
				class="genui-tone-{segment.tone}"
				stroke="var(--g-tone)"
				stroke-opacity="0.25"
				stroke-width="8"
			/>
		{/each}
		{#if fraction > 0.001}
			<path d={arc(0, fraction)} fill="none" stroke="var(--g-tone)" stroke-width="8" stroke-linecap="round" />
		{/if}
	</svg>
	<div class="-mt-6 flex items-baseline gap-1" dir="ltr">
		<span class="text-xl font-semibold tabular-nums genui-toned">{display}</span>
		{#if unit}<span class="text-sm genui-muted" dir="auto">{unit}</span>{/if}
	</div>
	{#if props.label}<div class="text-sm genui-muted" dir="auto">{props.label}</div>{/if}
</div>
