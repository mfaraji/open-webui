<script lang="ts">
	import { getContext } from 'svelte';

	import type { GenUINode, ResolvedProps } from '../../protocol/types';
	import type { GenUIRuntime } from '../../runtime';
	import Icon from '../content/Icon.svelte';

	export let node: GenUINode;
	export let props: ResolvedProps;

	const rt = getContext<GenUIRuntime>('genui');
</script>

<div
	class="genui-surface flex flex-col gap-3 p-4 {props.tone ? `genui-tone-${props.tone}` : ''}"
	style={props.tone && props.tone !== 'neutral' ? 'border-inline-start: 3px solid var(--g-tone)' : undefined}
>
	{#if props.title || props.subtitle || props.icon}
		<div class="flex items-start gap-2.5">
			{#if props.icon}
				<Icon name={props.icon} size="md" tone={props.tone} className="mt-0.5" />
			{/if}
			<div class="min-w-0" dir="auto">
				{#if props.title}
					<div class="text-base font-semibold leading-snug">{props.title}</div>
				{/if}
				{#if props.subtitle}
					<div class="text-sm genui-muted">{props.subtitle}</div>
				{/if}
			</div>
		</div>
	{/if}
	{#each node.children ?? [] as child, index (child.id ?? index)}
		<svelte:component this={rt.Node} node={child} />
	{/each}
</div>
