<script lang="ts">
	/**
	 * Phone, empty chat: a grey tray tucked behind the top of the composer with quick shortcuts
	 * to actions that otherwise sit in the + menu. Each chip calls the composer's own handler.
	 */
	import { getContext } from 'svelte';
	import Icon from '$dana/components/ui/Icon.svelte';

	const i18n: any = getContext('i18n');

	export let onFiles: () => void;
	export let showWebSearch = false;
	export let webSearchEnabled = false;
	export let onWebSearch: () => void = () => {};
	export let showTools = false;
	export let onTools: () => void = () => {};
</script>

<div class="dana-shortcuts" role="toolbar" aria-label={$i18n.t('Shortcuts')}>
	<button type="button" class="dana-shortcut" on:click={onFiles}>
		<Icon name="paperclip" size={18} />
		<span>{$i18n.t('Files')}</span>
	</button>
	{#if showWebSearch}
		<button
			type="button"
			class="dana-shortcut"
			aria-pressed={webSearchEnabled}
			on:click={onWebSearch}
		>
			<Icon name="globe" size={18} />
			<span>{$i18n.t('Web Search')}</span>
		</button>
	{/if}
	{#if showTools}
		<button type="button" class="dana-shortcut" on:click={onTools}>
			<Icon name="sliders" size={18} />
			<span>{$i18n.t('Tools')}</span>
		</button>
	{/if}
</div>
