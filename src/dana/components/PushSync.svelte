<script lang="ts">
	// Re-syncs an existing phone-notification subscription once per page load after sign-in,
	// and again if the push worker reports that the browser rotated it. Never asks permission.
	// Also tells the server whether this page is in front of the user, so "your reply is ready"
	// is sent only when they are elsewhere (another app, another window, the phone locked).
	import { onMount } from 'svelte';
	import type { Socket } from 'socket.io-client';
	import { socket, user } from '$lib/stores';
	import { isPageInFront, resync } from '$dana/lib/push';
	import PushWelcome from '$dana/components/PushWelcome.svelte';

	// Well inside the server's 75 s window, so a page in front never looks stale.
	const VISIBILITY_REPEAT_MS = 30_000;

	$: if ($user && typeof localStorage !== 'undefined' && localStorage.token) {
		void resync(localStorage.token);
	}

	const report = (visible = isPageInFront(document), target: Socket | null = $socket) => {
		if (!target?.connected) return;
		target.emit('dana:visibility', { visible });
	};

	// A new connection is a new server session that knows nothing yet. Report once it has joined.
	let watched: Socket | null = null;
	const onConnect = () => setTimeout(() => report(), 1000);
	$: if ($socket !== watched) {
		watched?.off('connect', onConnect);
		watched = $socket;
		watched?.on('connect', onConnect);
		if (watched?.connected) onConnect();
	}
	// Joining is what puts this page in the server's list; report right after sign-in too.
	$: if ($user) onConnect();

	onMount(() => {
		const onChange = () => report();
		document.addEventListener('visibilitychange', onChange);
		window.addEventListener('focus', onChange);
		window.addEventListener('blur', onChange);
		const onPageHide = () => report(false);
		window.addEventListener('pagehide', onPageHide);
		const timer = setInterval(() => {
			if (isPageInFront(document)) report();
		}, VISIBILITY_REPEAT_MS);

		let onMessage: ((event: MessageEvent) => void) | null = null;
		if ('serviceWorker' in navigator) {
			onMessage = (event: MessageEvent) => {
				if (event.data?.type === 'dana-push-subscription-changed' && localStorage.token) {
					void resync(localStorage.token, true);
				}
			};
			navigator.serviceWorker.addEventListener('message', onMessage);
			navigator.serviceWorker.startMessages?.();
		}

		return () => {
			document.removeEventListener('visibilitychange', onChange);
			window.removeEventListener('focus', onChange);
			window.removeEventListener('blur', onChange);
			window.removeEventListener('pagehide', onPageHide);
			clearInterval(timer);
			watched?.off('connect', onConnect);
			if (onMessage) navigator.serviceWorker.removeEventListener('message', onMessage);
		};
	});
</script>

<PushWelcome />
