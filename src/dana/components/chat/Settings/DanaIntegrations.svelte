<script lang="ts">
	// Personal integrations that Dana adds to the account settings: external MCP access and
	// Telegram. Upstream removed the personal Integrations tab in v0.13.5, so they live here.
	import { getContext } from 'svelte';
	import type { Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';

	import { config } from '$lib/stores';
	import UserSettingSection from '$lib/components/chat/Settings/UserSettingSection.svelte';
	import McpOAuth from './Integrations/McpOAuth.svelte';
	import Telegram from './Integrations/Telegram.svelte';

	const i18n = getContext<Writable<i18nType>>('i18n');
</script>

{#if $config?.features?.enable_workspace_mcp_oauth_linking}
	<UserSettingSection title={$i18n.t('External MCP access')}>
		<McpOAuth />
	</UserSettingSection>
{/if}
{#if $config?.features?.enable_workspace_telegram_integration}
	<UserSettingSection title={$i18n.t('Telegram')}>
		<Telegram />
	</UserSettingSection>
{/if}
