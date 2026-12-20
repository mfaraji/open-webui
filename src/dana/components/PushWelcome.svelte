<script lang="ts">
	import { danaSignedIn } from '$dana/lib/auth';
	// First launch of the installed app: offer phone notifications once, with a reason, before the phone asks.
	import { getContext, onDestroy, onMount } from 'svelte';
	import { fade, fly } from 'svelte/transition';
	import { user } from '$lib/stores';
	import { getStatus } from '$dana/lib/push';
	import { isInstalledApp, shouldWelcome, welcomeOpen, WELCOME_KEY } from '$dana/lib/pushAsk';
	import { turnOnNotifications } from '$dana/lib/pushTurnOn';

	const i18n = getContext<typeof import('$lib/i18n').default>('i18n');

	let show = false;
	let busy = false;
	let checked = false;
	let timer: ReturnType<typeof setTimeout> | null = null;

	const finish = () => {
		localStorage.setItem(WELCOME_KEY, Date.now().toString());
		show = false;
		welcomeOpen.set(false);
	};

	const check = async () => {
		if (checked || !danaSignedIn() || !isInstalledApp()) return;
		checked = true;
		if (localStorage.getItem(WELCOME_KEY)) return;
		const status = await getStatus().catch(() => null);
		if (!status) return;
		// Already on, or blocked: asking now could not help, so do not ask on a later launch either.
		if (status === 'on' || status === 'blocked') {
			localStorage.setItem(WELCOME_KEY, Date.now().toString());
			return;
		}
		if (shouldWelcome(status, true, false)) {
			show = true;
			welcomeOpen.set(true);
		}
	};

	// Let the app finish painting after sign-in before the card slides up.
	$: if ($user && !checked && typeof window !== 'undefined') {
		if (timer) clearTimeout(timer);
		timer = setTimeout(check, 1500);
	}

	const turnOn = async () => {
		if (busy) return;
		busy = true;
		try {
			await turnOnNotifications($i18n.t.bind($i18n));
		} finally {
			busy = false;
			finish();
		}
	};

	onMount(() => () => welcomeOpen.set(false));
	onDestroy(() => {
		if (timer) clearTimeout(timer);
	});
</script>

{#if show}
	<div
		class="fixed inset-0 z-[9999] flex items-end justify-center bg-black/30 p-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] sm:items-center sm:p-5"
		transition:fade={{ duration: 150 }}
	>
		<div
			class="w-full max-w-sm rounded-3xl border border-gray-200 bg-white p-5 text-gray-900 shadow-2xl dark:border-gray-700 dark:bg-gray-850 dark:text-white"
			role="dialog"
			aria-modal="true"
			aria-labelledby="dana-push-welcome-title"
			aria-describedby="dana-push-welcome-text"
			transition:fly={{ y: 24, duration: 220 }}
		>
			<img src="/static/web-app-manifest-192x192.png" alt="" class="size-14 rounded-2xl" />
			<h2 id="dana-push-welcome-title" class="mt-4 text-lg font-semibold">
				{$i18n.t('Dana is installed')}
			</h2>
			<p
				id="dana-push-welcome-text"
				class="mt-1.5 text-sm leading-relaxed text-gray-600 dark:text-gray-300"
			>
				{$i18n.t(
					"Turn on notifications to know when a reply is ready, even when you're in another app, and to get your reminders."
				)}
			</p>
			<div class="mt-5 flex flex-col gap-2">
				<button
					type="button"
					class="w-full rounded-xl bg-gray-900 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-gray-700 disabled:cursor-wait disabled:opacity-60 dark:bg-white dark:text-gray-900 dark:hover:bg-gray-200"
					disabled={busy}
					on:click={turnOn}
				>
					{busy ? $i18n.t('Turning on…') : $i18n.t('Turn on notifications')}
				</button>
				<button
					type="button"
					class="w-full rounded-xl px-4 py-2.5 text-sm font-medium text-gray-600 transition hover:bg-gray-100 dark:text-gray-300 dark:hover:bg-gray-800"
					disabled={busy}
					on:click={finish}
				>
					{$i18n.t('Later')}
				</button>
			</div>
		</div>
	</div>
{/if}
