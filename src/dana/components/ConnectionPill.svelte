<script lang="ts">
	import i18n from '$lib/i18n';
	import { socketConnected } from '$lib/stores';

	/** True once the layout has decided the outage is real (not a resume from background). */
	export let warned = false;
	export let onRetry: () => void;
</script>

<!-- A persistent pill instead of a toast that disappears while still offline. -->
{#if warned && !$socketConnected}
	<div
		role="status"
		aria-live="polite"
		class="pointer-events-none fixed inset-x-0 top-2 z-[9999] flex justify-center px-4"
	>
		<div
			class="pointer-events-auto flex items-center gap-2 rounded-full border border-amber-200 bg-amber-50/95 px-3 py-1 text-xs text-amber-800 shadow-sm backdrop-blur dark:border-amber-900/60 dark:bg-amber-950/90 dark:text-amber-200"
		>
			<span class="size-1.5 shrink-0 animate-pulse rounded-full bg-amber-500"></span>
			<span>{$i18n.t('Connection lost. Reconnecting...')}</span>
			<button
				type="button"
				class="font-medium underline-offset-2 hover:underline"
				on:click={onRetry}
			>
				{$i18n.t('Retry now')}
			</button>
		</div>
	</div>
{/if}
