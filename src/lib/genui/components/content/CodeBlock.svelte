<script lang="ts">
	import { getContext } from 'svelte';

	import type { GenUINode, ResolvedProps } from '../../protocol/types';
	import type { GenUIRuntime } from '../../runtime';
	import { fenced, safeLang } from './fenced';

	export let node: GenUINode;
	export let props: ResolvedProps;

	const rt = getContext<GenUIRuntime>('genui');
	const uid = `genui-code-${node.id ?? Math.random().toString(36).slice(2, 9)}`;

	$: code = String(props.code ?? '');
	$: lang = safeLang(props.lang);
	// A genui fence here would nest the renderer; render it as plain JSON instead.
	$: content = fenced(code, lang.toLowerCase() === 'genui' ? 'json' : lang);
</script>

<div class="min-w-0" dir="ltr">
	{#if rt.host.components.Markdown}
		<svelte:component this={rt.host.components.Markdown} id={uid} {content} done={true} />
	{:else}
		<pre class="overflow-auto rounded-lg p-3 text-xs" style="background: var(--g-elevated)"><code>{code}</code></pre>
	{/if}
</div>
