<script lang="ts">
	import { getContext } from 'svelte';

	import { hostAllowed } from '../../protocol/policy';
	import type { GenUINode, ResolvedProps } from '../../protocol/types';
	import type { GenUIRuntime } from '../../runtime';
	import Icon from './Icon.svelte';

	export let node: GenUINode;
	export let props: ResolvedProps;
	$: void node;

	const rt = getContext<GenUIRuntime>('genui');

	$: url = typeof props.url === 'string' ? props.url : '';
	$: host = (() => {
		try {
			return new URL(url).hostname;
		} catch {
			return '';
		}
	})();
	// Allowlist mode never renders a live link to other hosts (middle-click or the context
	// menu would otherwise bypass the policy check in rt.openLink).
	$: mode = rt.policy.actions.link;
	$: active =
		!!host &&
		rt.interactive &&
		mode !== 'off' &&
		(mode !== 'allowlist' || hostAllowed(host, rt.policy.resources.domains));

	// Clicks (including middle-clicks) go through the runtime so the admin link policy and
	// confirmation apply.
	const onClick = (event: MouseEvent) => {
		event.preventDefault();
		rt.openLink(url);
	};
</script>

{#if active}
	<a
		href={url}
		target="_blank"
		rel="noopener noreferrer nofollow"
		class="inline-flex min-h-9 max-w-full items-center gap-1.5 rounded-lg px-1 text-sm font-medium underline underline-offset-2"
		style="color: var(--g-accent)"
		on:click={onClick}
		on:auxclick={(event) => event.button === 1 && onClick(event)}
	>
		<span class="truncate" dir="auto">{props.text ?? url}</span>
		<span class="shrink-0 text-xs font-normal genui-muted no-underline" dir="ltr">({host})</span>
		<Icon name="external" size="sm" className="shrink-0 rtl:-scale-x-100" />
	</a>
{:else}
	<span class="inline-flex max-w-full flex-wrap items-baseline gap-1.5 text-sm">
		<span dir="auto">{props.text ?? ''}</span>
		<span class="break-all text-xs genui-muted" dir="ltr">{url}</span>
	</span>
{/if}
