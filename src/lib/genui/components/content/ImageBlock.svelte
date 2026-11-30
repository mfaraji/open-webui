<script lang="ts">
	import { getContext } from 'svelte';

	import type { GenUINode, ResolvedProps } from '../../protocol/types';
	import type { GenUIRuntime } from '../../runtime';
	import Icon from './Icon.svelte';

	export let node: GenUINode;
	export let props: ResolvedProps;
	$: void node;

	const rt = getContext<GenUIRuntime>('genui');
	const t = rt.host.t;

	const ASPECT: Record<string, string> = {
		auto: '',
		square: 'aspect-square',
		video: 'aspect-video',
		wide: 'aspect-[21/9]'
	};

	let failed = false;
	$: src = typeof props.src === 'string' ? props.src : '';
	$: allowed = !!src && rt.imageAllowed(src);
	$: aspect = ASPECT[props.aspect ?? 'auto'] ?? '';
	$: fit = props.fit === 'contain' ? 'object-contain' : 'object-cover';
</script>

<figure class="m-0 flex flex-col gap-1.5">
	{#if allowed && !failed}
		<img
			{src}
			alt={props.alt ?? ''}
			loading="lazy"
			decoding="async"
			referrerpolicy="no-referrer"
			class="w-full rounded-lg {aspect} {aspect ? fit : 'h-auto'}"
			style="background: var(--g-elevated)"
			on:error={() => (failed = true)}
		/>
	{:else}
		<div
			class="flex min-h-20 w-full items-center justify-center gap-2 rounded-lg px-3 py-4 text-xs genui-muted {aspect}"
			style="background: var(--g-elevated)"
			role="img"
			aria-label={props.alt || t('Image')}
		>
			<Icon name="camera" size="sm" />
			<span dir="auto">
				{failed ? t('Image unavailable') : t("Image hidden by your administrator's settings")}{props.alt
					? ` — ${props.alt}`
					: ''}
			</span>
		</div>
	{/if}
	{#if props.caption}
		<figcaption class="text-xs genui-muted" dir="auto">{props.caption}</figcaption>
	{/if}
</figure>
