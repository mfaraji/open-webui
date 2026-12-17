<script lang="ts">
	import { getContext } from 'svelte';

	import type { GenUINode, ResolvedProps } from '../../protocol/types';
	import type { GenUIRuntime } from '../../runtime';
	import Icon from '../content/Icon.svelte';

	export let node: GenUINode;
	export let props: ResolvedProps;
	$: void node;

	const rt = getContext<GenUIRuntime>('genui');
	const t = rt.host.t;

	type Cause = { title: string; detail: string; sign?: string; image?: string; alt?: string };

	$: items = (props.items ?? []) as Cause[];
	// One direction for the whole list, from its own words: Persian rows keep the picture on the
	// right and the text beside it, English rows mirror that.
	let dir: 'ltr' | 'rtl' | 'auto' = 'auto';
	$: dir = rt.host.direction ? rt.host.direction(items.map((item) => `${item.title} ${item.detail}`).join(' ')) : 'auto';
	$: digits = new Intl.NumberFormat(dir === 'rtl' ? 'fa-IR' : 'en-US');

	// A picture that fails to load is dropped and its text takes the full row.
	let broken: Record<number, boolean> = {};
	const showImage = (item: Cause, index: number) => !!item.image && !broken[index] && rt.imageAllowed(item.image);
</script>

<ol class="genui-causes m-0 flex list-none flex-col p-0" {dir}>
	{#each items as item, index (index)}
		<li class="genui-cause flex items-start gap-3 py-3" data-genui-cause={index + 1}>
			{#if item.image && showImage(item, index)}
				<img
					src={item.image}
					alt={item.alt || item.title}
					loading="lazy"
					decoding="async"
					referrerpolicy="no-referrer"
					class="genui-cause-image shrink-0 rounded-xl object-cover"
					style="background: var(--g-elevated)"
					on:error={() => (broken = { ...broken, [index]: true })}
				/>
			{/if}
			<div class="min-w-0 flex-1 text-start">
				<div class="genui-cause-title">
					<span class="tabular-nums">{digits.format(index + 1)}.</span>
					<bdi>{item.title}</bdi>
				</div>
				<div class="genui-cause-detail mt-1">{item.detail}</div>
				{#if item.sign}
					<!-- Divs, not paragraphs: upstream app.css makes `li p` inline. The sign follows the content's
					     language, so it carries an icon instead of a UI-language label. -->
					<div class="genui-cause-sign mt-1.5 flex items-start gap-1.5">
						<Icon name="search" size={15} label={t('Telltale sign')} className="mt-1 genui-toned genui-tone-accent" />
						<span class="min-w-0">{item.sign}</span>
					</div>
				{/if}
			</div>
		</li>
	{/each}
</ol>
