<script lang="ts">
	import type { GenUINode, ResolvedProps } from '../../protocol/types';
	import Icon from './Icon.svelte';

	export let node: GenUINode;
	export let props: ResolvedProps;
	$: void node;
</script>

<span class="inline-flex">
	<Icon name={props.name} size={props.size ?? 'md'} tone={props.tone} label={props.label} />
</span>
