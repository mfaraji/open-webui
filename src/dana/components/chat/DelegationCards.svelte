<script lang="ts">
	// The hand-off cards that sit under one reply.
	import DelegationCard from '$dana/components/chat/DelegationCard.svelte';
	import { delegations } from '$dana/lib/stores/delegations';

	export let chatId: string;
	export let messageId: string;

	$: cards = $delegations.filter(
		(item) => item.source_chat_id === chatId && item.source_message_id === messageId
	);
</script>

{#each cards as delegation (delegation.id)}
	<DelegationCard {delegation} />
{/each}
