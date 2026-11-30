<script lang="ts">
	import { getContext } from 'svelte';

	import type { GenUINode, ResolvedProps } from '../../protocol/types';
	import type { GenUIRuntime } from '../../runtime';

	export let node: GenUINode;
	export let props: ResolvedProps;

	const rt = getContext<GenUIRuntime>('genui');
	const t = rt.host.t;

	let pending = false;
	$: action = props.on?.submit as string | undefined;
	$: enabled = rt.canRun(action);

	// The form never sends anything itself: its action fills (or, after confirmation, sends)
	// a prompt built from the bound state values.
	const onSubmit = async (event: SubmitEvent) => {
		event.preventDefault();
		if (!enabled || pending) return;
		pending = true;
		try {
			await rt.run(action);
		} finally {
			pending = false;
		}
	};
</script>

<form class="flex flex-col gap-3" on:submit={onSubmit} novalidate>
	{#each node.children ?? [] as child, index (child.id ?? index)}
		<svelte:component this={rt.Node} node={child} />
	{/each}
	<div class="flex justify-end">
		<button
			type="submit"
			class="genui-button genui-button-primary"
			disabled={!enabled || pending}
			aria-busy={pending}
			title={enabled ? undefined : t('Not available here')}
		>
			<span dir="auto">{props.submitLabel ?? t('Submit')}</span>
		</button>
	</div>
</form>
