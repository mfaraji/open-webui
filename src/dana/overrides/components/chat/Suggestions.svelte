<script lang="ts">
	import Fuse from 'fuse.js';
	import { getContext } from 'svelte';
	import { settings, WEBUI_NAME } from '$lib/stores';
	import { WEBUI_VERSION } from '$lib/constants';
	import { pickSuggestions } from '$dana/lib/utils/promptSuggestions'; // dana-hook

	const i18n = getContext('i18n');

	export let suggestionPrompts = [];
	export let className = '';
	/** Take the height there is instead of one of its own. */
	export let fill = false;
	export let inputValue = '';
	type SelectEvent = { type: string; data: string; fillOnly?: boolean };
	export let onSelect: (event: SelectEvent) => void = () => {};
	/** Hide every suggestion as soon as the user types, instead of fuzzy-filtering them. */
	export let hideWhenTyping = false;
	/** Selecting a suggestion only fills the draft for editing; it never sends it. */
	export let fillOnly = false;
	/** Show at most this many (phones); null shows them all. */
	export let max: number | null = null;

	let sortedPrompts = [];

	const fuseOptions = {
		keys: ['content', 'title'],
		threshold: 0.5
	};

	let fuse;
	let filteredPrompts = [];

	// Initialize Fuse
	$: fuse = new Fuse(sortedPrompts, fuseOptions);

	// Update the filteredPrompts if inputValue changes
	// Only increase version if something wirklich geändert hat
	$: if (fuse) getFilteredPrompts(inputValue);

	// Compare objects so translated text refreshes even when IDs stay the same.
	function arraysEqual(a, b) {
		if (a.length !== b.length) return false;
		for (let i = 0; i < a.length; i++) {
			if (a[i] !== b[i]) {
				return false;
			}
		}
		return true;
	}

	const getFilteredPrompts = (inputValue) => {
		if (inputValue.length > 500 || (hideWhenTyping && inputValue.trim() !== '')) {
			filteredPrompts = [];
		} else {
			const newFilteredPrompts =
				inputValue.trim() && fuse
					? fuse.search(inputValue.trim()).map((result) => result.item)
					: sortedPrompts;

			// Compare with the oldFilteredPrompts
			// If there's a difference, update array + version
			if (!arraysEqual(filteredPrompts, newFilteredPrompts)) {
				filteredPrompts = newFilteredPrompts;
			}
		}
	};

	$: if (suggestionPrompts) {
		const prompts = [...(suggestionPrompts ?? [])];
		// A short, curated list (such as the three Persian starters) keeps its order; longer
		// lists keep the upstream behavior of showing them in a random order.
		// With a limit (phones) the list keeps its order, so the first ones are the curated ones.
		sortedPrompts =
			max !== null
				? pickSuggestions(prompts, max)
				: prompts.length > 3
					? prompts.sort(() => Math.random() - 0.5)
					: prompts;
	}
</script>

{#if filteredPrompts.length > 0}
	<div role="list" aria-label={$i18n.t('Suggested')} class="dana-suggestions {className}">
		{#each filteredPrompts as prompt, idx (prompt.id || `${prompt.content}-${idx}`)}
			<div role="listitem" class="contents">
				<button
					type="button"
					class="dana-suggestion waterfall"
					style="animation-delay: {idx * 45}ms"
					on:click={() => onSelect({ type: 'prompt', data: prompt.content, fillOnly })}
				>
					{#if prompt.title && prompt.title[0] !== ''}
						<span dir="auto" class="dana-suggestion-title">{prompt.title[0]}</span>
						{#if prompt.title[1]}
							<span dir="auto" class="dana-suggestion-sub">{prompt.title[1]}</span>
						{/if}
					{:else}
						<span dir="auto" class="dana-suggestion-title">{prompt.content}</span>
						<span class="dana-suggestion-sub">{$i18n.t('Prompt')}</span>
					{/if}
				</button>
			</div>
		{/each}
	</div>
{:else}
	<div
		class="flex w-full text-center items-center justify-center self-start text-base-600 dark:text-base-400 text-xs"
	>
		<!-- LICENSE covers this Open WebUI footer identifier.
		Do not alter, remove, obscure, or replace it except as LICENSE permits:
		https://docs.openwebui.com/license. -->
		{$WEBUI_NAME} ‧ v{WEBUI_VERSION}
	</div>
{/if}

<style>
	/* Waterfall animation for the suggestions */
	@keyframes fadeInUp {
		0% {
			opacity: 0;
			transform: translateY(6px);
		}
		100% {
			opacity: 1;
			transform: translateY(0);
		}
	}

	.waterfall {
		opacity: 0;
		animation-name: fadeInUp;
		animation-duration: 200ms;
		animation-fill-mode: forwards;
		animation-timing-function: ease;
	}
</style>
