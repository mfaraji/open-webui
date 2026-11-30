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

	let pending = false;
	$: action = props.on?.click as string | undefined;
	$: enabled = rt.canRun(action);
	$: variant = props.variant ?? 'secondary';

	const onClick = async () => {
		if (!enabled || pending) return;
		pending = true;
		try {
			await rt.run(action);
		} finally {
			pending = false;
		}
	};
</script>

<button
	type="button"
	class="genui-button {variant === 'primary'
		? 'genui-button-primary'
		: variant === 'ghost'
			? 'genui-button-ghost'
			: variant === 'danger'
				? 'genui-button-danger'
				: ''}"
	disabled={!enabled || pending}
	aria-busy={pending}
	title={enabled ? undefined : t('Not available here')}
	on:click={onClick}
>
	{#if pending}
		<span
			class="inline-block size-4 animate-spin rounded-full border-2 border-current border-t-transparent motion-reduce:animate-none"
			aria-hidden="true"
		></span>
	{:else if props.icon}
		<Icon name={props.icon} size="sm" />
	{/if}
	<span dir="auto">{props.label ?? ''}</span>
</button>
