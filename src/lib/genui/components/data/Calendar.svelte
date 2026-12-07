<script lang="ts">
	import { getContext, tick } from 'svelte';

	import type { GenUINode, ResolvedProps } from '../../protocol/types';
	import type { GenUIRuntime } from '../../runtime';
	import Icon from '../content/Icon.svelte';

	export let node: GenUINode;
	export let props: ResolvedProps;
	$: void node;

	const rt = getContext<GenUIRuntime>('genui');
	const t = rt.host.t;
	const uiState = rt.state;

	type CalendarEvent = { date: string; title: string; time?: string; tone?: string };

	const pad = (n: number) => String(n).padStart(2, '0');
	const iso = (y: number, m: number, d: number) => `${y}-${pad(m + 1)}-${pad(d)}`;
	const today = new Date();
	const todayIso = iso(today.getFullYear(), today.getMonth(), today.getDate());

	$: locale = rt.host.locale();
	$: events = (props.events ?? []) as CalendarEvent[];
	$: byDay = events.reduce<Record<string, CalendarEvent[]>>((map, event) => {
		const day = String(event.date).slice(0, 10);
		(map[day] ??= []).push(event);
		return map;
	}, {});

	const initialMonth = () => {
		const source = (props.month as string | undefined) ?? (props.events?.[0]?.date as string | undefined);
		const match = source?.match(/^(\d{4})-(\d{2})/);
		return match ? { year: Number(match[1]), month: Number(match[2]) - 1 } : { year: today.getFullYear(), month: today.getMonth() };
	};
	let { year, month } = initialMonth();

	// Saturday for Persian/Arabic, Sunday for US English, Monday elsewhere.
	$: firstDay = /^(fa|ar)/i.test(locale) ? 6 : /^en-US$/i.test(locale) || locale === 'en' ? 0 : 1;

	const fmt = (options: Intl.DateTimeFormatOptions) => {
		try {
			return new Intl.DateTimeFormat(locale, options);
		} catch {
			return new Intl.DateTimeFormat('en-US', options);
		}
	};
	$: monthLabel = fmt({ month: 'long', year: 'numeric' }).format(new Date(year, month, 1));
	$: weekdayFmt = fmt({ weekday: 'short' });
	$: dayFmt = fmt({ day: 'numeric' });
	$: longFmt = fmt({ dateStyle: 'full' });
	// 2023-01-01 was a Sunday (day 0).
	$: weekdays = Array.from({ length: 7 }, (_, i) => weekdayFmt.format(new Date(2023, 0, 1 + ((firstDay + i) % 7))));

	$: cells = (() => {
		const lead = (new Date(year, month, 1).getDay() - firstDay + 7) % 7;
		const days = new Date(year, month + 1, 0).getDate();
		const list: (number | null)[] = [...Array(lead).fill(null), ...Array.from({ length: days }, (_, i) => i + 1)];
		while (list.length % 7) list.push(null);
		return list;
	})();

	$: bound = props.bind && typeof $uiState[props.bind] === 'string' ? ($uiState[props.bind] as string) : null;
	let localSelected: string | null = null;
	$: selected = bound ?? localSelected;
	$: selectedEvents = selected ? (byDay[selected] ?? []) : [];

	let grid: HTMLDivElement;
	let focusDay = 1;

	const shiftMonth = (delta: number) => {
		const d = new Date(year, month + delta, 1);
		year = d.getFullYear();
		month = d.getMonth();
	};

	const select = (day: number) => {
		const value = iso(year, month, day);
		localSelected = value;
		focusDay = day;
		if (props.bind) rt.setState(props.bind, value);
		if (props.on?.change) rt.run(props.on.change);
	};

	const onKeydown = async (event: KeyboardEvent, day: number) => {
		const rtl = getComputedStyle(event.currentTarget as Element).direction === 'rtl';
		const steps: Record<string, number> = {
			ArrowRight: rtl ? -1 : 1,
			ArrowLeft: rtl ? 1 : -1,
			ArrowDown: 7,
			ArrowUp: -7
		};
		if (event.key === 'Enter' || event.key === ' ') {
			event.preventDefault();
			select(day);
			return;
		}
		const step = steps[event.key];
		if (!step) return;
		event.preventDefault();
		const target = new Date(year, month, day + step);
		if (target.getMonth() !== month || target.getFullYear() !== year) {
			year = target.getFullYear();
			month = target.getMonth();
		}
		focusDay = target.getDate();
		await tick();
		grid?.querySelector<HTMLButtonElement>(`[data-day="${focusDay}"]`)?.focus();
	};
</script>

<div class="genui-surface flex flex-col gap-2 p-3">
	<div class="flex items-center justify-between gap-2">
		<button type="button" class="genui-button genui-button-ghost !min-h-8 !px-2" aria-label={t('Previous month')} on:click={() => shiftMonth(-1)}>
			<Icon name="arrow-left" size="sm" className="rtl:-scale-x-100" />
		</button>
		<div class="text-sm font-semibold" aria-live="polite">{monthLabel}</div>
		<button type="button" class="genui-button genui-button-ghost !min-h-8 !px-2" aria-label={t('Next month')} on:click={() => shiftMonth(1)}>
			<Icon name="arrow-right" size="sm" className="rtl:-scale-x-100" />
		</button>
	</div>

	<div class="grid grid-cols-7 gap-0.5 text-center" role="grid" aria-label={monthLabel} bind:this={grid}>
		<div class="contents" role="row">
			{#each weekdays as weekday}
				<div class="py-1 text-xs genui-muted" role="columnheader">{weekday}</div>
			{/each}
		</div>
		{#each Array.from({ length: cells.length / 7 }, (_, r) => cells.slice(r * 7, r * 7 + 7)) as week}
			<div class="contents" role="row">
				{#each week as day}
					{#if day === null}
						<div role="gridcell"></div>
					{:else}
						{@const dayIso = iso(year, month, day)}
						{@const dayEvents = byDay[dayIso] ?? []}
						<div role="gridcell" aria-selected={selected === dayIso}>
							<button
								type="button"
								data-day={day}
								tabindex={day === focusDay ? 0 : -1}
								class="relative flex aspect-square max-h-11 w-full flex-col items-center justify-center rounded-lg text-sm tabular-nums transition-colors"
								style="{selected === dayIso
									? 'background: var(--g-accent); color: var(--g-on-accent);'
									: dayIso === todayIso
										? 'box-shadow: inset 0 0 0 1.5px var(--g-accent);'
										: ''}"
								aria-label={`${longFmt.format(new Date(year, month, day))}${dayEvents.length ? `, ${dayEvents.length} ${t('events')}` : ''}`}
								aria-current={dayIso === todayIso ? 'date' : undefined}
								on:click={() => select(day)}
								on:keydown={(event) => onKeydown(event, day)}
							>
								<span>{dayFmt.format(new Date(year, month, day))}</span>
								{#if dayEvents.length}
									<span class="absolute bottom-1 flex gap-0.5" aria-hidden="true">
										{#each dayEvents.slice(0, 3) as event}
											<span
												class="size-1 rounded-full genui-tone-{event.tone ?? 'accent'}"
												style="background: {selected === dayIso ? 'var(--g-on-accent)' : 'var(--g-tone)'}"
											></span>
										{/each}
									</span>
								{/if}
							</button>
						</div>
					{/if}
				{/each}
			</div>
		{/each}
	</div>

	{#if selected}
		<div class="flex flex-col gap-1 pt-2" style="border-top: 1px solid var(--g-border)" aria-live="polite">
			<div class="text-xs font-medium genui-muted">{longFmt.format(new Date(`${selected}T00:00:00`))}</div>
			{#if selectedEvents.length}
				{#each selectedEvents as event}
					<div class="flex items-center gap-2 text-sm genui-tone-{event.tone ?? 'accent'}">
						<span class="size-2 shrink-0 rounded-full" style="background: var(--g-tone)"></span>
						{#if event.time}<span class="tabular-nums genui-muted"><bdi>{event.time}</bdi></span>{/if}
						<span dir="auto">{event.title}</span>
					</div>
				{/each}
			{:else}
				<div class="text-sm genui-muted">{t('No events')}</div>
			{/if}
		</div>
	{/if}
</div>
