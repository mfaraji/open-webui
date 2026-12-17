<script lang="ts">
	import { getContext } from 'svelte';

	import { formatValue } from '../../protocol/format';
	import type { GenUINode, ResolvedProps } from '../../protocol/types';
	import type { GenUIRuntime } from '../../runtime';
	import Icon from '../content/Icon.svelte';

	export let node: GenUINode;
	export let props: ResolvedProps;
	$: void node;

	const rt = getContext<GenUIRuntime>('genui');
	const t = rt.host.t;

	type Column = { label: string; align?: 'start' | 'center' | 'end'; format?: string; highlight?: boolean };

	$: columns = (props.columns ?? []) as Column[];
	$: rows = (Array.isArray(props.rows) ? props.rows : []) as unknown[][];
	$: sortable = props.sortable !== false;
	$: limit = typeof props.maxRows === 'number' ? props.maxRows : 50;

	// Direction comes from the table's own words, not the interface language or the surrounding
	// prose (which can be forced LTR). Column order is unchanged: `dir` mirrors it visually.
	let dir: 'ltr' | 'rtl' | 'auto' = 'auto';
	$: dir = rt.host.direction
		? rt.host.direction(
				[props.caption, ...columns.map((c) => c.label), ...rows.flat().filter((c) => typeof c === 'string')]
					.filter((v) => typeof v === 'string')
					.join(' ')
			)
		: 'auto';

	let query = '';
	$: needle = query.trim().toLocaleLowerCase(rt.host.locale());
	$: filtered = needle
		? rows.filter((row) =>
				row.some((cell, index) =>
					display(cell, columns[index] ?? { label: '' }).toLocaleLowerCase(rt.host.locale()).includes(needle)
				)
			)
		: rows;

	let sortIndex: number | null = null;
	let sortDir: 'ascending' | 'descending' = 'ascending';
	let showAll = false;

	const numeric = (value: unknown) => {
		if (typeof value === 'number') return value;
		if (typeof value === 'string' && value.trim() !== '' && !Number.isNaN(Number(value))) return Number(value);
		return null;
	};

	const compare = (a: unknown, b: unknown) => {
		if (a === b) return 0;
		if (a === null || a === undefined || a === '') return 1;
		if (b === null || b === undefined || b === '') return -1;
		const na = numeric(a);
		const nb = numeric(b);
		if (na !== null && nb !== null) return na - nb;
		return String(a).localeCompare(String(b), rt.host.locale(), { numeric: true });
	};

	$: sorted =
		sortIndex === null
			? filtered
			: [...filtered].sort((a, b) => {
					const result = compare(a[sortIndex!], b[sortIndex!]);
					return sortDir === 'ascending' ? result : -result;
				});
	$: visible = showAll ? sorted : sorted.slice(0, limit);

	const toggleSort = (index: number) => {
		if (sortIndex === index) sortDir = sortDir === 'ascending' ? 'descending' : 'ascending';
		else {
			sortIndex = index;
			sortDir = 'ascending';
		}
	};

	const ALIGN: Record<string, string> = { start: 'text-start', center: 'text-center', end: 'text-end' };
	// Headers and cells share one logical edge; a column only moves when the spec says so.
	const alignFor = (column: Column) => ALIGN[column.align ?? 'start'];

	const display = (value: unknown, column: Column) =>
		value === null || value === undefined || value === ''
			? '—'
			: column.format
				? formatValue(value, column.format, rt.host.locale())
				: typeof value === 'number'
					? formatValue(value, undefined, rt.host.locale())
					: String(value);
</script>

{#if props.search && rows.length > 0}
	<div class="mb-1.5 flex items-center gap-2">
		<input
			type="search"
			class="genui-field w-full max-w-xs"
			placeholder={t('Filter rows')}
			aria-label={t('Filter rows')}
			bind:value={query}
		/>
		{#if needle}
			<span class="text-xs genui-muted" aria-live="polite">{filtered.length} / {rows.length}</span>
		{/if}
	</div>
{/if}
<div class="genui-surface overflow-x-auto" {dir}>
	<table class="w-full border-collapse text-sm" {dir}>
		{#if props.caption}
			<caption class="px-3 pt-2 pb-1 text-start text-xs genui-muted" dir="auto">{props.caption}</caption>
		{/if}
		<thead>
			<tr style="border-bottom: 1px solid var(--g-border)">
				{#each columns as column, index}
					<th
						scope="col"
						class="px-3 {sortable ? 'py-1' : 'py-2'} font-medium align-bottom {ALIGN[column.align ?? 'start']}"
						style={column.highlight ? 'background: color-mix(in srgb, var(--g-accent) 10%, transparent)' : undefined}
						aria-sort={sortIndex === index ? sortDir : sortable ? 'none' : undefined}
					>
						{#if sortable}
							<button
								type="button"
								class="inline-flex min-h-6 min-w-6 items-center gap-1 text-start hover:underline"
								on:click={() => toggleSort(index)}
							>
								<span dir="auto">{column.label}</span>
								{#if sortIndex === index}
									<Icon name={sortDir === 'ascending' ? 'arrow-up' : 'arrow-down'} size={12} />
								{/if}
							</button>
						{:else}
							<span dir="auto">{column.label}</span>
						{/if}
					</th>
				{/each}
			</tr>
		</thead>
		<tbody>
			{#each visible as row, rowIndex (rowIndex)}
				<tr style={rowIndex < visible.length - 1 ? 'border-bottom: 1px solid var(--g-border)' : undefined}>
					{#each columns as column, index}
						{@const value = row[index]}
						<td
							class="px-3 py-2 align-top {alignFor(column)} {numeric(value) !== null || column.format
								? 'tabular-nums whitespace-nowrap'
								: ''}"
							style={column.highlight ? 'background: color-mix(in srgb, var(--g-accent) 7%, transparent); font-weight: 500' : undefined}
						>
							{#if value === true}
								<span class="genui-tone-success genui-toned inline-flex"><Icon name="check" size="sm" /></span>
								<span class="sr-only">{t('Yes')}</span>
							{:else if value === false}
								<span class="genui-tone-danger genui-toned inline-flex"><Icon name="x" size="sm" /></span>
								<span class="sr-only">{t('No')}</span>
							{:else}
								<!-- Prose wraps at a readable measure so one long description cannot take the table. -->
								<span dir="auto" class="inline-block max-w-[26rem]"><bdi>{display(value, column)}</bdi></span>
							{/if}
						</td>
					{/each}
				</tr>
			{/each}
		</tbody>
	</table>
	{#if !showAll && sorted.length > limit}
		<div class="px-3 py-2" style="border-top: 1px solid var(--g-border)">
			<button type="button" class="genui-button genui-button-ghost text-xs" on:click={() => (showAll = true)}>
				{t('Show all ({{count}})', { count: sorted.length })}
			</button>
		</div>
	{/if}
</div>
