<script lang="ts">
	// Shown instead of an assistant page when the person has no assistant set up yet.
	import { getContext } from 'svelte';
	import type { Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';

	import Icon from '$dana/components/ui/Icon.svelte';

	const i18n = getContext<Writable<i18nType>>('i18n');
</script>

<div class="flex flex-col items-center gap-2 px-4 py-12 text-center">
	<span class="text-muted"><Icon name="alert" size={32} strokeWidth={1.5} /></span>
	<p class="text-sm font-medium">{$i18n.t('Your agent is not available')}</p>
	<p class="max-w-xs text-xs text-muted">
		{$i18n.t('It has not been set up for your account yet. Ask an administrator.')}
	</p>
</div>
