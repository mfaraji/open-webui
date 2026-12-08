<script lang="ts">
	// Re-syncs an existing phone-notification subscription once per page load after sign-in,
	// and again if the push worker reports that the browser rotated it. Never asks permission.
	import { onMount } from 'svelte';
	import { user } from '$lib/stores';
	import { resync } from '$dana/lib/push';

	$: if ($user && typeof localStorage !== 'undefined' && localStorage.token) {
		void resync(localStorage.token);
	}

	onMount(() => {
		if (!('serviceWorker' in navigator)) return;
		const onMessage = (event: MessageEvent) => {
			if (event.data?.type === 'dana-push-subscription-changed' && localStorage.token) {
				void resync(localStorage.token, true);
			}
		};
		navigator.serviceWorker.addEventListener('message', onMessage);
		navigator.serviceWorker.startMessages?.();
		return () => navigator.serviceWorker.removeEventListener('message', onMessage);
	});
</script>
