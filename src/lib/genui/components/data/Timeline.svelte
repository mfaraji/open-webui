<script lang="ts">
	import type { GenUINode, ResolvedProps } from '../../protocol/types';
	import Icon from '../content/Icon.svelte';

	export let node: GenUINode;
	export let props: ResolvedProps;
	$: void node;

	$: items = (props.items ?? []) as {
		time?: string;
		title: string;
		description?: string;
		tone?: string;
		icon?: string;
	}[];
</script>

<ol class="flex flex-col">
	{#each items as item, index (index)}
		<li class="relative flex gap-3 pb-4 last:pb-0 genui-tone-{item.tone ?? 'accent'}">
			{#if index < items.length - 1}
				<span
					class="absolute top-6 bottom-0 w-px"
					style="inset-inline-start: 0.6875rem; background: var(--g-border)"
					aria-hidden="true"
				></span>
			{/if}
			<span
				class="relative z-10 mt-0.5 flex size-6 shrink-0 items-center justify-center rounded-full genui-toned"
				style="background: color-mix(in srgb, var(--g-tone) 14%, var(--g-surface))"
				aria-hidden="true"
			>
				{#if item.icon}
					<Icon name={item.icon} size={14} />
				{:else}
					<span class="size-2 rounded-full" style="background: var(--g-tone)"></span>
				{/if}
			</span>
			<div class="min-w-0 flex-1">
				{#if item.time}<div class="text-xs genui-muted tabular-nums" dir="auto"><bdi>{item.time}</bdi></div>{/if}
				<div class="text-sm font-medium" dir="auto">{item.title}</div>
				{#if item.description}
					<div class="text-sm genui-muted whitespace-pre-line" dir="auto">{item.description}</div>
				{/if}
			</div>
		</li>
	{/each}
</ol>
