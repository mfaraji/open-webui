<script lang="ts">
	import { getContext } from 'svelte';

	import type { GenUINode, ResolvedProps } from '../../protocol/types';
	import type { GenUIRuntime } from '../../runtime';
	import Icon from '../content/Icon.svelte';

	export let node: GenUINode;
	export let props: ResolvedProps;
	$: void node;

	const rt = getContext<GenUIRuntime>('genui');
	const uiState = rt.state;
	const uid = `genui-tabs-${Math.random().toString(36).slice(2, 9)}`;

	$: tabs = (props.tabs ?? []) as { label: string; icon?: string; children: GenUINode[] }[];
	$: bindKey = props.bind as string | undefined;

	let localIndex = 0;
	$: boundIndex = bindKey ? Number($uiState[bindKey]) : NaN;
	$: selected = Math.min(Math.max(0, Number.isInteger(boundIndex) ? boundIndex : localIndex), Math.max(0, tabs.length - 1));

	const select = (index: number) => {
		localIndex = index;
		if (bindKey) rt.setState(bindKey, index);
	};

	let buttons: HTMLButtonElement[] = [];
	const onKeydown = (event: KeyboardEvent, index: number) => {
		const rtl = getComputedStyle(event.currentTarget as Element).direction === 'rtl';
		const forward = rtl ? 'ArrowLeft' : 'ArrowRight';
		const back = rtl ? 'ArrowRight' : 'ArrowLeft';
		let next = index;
		if (event.key === forward) next = (index + 1) % tabs.length;
		else if (event.key === back) next = (index - 1 + tabs.length) % tabs.length;
		else if (event.key === 'Home') next = 0;
		else if (event.key === 'End') next = tabs.length - 1;
		else return;
		event.preventDefault();
		select(next);
		buttons[next]?.focus();
	};
</script>

<div class="flex flex-col gap-3">
	<div class="flex gap-1 overflow-x-auto border-b" style="border-color: var(--g-border)" role="tablist">
		{#each tabs as tab, index}
			<button
				bind:this={buttons[index]}
				type="button"
				role="tab"
				id="{uid}-tab-{index}"
				aria-selected={selected === index}
				aria-controls="{uid}-panel-{index}"
				tabindex={selected === index ? 0 : -1}
				class="-mb-px inline-flex shrink-0 items-center gap-1.5 border-b-2 px-3 py-2 text-sm font-medium transition-colors"
				style="border-color: {selected === index ? 'var(--g-accent)' : 'transparent'}; color: {selected === index
					? 'var(--g-text)'
					: 'var(--g-muted)'}"
				on:click={() => select(index)}
				on:keydown={(event) => onKeydown(event, index)}
			>
				{#if tab.icon}<Icon name={tab.icon} size="sm" />{/if}
				<span dir="auto">{tab.label}</span>
			</button>
		{/each}
	</div>
	{#each tabs as tab, index}
		{#if selected === index}
			<div
				role="tabpanel"
				id="{uid}-panel-{index}"
				aria-labelledby="{uid}-tab-{index}"
				class="flex flex-col gap-3"
			>
				{#each tab.children ?? [] as child, childIndex (child.id ?? childIndex)}
					<svelte:component this={rt.Node} node={child} />
				{/each}
			</div>
		{/if}
	{/each}
</div>
