<script lang="ts">
	import type { Chart as ChartInstance, ChartDataset, ChartType, TooltipItem } from 'chart.js';
	import { getContext, onDestroy, onMount, tick } from 'svelte';

	import { formatValue } from '../../protocol/format';
	import type { GenUINode, ResolvedProps } from '../../protocol/types';
	import type { GenUIRuntime } from '../../runtime';
	import Icon from '../content/Icon.svelte';

	export let node: GenUINode;
	export let props: ResolvedProps;
	$: void node;

	const rt = getContext<GenUIRuntime>('genui');
	const t = rt.host.t;

	type Series = { name?: string; data: (number | null | [number | null, number | null])[]; tone?: string };

	const HEIGHTS: Record<string, number> = { sm: 180, md: 260, lg: 360 };
	const PALETTE = ['--g-accent', '--g-info', '--g-warning', '--g-success', '--g-danger', '--g-violet', '--g-muted'];
	const TONE_VAR: Record<string, string> = {
		neutral: '--g-text',
		muted: '--g-muted',
		accent: '--g-accent',
		info: '--g-info',
		success: '--g-success',
		warning: '--g-warning',
		danger: '--g-danger'
	};

	let container: HTMLDivElement;
	let canvas: HTMLCanvasElement;
	let chart: ChartInstance | null = null;
	let ChartJS: typeof ChartInstance | null = null;
	let loadFailed = false;
	let showTable = false;
	let mounted = false;
	let observer: MutationObserver | null = null;

	$: kind = props.kind as string;
	$: labels = (Array.isArray(props.labels) ? props.labels : []) as string[];
	// A series whose data failed validation or binding (e.g. an invalid $expr) arrives without
	// data; render it as empty rather than failing the whole view.
	$: series = ((props.series ?? []) as Series[]).map((s) => (Array.isArray(s?.data) ? s : { ...s, data: [] }));
	$: height = HEIGHTS[props.height ?? 'md'] ?? 260;
	$: radial = kind === 'pie' || kind === 'doughnut';
	$: locale = rt.host.locale();
	$: fmt = (value: unknown) =>
		`${formatValue(value, props.format, locale, props.unit)}${props.unit && !['currency', 'percent', 'duration'].includes(props.format) ? ` ${props.unit}` : ''}`;

	$: summary = (() => {
		const parts = series.slice(0, 4).map((s) => {
			const values = s.data.filter((v): v is number => typeof v === 'number');
			if (!values.length) return s.name ?? '';
			const min = Math.min(...values);
			const max = Math.max(...values);
			return `${s.name ? `${s.name}: ` : ''}${values.length} ${t('values')}, ${t('min')} ${fmt(min)}, ${t('max')} ${fmt(max)}`;
		});
		return [props.title, `${kind} ${t('chart')}`, ...parts].filter(Boolean).join('. ');
	})();

	const cssVar = (name: string) => {
		const root = (container?.closest('.genui-root') as HTMLElement) ?? document.documentElement;
		return getComputedStyle(root).getPropertyValue(name).trim() || '#888';
	};

	// Canvas colour parsing does not reliably support color-mix(); convert hex tokens to rgba.
	const withAlpha = (color: string, alpha: number) => {
		const hex = color.replace('#', '');
		const full = hex.length === 3 ? hex.split('').map((c) => c + c).join('') : hex;
		if (!/^[0-9a-f]{6}$/i.test(full)) return color;
		const [r, g, b] = [0, 2, 4].map((i) => parseInt(full.slice(i, i + 2), 16));
		return `rgba(${r}, ${g}, ${b}, ${alpha})`;
	};

	const build = () => {
		if (!ChartJS || !canvas) return;
		chart?.destroy();
		chart = null;

		const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
		const muted = cssVar('--g-muted');
		const border = cssVar('--g-border');
		const palette = PALETTE.map(cssVar);
		const colorFor = (s: Series, index: number) =>
			s.tone && TONE_VAR[s.tone] ? cssVar(TONE_VAR[s.tone]) : palette[index % palette.length];

		let datasets: ChartDataset[];
		if (radial) {
			const s = series[0] ?? { data: [] };
			datasets = [
				{
					label: s.name ?? '',
					data: s.data.map((v) => (typeof v === 'number' ? v : null)),
					backgroundColor: s.data.map((_, i) => palette[i % palette.length]),
					borderColor: cssVar('--g-surface'),
					borderWidth: 2
				}
			];
		} else {
			datasets = series.map((s, index) => {
				const color = colorFor(s, index);
				const data =
					kind === 'scatter'
						? s.data
								.filter((p): p is [number | null, number | null] => Array.isArray(p))
								.map(([x, y]) => ({ x, y }))
						: s.data.map((v) => (Array.isArray(v) ? v[1] : v));
				return {
					label: s.name ?? '',
					data,
					borderColor: color,
					backgroundColor: kind === 'area' ? withAlpha(color, 0.18) : kind === 'line' ? color : withAlpha(color, 0.85),
					fill: kind === 'area' ? (props.stacked ? 'stack' : 'origin') : false,
					tension: 0.3,
					pointRadius: kind === 'scatter' ? 4 : s.data.length > 40 ? 0 : 2.5,
					spanGaps: true,
					borderWidth: kind === 'bar' ? 0 : 2,
					borderRadius: kind === 'bar' ? 4 : 0
				};
			});
		}

		const axis = (title?: string) => ({
			stacked: !!props.stacked,
			grid: { color: border },
			ticks: { color: muted },
			title: title ? { display: true, text: title, color: muted } : undefined
		});
		const valueAxis = {
			...axis(props.yLabel),
			ticks: { color: muted, callback: (value: unknown) => formatValue(value, props.format, locale, props.unit) }
		};
		const categoryAxis = axis(props.xLabel);

		chart = new ChartJS(canvas, {
			type: (kind === 'area' ? 'line' : kind) as ChartType,
			data: { labels: kind === 'scatter' ? undefined : labels, datasets },
			options: {
				responsive: true,
				maintainAspectRatio: false,
				animation: reduced ? false : { duration: 300 },
				indexAxis: kind === 'bar' && props.horizontal ? 'y' : 'x',
				plugins: {
					legend: {
						display: props.legend ?? (radial || series.length > 1),
						labels: { color: muted, boxWidth: 12 }
					},
					tooltip: {
						callbacks: {
							label: (ctx: TooltipItem<ChartType>) => {
								const raw = ctx.raw;
								const point = raw && typeof raw === 'object' ? (raw as { x?: unknown; y?: unknown }) : null;
								const value =
									kind === 'scatter' && point
										? `(${formatValue(point.x, undefined, locale)}, ${fmt(point.y)})`
										: fmt(raw);
								const name = radial ? ctx.label : ctx.dataset.label;
								return name ? `${name}: ${value}` : value;
							}
						}
					}
				},
				scales: radial
					? {}
					: kind === 'bar' && props.horizontal
						? { x: valueAxis, y: categoryAxis }
						: kind === 'scatter'
							? { x: { ...axis(props.xLabel), type: 'linear' }, y: valueAxis }
							: { x: categoryAxis, y: valueAxis }
			}
		});
	};

	onMount(async () => {
		mounted = true;
		try {
			ChartJS = (await import('chart.js/auto')).default;
		} catch (error) {
			console.error('Chart.js failed to load', error);
			loadFailed = true;
			showTable = true;
			return;
		}
		await tick();
		build();
		observer = new MutationObserver(() => build());
		observer.observe(document.documentElement, { attributes: true, attributeFilter: ['class', 'data-theme'] });
	});

	// Re-create when the resolved props change (e.g. a bound state value).
	$: if (mounted && ChartJS && props && !showTable) tick().then(build);

	onDestroy(() => {
		observer?.disconnect();
		chart?.destroy();
		chart = null;
	});

	$: tableRows = (() => {
		if (kind === 'scatter') {
			return series.flatMap((s) =>
				s.data.filter(Array.isArray).map((p) => [s.name ?? '', ...(p as unknown[]).map((v) => formatValue(v, undefined, locale))])
			);
		}
		const count = Math.max(labels.length, ...series.map((s) => s.data.length), 0);
		return Array.from({ length: count }, (_, i) => [
			labels[i] ?? String(i + 1),
			...series.map((s) => fmt(Array.isArray(s.data[i]) ? (s.data[i] as (number | null)[])[1] : s.data[i]))
		]);
	})();
	$: tableHeader =
		kind === 'scatter'
			? [t('Series'), props.xLabel ?? 'x', props.yLabel ?? 'y']
			: [props.xLabel ?? '', ...series.map((s, i) => s.name ?? `${t('Series')} ${i + 1}`)];
</script>

<div class="flex flex-col gap-2" bind:this={container}>
	{#if props.title}
		<div class="text-sm font-medium" dir="auto">{props.title}</div>
	{/if}
	{#if !showTable}
		<div class="relative w-full" style="height: {height}px" dir="ltr" role="img" aria-label={summary}>
			<canvas bind:this={canvas} aria-hidden="true"></canvas>
		</div>
	{:else}
		<div class="genui-surface max-h-80 overflow-auto">
			<table class="w-full text-sm">
				<caption class="sr-only">{summary}</caption>
				<thead>
					<tr style="border-bottom: 1px solid var(--g-border)">
						{#each tableHeader as header}<th scope="col" class="px-3 py-1.5 text-start font-medium" dir="auto">{header}</th>{/each}
					</tr>
				</thead>
				<tbody>
					{#each tableRows as row}
						<tr>
							{#each row as cell, index}
								{#if index === 0}
									<th scope="row" class="px-3 py-1 text-start font-normal genui-muted" dir="auto">{cell}</th>
								{:else}
									<td class="px-3 py-1 text-end tabular-nums" dir="ltr">{cell}</td>
								{/if}
							{/each}
						</tr>
					{/each}
				</tbody>
			</table>
		</div>
	{/if}
	{#if !loadFailed}
		<div class="flex justify-end">
			<button
				type="button"
				class="genui-button genui-button-ghost !min-h-7 !px-2 !py-0.5 text-xs"
				aria-pressed={showTable}
				on:click={async () => {
					showTable = !showTable;
					if (!showTable) {
						await tick();
						build();
					}
				}}
			>
				<Icon name={showTable ? 'chart' : 'list'} size="sm" />
				{showTable ? t('View as chart') : t('View as table')}
			</button>
		</div>
	{/if}
</div>
