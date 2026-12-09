<script lang="ts">
	// Mounted once per open chat (in the Navbar override). Keeps the chat's hand-offs loaded and
	// current, and hosts the "Send to Dana" sheet that the reply action and chat menu open.
	import { onDestroy } from 'svelte';
	import { chatId, socket } from '$lib/stores';
	import SendToDanaSheet from '$dana/components/chat/SendToDanaSheet.svelte';
	import { listenDanaEvents, type DanaEvent } from '$dana/lib/danaEvents';
	import type { HistoryLike } from '$dana/lib/chat/handoff';
	import {
		concernsOpenChat,
		delegations,
		loadDelegations,
		sendToDanaRequest
	} from '$dana/lib/stores/delegations';
	import { isTemporaryChatId } from '$lib/utils/chatId';

	export let history: HistoryLike | null | undefined = null;

	$: saved = !!$chatId && !isTemporaryChatId($chatId);
	$: void loadDelegations(saved ? $chatId : '');

	const onEvent = (event: DanaEvent) => {
		if (event.type !== 'dana:delegation:changed') return;
		if (concernsOpenChat(event.data, $chatId, $delegations)) void loadDelegations($chatId);
	};
	let stopListening = () => {};
	const listen = (connection: typeof $socket) => {
		stopListening();
		stopListening = listenDanaEvents(connection, onEvent);
	};
	$: listen($socket);

	onDestroy(() => {
		stopListening();
		sendToDanaRequest.set(null);
	});
</script>

<SendToDanaSheet {history} />
