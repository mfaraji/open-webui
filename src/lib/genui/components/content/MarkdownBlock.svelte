<script lang="ts">
	import { getContext } from 'svelte';

	import { stripGenUIFences } from '../../fence';
	import type { GenUINode, ResolvedProps } from '../../protocol/types';
	import type { GenUIRuntime } from '../../runtime';

	export let node: GenUINode;
	export let props: ResolvedProps;

	const rt = getContext<GenUIRuntime>('genui');
	const uid = `genui-md-${node.id ?? Math.random().toString(36).slice(2, 9)}`;

	// No nested UI blocks inside generated Markdown.
	$: content = stripGenUIFences(String(props.text ?? ''));
</script>

<div class="markdown-prose-sm min-w-0 text-sm" dir="auto">
	{#if rt.host.components.Markdown}
		<svelte:component this={rt.host.components.Markdown} id={uid} {content} done={true} />
	{:else}
		<pre class="whitespace-pre-wrap">{content}</pre>
	{/if}
</div>
