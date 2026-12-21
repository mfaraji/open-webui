<script lang="ts">
	// The frame every assistant page shares: a slim top bar (the phone's sidebar button and the page
	// title) above one scrolling column. It keeps the width beside the sidebar when that is open.

	import { WEBUI_NAME, showSidebar } from '$lib/stores';
	import PageTitle from '$lib/components/common/PageTitle.svelte';
	import AgentHeader from '$dana/components/agent/AgentHeader.svelte';

	/** Already translated. */
	export let title: string;
	/** The column's widest size: "2xl" for lists, "3xl" for Overview. */
	export let width: 'max-w-2xl' | 'max-w-3xl' = 'max-w-2xl';

</script>

<PageTitle title={`${title} / ${$WEBUI_NAME}`} />

<div
	class="@container flex h-full max-h-full w-full max-w-full flex-col transition-width duration-200 ease-in-out {$showSidebar
		? 'md:max-w-[calc(100%-var(--sidebar-width))]'
		: ''}"
>
	<AgentHeader {title}><svelte:fragment slot="actions"><slot name="actions" /></svelte:fragment></AgentHeader>

	<div class="min-h-0 flex-1 overflow-y-auto overscroll-contain px-3 pb-8 md:px-4">
		<div class="mx-auto flex w-full {width} flex-col gap-5">
			<slot />
		</div>
	</div>
</div>
