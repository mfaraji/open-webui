<script lang="ts">
	// Follow-up suggestions as up to three compact chips just above the composer. Expanding the
	// current answer is the briefing's "More details" control, not a chip.
	import { getContext } from 'svelte';
	import type { Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';

	export let followUps: string[] = [];
	export let onClick: (followUp: string) => void = () => {};

	const MAX_CHIPS = 3;
	const i18n = getContext<Writable<i18nType>>('i18n');

	$: chips = followUps
		.map((item) => String(item ?? '').trim())
		.filter(Boolean)
		.slice(0, MAX_CHIPS);
</script>

{#if chips.length}
	<div class="flex flex-wrap gap-1.5" role="group" aria-label={$i18n.t('Follow up')}>
		{#each chips as followUp, idx (idx)}
			<button
				type="button"
				class="max-w-full rounded-full border border-border px-3 py-1.5 text-start text-sm text-content transition hover:bg-elevated focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--dana-focus) pointer-coarse:min-h-10"
				title={followUp}
				aria-label={$i18n.t('Follow up: {{question}}', { question: followUp })}
				on:click={() => onClick(followUp)}
			>
				<bdi dir="auto" class="line-clamp-2">{followUp}</bdi>
			</button>
		{/each}
	</div>
{/if}
