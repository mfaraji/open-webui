<script lang="ts">
	import { getContext } from 'svelte';

	import type { GenUINode, ResolvedProps } from '../../protocol/types';
	import type { GenUIRuntime } from '../../runtime';
	import Icon from '../content/Icon.svelte';

	export let node: GenUINode;
	export let props: ResolvedProps;

	const rt = getContext<GenUIRuntime>('genui');
	const t = rt.host.t;

	let track: HTMLDivElement;
	$: perView = Math.min(Math.max(1, props.perView ?? 1), 4);
	$: slides = node.children ?? [];

	// Scroll-snap does the work; buttons only nudge by one slide (no autoplay, for a11y).
	const scrollBy = (direction: 1 | -1) => {
		if (!track) return;
		const rtl = getComputedStyle(track).direction === 'rtl';
		const amount = (track.clientWidth / perView) * direction * (rtl ? -1 : 1);
		track.scrollBy({ left: amount, behavior: 'smooth' });
	};
</script>

<div class="relative" role="region" aria-roledescription="carousel" aria-label={node.a11y?.label ?? t('Carousel')}>
	<!-- Scrollable regions must be keyboard-focusable so arrow keys can scroll them. -->
	<!-- svelte-ignore a11y_no_noninteractive_tabindex -->
	<div
		bind:this={track}
		class="flex snap-x snap-mandatory gap-3 overflow-x-auto scroll-smooth pb-2"
		style="scrollbar-width: thin"
		tabindex="0"
	>
		{#each slides as child, index (child.id ?? index)}
			<div
				class="shrink-0 snap-start"
				style="width: calc((100% - {(perView - 1) * 0.75}rem) / {perView})"
				role="group"
				aria-roledescription="slide"
				aria-label={t('{{index}} of {{count}}', { index: index + 1, count: slides.length })}
			>
				<svelte:component this={rt.Node} node={child} />
			</div>
		{/each}
	</div>
	{#if slides.length > perView}
		<div class="mt-1 flex justify-end gap-1">
			<button type="button" class="genui-button !min-h-8 !px-2" aria-label={t('Previous')} on:click={() => scrollBy(-1)}>
				<Icon name="arrow-left" size="sm" className="rtl:-scale-x-100" />
			</button>
			<button type="button" class="genui-button !min-h-8 !px-2" aria-label={t('Next')} on:click={() => scrollBy(1)}>
				<Icon name="arrow-right" size="sm" className="rtl:-scale-x-100" />
			</button>
		</div>
	{/if}
</div>
