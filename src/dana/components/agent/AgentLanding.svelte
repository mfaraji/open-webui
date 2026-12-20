<script lang="ts">
	import { danaToken } from '$dana/lib/auth';
	// `/agent`: the agent's front door is its conversation, so this opens it (replacing the history
	// entry, so Back does not return here). When the agent is not set up, it says so.
	import { getContext, onMount } from 'svelte';
	import type { Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';

	import { WEBUI_NAME } from '$lib/stores';
	import PageTitle from '$lib/components/common/PageTitle.svelte';
	import Spinner from '$lib/components/common/Spinner.svelte';
	import Icon from '$dana/components/ui/Icon.svelte';
	import { openPrimaryConversation } from '$dana/lib/openPrimary';
	import { danaAgent, loadDanaAgent } from '$dana/lib/stores/agent';

	const i18n = getContext<Writable<i18nType>>('i18n');

	let error = '';
	let loaded = false;

	const open = async () => {
		error = '';
		const agent = $danaAgent ?? (await loadDanaAgent(danaToken()));
		loaded = true;
		if (!agent?.available) return;
		try {
			await openPrimaryConversation({ replaceState: true });
		} catch (e) {
			error = e instanceof Error ? e.message : String(e);
		}
	};

	onMount(open);
</script>

<PageTitle title={`${$i18n.t('Dana')} / ${$WEBUI_NAME}`} />

<div class="flex h-full w-full flex-col items-center justify-center gap-2 px-4 text-center">
	{#if error}
		<span class="text-muted"><Icon name="alert" size={32} strokeWidth={1.5} /></span>
		<p class="text-sm text-danger" role="alert" dir="auto">{error}</p>
		<button
			type="button"
			class="rounded-lg border border-border px-3 py-1.5 text-xs font-medium transition hover:bg-elevated pointer-coarse:min-h-11"
			on:click={open}>{$i18n.t('Retry')}</button
		>
	{:else if loaded && !$danaAgent?.available}
		<span class="text-muted"><Icon name="alert" size={32} strokeWidth={1.5} /></span>
		<p class="text-sm font-medium">{$i18n.t('Your agent is not available')}</p>
		<p class="max-w-xs text-xs text-muted">
			{$i18n.t('It has not been set up for your account yet. Ask an administrator.')}
		</p>
	{:else}
		<div class="text-muted" role="status"><Spinner className="size-5" /></div>
	{/if}
</div>
