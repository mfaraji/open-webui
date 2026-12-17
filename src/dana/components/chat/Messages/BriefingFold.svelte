<script lang="ts">
	// Wraps a finished reply's Markdown (Markdown.svelte, dana-hook). When its genui block carries a
	// "brief", the reply opens on the briefing (title, updated time, up to five developments with
	// their researched sources) and the full reply moves under "More details". Anything else, and a
	// reply still streaming, renders unchanged. See src/dana/lib/briefing.ts.
	import { getContext } from 'svelte';
	import { get, type Readable, type Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';

	import Icon from '$dana/components/ui/Icon.svelte';
	import type { Briefing } from '$dana/lib/briefing';

	export let id = '';
	export let content: unknown = '';
	/** Only finished chat replies are folded. */
	export let enabled = false;

	const i18n = getContext<Writable<i18nType>>('i18n');
	// ContentRenderer: this reply's output items (tool results) and its citations.
	const message = getContext<{ output: unknown } | undefined>('genui-message');
	const citations = getContext<Readable<unknown[]> | undefined>('citations');

	let briefing: Briefing | null = null;
	let checked: string | null = null;
	let pending = false;
	let open = false;

	// The inexpensive test runs on every message; the parser loads only for a likely briefing.
	$: candidate = enabled && typeof content === 'string' && content.includes('"brief"');
	$: if (candidate && content !== checked) void check(content as string);

	async function check(text: string) {
		checked = text;
		pending = true;
		try {
			const [{ mayHaveBrief, readBriefing }, { loadPolicy }, { researchUrls, toolResults }] =
				await Promise.all([
					import('$dana/lib/briefing'),
					import('$lib/genui/adapter/openwebui'),
					import('$lib/genui/protocol/sources')
				]);
			const policy = mayHaveBrief(text) ? await loadPolicy() : null;
			const known = researchUrls(toolResults(message?.output), citations ? get(citations) : []);
			const result = policy?.enabled === false || !policy ? null : readBriefing(text, policy, known);
			if (checked === text) briefing = result;
		} catch (error) {
			console.error('Briefing could not be read', error);
			if (checked === text) briefing = null;
		} finally {
			if (checked === text) pending = false;
		}
	}

	$: shown = candidate ? briefing : null;
	$: detailsId = `${id || 'reply'}-briefing-details`;
</script>

{#if shown}
	<section class="dana-brief" aria-labelledby={shown.title ? `${detailsId}-title` : undefined}>
		{#if shown.title}
			<h2 id="{detailsId}-title" class="dana-brief-title" dir="auto">{shown.title}</h2>
		{/if}
		{#if shown.updated}
			<p class="dana-brief-updated" dir="auto">
				{$i18n.t('Updated {{time}}', { time: shown.updated, interpolation: { escapeValue: false } })}
			</p>
		{/if}
		<ol class="dana-brief-items" aria-label={$i18n.t('Key developments')}>
			{#each shown.items as item, index (index)}
				<li class="dana-brief-item">
					<div class="dana-brief-headline" dir="auto">
						<bdi>{item.headline}</bdi>
						{#if item.source}
							<a
								class="dana-brief-source"
								href={item.source.url}
								target="_blank"
								rel="noopener noreferrer"
								title={item.source.url}
								aria-label={$i18n.t('Source: {{host}}', {
									host: item.source.host,
									interpolation: { escapeValue: false }
								})}><bdi dir="ltr">{item.source.host}</bdi></a
							>
						{/if}
					</div>
					<div class="dana-brief-why" dir="auto">{item.why}</div>
				</li>
			{/each}
		</ol>
		<button
			type="button"
			class="dana-brief-toggle"
			aria-expanded={open}
			aria-controls={detailsId}
			on:click={() => (open = !open)}
		>
			<span>{open ? $i18n.t('Hide details') : $i18n.t('More details')}</span>
			<span class="dana-brief-chevron" class:is-open={open}
				><Icon name="chevron-down" size={16} strokeWidth={2} /></span
			>
		</button>
	</section>
	<div id={detailsId} class="dana-brief-details" hidden={!open}>
		{#if open}<slot />{/if}
	</div>
{:else if !(candidate && pending)}
	<slot />
{/if}

<style>
	.dana-brief {
		display: flex;
		flex-direction: column;
		gap: 0.25rem;
		margin-block: 0.25rem 0.5rem;
	}
	.dana-brief-title {
		margin: 0;
		font-size: 1.125rem;
		line-height: 1.75rem;
		font-weight: 600;
		color: var(--color-content, inherit);
	}
	.dana-brief-updated {
		margin: 0;
		font-size: 0.8125rem;
		line-height: 1.25rem;
		color: var(--color-muted, #6b6b6b);
	}
	.dana-brief-items {
		list-style: none;
		margin: 0.5rem 0 0;
		padding: 0;
		display: flex;
		flex-direction: column;
	}
	.dana-brief-item {
		display: block;
		margin: 0;
		padding-inline: 0;
		padding-block: 0.625rem;
		border-top: 1px solid var(--color-border, rgb(0 0 0 / 0.08));
	}
	.dana-brief-item:first-child {
		border-top: 0;
		padding-top: 0.25rem;
	}
	.dana-brief-headline {
		display: block;
		margin: 0;
		font-weight: 600;
		line-height: 1.6;
		overflow-wrap: anywhere;
	}
	.dana-brief-why {
		display: block;
		margin: 0.125rem 0 0;
		line-height: 1.75;
		color: var(--color-muted, #6b6b6b);
		overflow-wrap: anywhere;
	}
	.dana-brief-source {
		display: inline-block;
		margin-inline-start: 0.375rem;
		padding: 0 0.5rem;
		border: 1px solid var(--color-border, rgb(0 0 0 / 0.12));
		border-radius: 9999px;
		font-size: 0.75rem;
		line-height: 1.375rem;
		font-weight: 500;
		vertical-align: 0.0625rem;
		white-space: nowrap;
		color: var(--color-muted, #6b6b6b);
		text-decoration: none;
	}
	.dana-brief-source:hover {
		color: var(--color-content, inherit);
		border-color: currentColor;
	}
	.dana-brief-toggle {
		align-self: flex-start;
		display: inline-flex;
		align-items: center;
		gap: 0.25rem;
		margin-top: 0.25rem;
		min-height: 2.25rem;
		padding-inline: 0.75rem 0.5rem;
		border: 1px solid var(--color-border, rgb(0 0 0 / 0.12));
		border-radius: 9999px;
		font-size: 0.875rem;
		font-weight: 500;
	}
	.dana-brief-toggle:hover {
		background: var(--color-elevated, rgb(0 0 0 / 0.04));
	}
	.dana-brief-source:focus-visible,
	.dana-brief-toggle:focus-visible {
		outline: 2px solid var(--dana-focus, currentColor);
		outline-offset: 2px;
	}
	.dana-brief-chevron {
		display: inline-flex;
		transition: transform 150ms ease;
	}
	.dana-brief-chevron.is-open {
		transform: rotate(180deg);
	}
	.dana-brief-details {
		margin-top: 0.5rem;
	}
	@media (pointer: coarse) {
		.dana-brief-toggle {
			min-height: 2.75rem;
		}
		.dana-brief-source {
			line-height: 1.75rem;
		}
	}
	@media (prefers-reduced-motion: reduce) {
		.dana-brief-chevron {
			transition: none;
		}
	}
</style>
