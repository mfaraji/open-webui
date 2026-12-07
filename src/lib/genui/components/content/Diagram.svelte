<script lang="ts">
	import { getContext } from 'svelte';

	import type { GenUINode, ResolvedProps } from '../../protocol/types';
	import type { GenUIRuntime } from '../../runtime';
	import { fenced } from './fenced';

	export let node: GenUINode;
	export let props: ResolvedProps;

	const rt = getContext<GenUIRuntime>('genui');
	const uid = `genui-diagram-${node.id ?? Math.random().toString(36).slice(2, 9)}`;

	$: syntax = props.syntax === 'vega-lite' ? 'vega-lite' : 'mermaid';
	$: source = String(props.source ?? '');
	// Open WebUI's CodeBlock renders mermaid and vega-lite fences (sandboxed, sanitised SVG).
	$: content = fenced(source, syntax);
</script>

<div class="min-w-0" dir="ltr">
	{#if rt.host.components.Markdown}
		<svelte:component this={rt.host.components.Markdown} id={uid} {content} done={true} />
	{:else}
		<pre class="overflow-auto rounded-lg p-3 text-xs" style="background: var(--g-elevated)">{source}</pre>
	{/if}
</div>
