<script lang="ts">
	import { getContext } from 'svelte';

	import { evaluateWhen, resolveProp } from '../protocol/bindings';
	import { catalog } from '../protocol/catalog';
	import type { GenUINode, ResolvedProps } from '../protocol/types';
	import type { GenUIRuntime } from '../runtime';
	import { registry } from './registry';

	export let node: GenUINode;

	const rt = getContext<GenUIRuntime>('genui');
	const uiState = rt.state;

	$: visible = evaluateWhen(node.when, $uiState);
	$: def = catalog.components[node.type];
	$: Component = registry[node.type];

	// Props are resolved against the current state; nodes without bindings or templates
	// produce identical values, and Svelte skips DOM updates for unchanged primitives.
	let props: ResolvedProps = {};
	$: if (visible && def) {
		const ctx = rt.context($uiState);
		const next: ResolvedProps = {};
		for (const key of Object.keys(def.props)) {
			if (node[key] !== undefined) next[key] = resolveProp(node[key], def.props[key], ctx);
		}
		props = next;
	}

	const descriptionId = `genui-desc-${Math.random().toString(36).slice(2, 10)}`;

	$: hideClass = node.hide === 'narrow' ? 'genui-hide-narrow' : node.hide === 'wide' ? 'genui-hide-wide' : '';
</script>

{#if visible && Component}
	<div
		class="genui-node min-w-0 {hideClass} {node.span ? 'genui-span' : ''}"
		style={node.span ? `--g-span:${node.span}` : undefined}
		data-genui-type={node.type}
		data-genui-id={node.id}
		id={node.id ? `genui-${node.id}` : undefined}
		role={node.a11y?.label ? 'group' : undefined}
		aria-label={node.a11y?.label}
		aria-describedby={node.a11y?.description ? descriptionId : undefined}
		aria-live={node.a11y?.live === 'polite' ? 'polite' : undefined}
	>
		{#if node.a11y?.description}
			<span class="sr-only" id={descriptionId}>{node.a11y.description}</span>
		{/if}
		<svelte:component this={Component} {node} {props} />
	</div>
{/if}
