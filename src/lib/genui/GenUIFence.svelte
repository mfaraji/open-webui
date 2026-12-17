<script lang="ts">
	// Eagerly imported by MarkdownTokens: stays tiny. The renderer chunk loads on first use.
	import { getContext } from 'svelte';

	import type { Readable } from 'svelte/store';

	import { isFenceClosed } from './fence';
	import type { HostComponent } from './protocol/types';

	export let id = '';
	export let code = '';
	export let raw = '';
	export let done = true;

	const i18n = getContext<Readable<{ t: (key: string) => string }> | undefined>('i18n');

	// Never show protocol JSON while it streams: a placeholder holds the space until the
	// closing fence arrives (or the message finishes), then the block is parsed exactly once.
	$: closed = done || isFenceClosed(raw);

	let Block: HostComponent = null;
	let failed = false;
	let loading = false;
	$: if (closed && !Block && !loading && !failed) load();

	async function load() {
		loading = true;
		try {
			Block = (await import('./components/GenUIBlock.svelte')).default;
		} catch (error) {
			console.error('Generative UI renderer failed to load', error);
			failed = true;
		}
		loading = false;
	}
</script>

{#if Block}
	<svelte:component this={Block} {id} {code} />
{:else if failed}
	<!-- Never the protocol JSON: the renderer chunk could not load (offline, stale build). -->
	<p class="my-2 text-sm opacity-70" role="note">{$i18n?.t("This view couldn't be displayed") ?? "This view couldn't be displayed"}</p>
{:else}
	<div
		class="my-2 h-24 w-full animate-pulse rounded-xl bg-gray-100 dark:bg-gray-850 motion-reduce:animate-none"
		role="status"
		aria-live="polite"
		aria-label={$i18n?.t('Preparing view…') ?? 'Preparing view…'}
		data-genui-placeholder
	></div>
{/if}
