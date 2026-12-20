<script lang="ts">
	import { danaSignedIn } from '$dana/lib/auth';
	// Under a reply that is taking a while: offer a notification for when it is ready.
	// Shown at most twice, two weeks apart (see $dana/lib/pushAsk).
	import { getContext, onDestroy, onMount } from 'svelte';
	import { fade } from 'svelte/transition';
	import { getStatus, type PushStatus } from '$dana/lib/push';
	import {
		readReplyAsks,
		recordReplyAsk,
		replyAskKind,
		REPLY_ASK_AFTER_MS,
		welcomeOpen,
		type ReplyAskKind
	} from '$dana/lib/pushAsk';
	import { turnOnNotifications } from '$dana/lib/pushTurnOn';

	const i18n = getContext<typeof import('$lib/i18n').default>('i18n');

	/** When the reply started, in seconds (message.timestamp); the clock starts on mount without one. */
	export let startedAt: number | undefined = undefined;

	const mountedAt = Date.now();
	let kind: ReplyAskKind | null = null;
	let decided = false;
	let busy = false;
	let timer: ReturnType<typeof setTimeout> | null = null;

	const start = () => (startedAt ? Math.min(startedAt * 1000, mountedAt) : mountedAt);

	const decide = async () => {
		if (decided || $welcomeOpen || !danaSignedIn()) return;
		decided = true;
		const status: PushStatus | null = await getStatus().catch(() => null);
		if (!status) return;
		const now = Date.now();
		kind = replyAskKind(status, readReplyAsks(localStorage), now, now - start());
		if (kind) recordReplyAsk(localStorage, now);
	};

	const turnOn = async () => {
		if (busy) return;
		busy = true;
		try {
			await turnOnNotifications($i18n.t.bind($i18n));
		} finally {
			busy = false;
			kind = null;
		}
	};

	onMount(() => {
		timer = setTimeout(decide, Math.max(0, REPLY_ASK_AFTER_MS - (Date.now() - start())));
	});
	onDestroy(() => {
		if (timer) clearTimeout(timer);
	});
</script>

{#if kind}
	<div
		class="mt-2 flex max-w-md flex-col gap-2 rounded-2xl border border-gray-200 bg-white p-3 text-sm text-gray-800 shadow-sm dark:border-gray-700 dark:bg-gray-850 dark:text-gray-100"
		role="region"
		aria-label={$i18n.t('Notifications')}
		transition:fade={{ duration: 150 }}
	>
		{#if kind === 'enable'}
			<p class="leading-relaxed">
				{$i18n.t("This may take a while. Want a notification when it's ready?")}
			</p>
			<div class="flex flex-wrap gap-2">
				<button
					type="button"
					class="rounded-xl bg-gray-900 px-3.5 py-1.5 text-xs font-medium text-white transition hover:bg-gray-700 disabled:cursor-wait disabled:opacity-60 dark:bg-white dark:text-gray-900 dark:hover:bg-gray-200"
					disabled={busy}
					on:click={turnOn}
				>
					{busy ? $i18n.t('Turning on…') : $i18n.t('Turn on')}
				</button>
				<button
					type="button"
					class="rounded-xl px-3.5 py-1.5 text-xs font-medium text-gray-600 transition hover:bg-gray-100 dark:text-gray-300 dark:hover:bg-gray-800"
					disabled={busy}
					on:click={() => (kind = null)}
				>
					{$i18n.t('Not now')}
				</button>
			</div>
		{:else}
			<p class="leading-relaxed">
				{$i18n.t('Add Dana to your Home Screen to get notified when replies are ready.')}
			</p>
			<p class="text-xs leading-relaxed text-gray-500 dark:text-gray-400">
				{$i18n.t('In Safari, tap Share, then Add to Home Screen, and open Dana from there.')}
			</p>
			<div>
				<button
					type="button"
					class="rounded-xl px-3.5 py-1.5 text-xs font-medium text-gray-600 transition hover:bg-gray-100 dark:text-gray-300 dark:hover:bg-gray-800"
					on:click={() => (kind = null)}
				>
					{$i18n.t('Got it')}
				</button>
			</div>
		{/if}
	</div>
{/if}
