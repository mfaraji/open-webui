<script lang="ts">
	import type { GenUINode, ResolvedProps } from '../../protocol/types';

	export let node: GenUINode;
	export let props: ResolvedProps;
	$: void node;
</script>

{#if props.label}
	<div class="flex items-center gap-3 text-xs genui-muted" role="separator" aria-label={props.label}>
		<span class="h-px flex-1" style="background: var(--g-border)"></span>
		<span dir="auto">{props.label}</span>
		<span class="h-px flex-1" style="background: var(--g-border)"></span>
	</div>
{:else}
	<hr class="border-0 h-px" style="background: var(--g-border)" />
{/if}
