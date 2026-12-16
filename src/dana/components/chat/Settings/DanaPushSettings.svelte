<script lang="ts">
	// "Phone notifications" in Settings > Notifications: turn Web Push on for this device,
	// send a test, and see registered devices and recent delivery problems.
	import { getContext, onMount } from 'svelte';
	import { toast } from 'svelte-sonner';
	import type { Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';

	import Spinner from '$lib/components/common/Spinner.svelte';
	import Switch from '$lib/components/common/Switch.svelte';
	import UserSettingRow from '$lib/components/chat/Settings/UserSettingRow.svelte';
	import UserSettingSection from '$lib/components/chat/Settings/UserSettingSection.svelte';
	import {
		getPushConfig,
		getPushDeliveries,
		getPushDevices,
		sendPushTest,
		type PushDelivery,
		type PushDevice
	} from '$dana/lib/apis/push';
	import { disable, enable, getStatus, type PushStatus } from '$dana/lib/push';
	import { describeUserAgent, formatPushTime } from '$dana/lib/pushFormat';
	import { getActiveLocale } from '$dana/lib/i18n/locale';
	import { localizeDigits } from '$dana/lib/utils/digits';

	const i18n = getContext<Writable<i18nType>>('i18n');

	let loaded = false;
	let serverEnabled = false;
	let status: PushStatus = 'off';
	let on = false;
	let busy = false;
	let testing = false;
	let devices: PushDevice[] = [];
	let problems: PushDelivery[] = [];

	// `$i18n` is referenced so labels re-render when the language changes.
	$: lang = $i18n ? getActiveLocale() : 'en-US';
	$: time = (seconds: number | null | undefined) => formatPushTime(seconds, lang);

	const deviceName = (device: PushDevice) => {
		const { browser, os } = describeUserAgent(device.user_agent);
		return [browser, os].filter(Boolean).join(' · ') || $i18n.t('Unknown device');
	};

	const refreshLists = async () => {
		const token = localStorage.token;
		const [deviceResult, deliveryResult] = await Promise.allSettled([
			getPushDevices(token),
			getPushDeliveries(token, 50)
		]);
		if (deviceResult.status === 'fulfilled') devices = deviceResult.value;
		if (deliveryResult.status === 'fulfilled') {
			problems = deliveryResult.value.filter((item) => item.status !== 'sent');
		}
	};

	const refreshStatus = async () => {
		status = await getStatus(localStorage.token);
		on = status === 'on';
	};

	const toggle = async () => {
		if (busy) return;
		busy = true;
		const wanted = on;
		try {
			if (wanted) {
				// Straight from the click so the browser allows the permission prompt.
				const result = await enable(localStorage.token);
				status = result;
				on = result === 'on';
				if (result === 'on') toast.success($i18n.t('Phone notifications are on'));
				else if (result === 'blocked')
					toast.error($i18n.t('Notifications are blocked in this browser'));
			} else {
				await disable(localStorage.token);
				status = 'off';
				toast.success($i18n.t('Phone notifications are off'));
			}
			await refreshLists();
		} catch (error) {
			on = !wanted;
			toast.error(
				$i18n.t('Could not change phone notifications: {{error}}', {
					error: error instanceof Error ? error.message : String(error)
				})
			);
			await refreshStatus().catch(() => {});
		} finally {
			busy = false;
		}
	};

	const sendTest = async () => {
		testing = true;
		try {
			const result = await sendPushTest(localStorage.token);
			if (result.no_device)
				toast.error($i18n.t('No device is registered yet. Turn notifications on first.'));
			else if (result.sent > 0 && result.failed === 0)
				toast.success($i18n.t('Test notification sent'));
			else if (result.sent > 0)
				toast.warning(
					$i18n.t('Sent to {{sent}} device(s); {{failed}} failed', {
						sent: localizeDigits(result.sent, lang),
						failed: localizeDigits(result.failed, lang)
					})
				);
			else toast.error($i18n.t('The test notification could not be delivered'));
			await refreshLists();
		} catch (error) {
			toast.error(
				error instanceof Error
					? error.message
					: $i18n.t('The test notification could not be delivered')
			);
		} finally {
			testing = false;
		}
	};

	onMount(async () => {
		try {
			const config = await getPushConfig(localStorage.token);
			serverEnabled = !!config.enabled && !!config.public_key;
			if (serverEnabled) {
				status = await getStatus(localStorage.token, config);
				on = status === 'on';
				await refreshLists();
			}
		} catch {
			serverEnabled = false;
		} finally {
			loaded = true;
		}
	});

	$: statusText = {
		on: $i18n.t('On for this device'),
		off: $i18n.t('Off'),
		blocked: $i18n.t('Blocked in the browser'),
		unsupported: $i18n.t('Not supported on this device'),
		'ios-needs-home-screen': $i18n.t('Add Dana to the Home Screen first'),
		'disabled-by-server': $i18n.t('Off')
	}[status];

	$: dotClass =
		{
			on: 'bg-[--dana-primary]',
			blocked: 'bg-amber-500',
			'ios-needs-home-screen': 'bg-amber-500'
		}[status as string] ?? 'bg-base-300 dark:bg-base-700';

	$: canToggle = status === 'on' || status === 'off';
</script>

{#if loaded && serverEnabled}
	<UserSettingSection title={$i18n.t('Phone notifications')}>
		<p class="text-[0.6875rem] leading-relaxed text-base-400 dark:text-base-600">
			{$i18n.t(
				'Get calendar reminders, and a notice when a reply is ready, on this device even when Dana is closed.'
			)}
		</p>

		<div class="flex items-center gap-2 text-xs text-base-700 dark:text-base-300" role="status">
			<span class="size-2 shrink-0 rounded-full {dotClass}" aria-hidden="true"></span>
			<span>{statusText}</span>
		</div>

		{#if status === 'ios-needs-home-screen'}
			<div class="rounded-xl border border-base-200 p-3 text-xs dark:border-base-800">
				<p class="text-base-700 dark:text-base-300">
					{$i18n.t('iPhone and iPad only allow notifications for apps on the Home Screen.')}
				</p>
				<ol class="mt-2 list-decimal space-y-1 ps-5 text-base-600 dark:text-base-400">
					<li>{$i18n.t('In Safari, tap Share.')}</li>
					<li>{$i18n.t('Choose Add to Home Screen.')}</li>
					<li>{$i18n.t('Open Dana from its new icon.')}</li>
					<li>{$i18n.t('Come back to Settings > Notifications and turn this on.')}</li>
				</ol>
			</div>
		{:else if status === 'blocked'}
			<p class="text-[0.6875rem] leading-relaxed text-base-500">
				{$i18n.t(
					'Notifications are blocked for this site. Allow them in your browser’s site settings, then come back here.'
				)}
			</p>
		{:else if status === 'unsupported'}
			<p class="text-[0.6875rem] leading-relaxed text-base-500">
				{$i18n.t(
					'This browser cannot receive push notifications. Try an up-to-date Chrome, Edge, Firefox or Safari.'
				)}
			</p>
		{/if}

		{#if canToggle}
			<UserSettingRow label={$i18n.t('Notify this device')} let:labelId>
				<Switch
					ariaLabelledbyId={labelId}
					ariaLabel={$i18n.t('Notify this device')}
					bind:state={on}
					disabled={busy}
					on:change={toggle}
				/>
			</UserSettingRow>
		{/if}

		{#if status === 'on'}
			<div>
				<button
					type="button"
					class="inline-flex items-center gap-2 rounded-lg border border-base-200 px-3 py-1.5 text-xs text-base-800 transition-colors hover:bg-base-100 disabled:opacity-50 dark:border-base-800 dark:text-base-200 dark:hover:bg-base-900"
					disabled={testing}
					on:click={sendTest}
				>
					{#if testing}<Spinner className="size-3.5" />{/if}
					{$i18n.t('Send test notification')}
				</button>
			</div>
		{/if}

		<div>
			<h4 class="mb-1 text-[0.6875rem] font-medium text-base-600 dark:text-base-400">
				{$i18n.t('Registered devices')}
			</h4>
			{#if devices.length === 0}
				<p class="text-[0.6875rem] text-base-400 dark:text-base-600">
					{$i18n.t('No devices are registered yet.')}
				</p>
			{:else}
				<ul class="flex flex-col divide-y divide-base-100 dark:divide-base-900">
					{#each devices as device (device.id)}
						<li class="py-1.5 text-xs">
							<div class="text-base-800 dark:text-base-200"><bdi>{deviceName(device)}</bdi></div>
							<div class="mt-0.5 text-[0.6875rem] text-base-400 dark:text-base-600">
								{#if device.last_success_at}
									{$i18n.t('Last delivered')}: <bdi>{time(device.last_success_at)}</bdi>
								{:else}
									{$i18n.t('Nothing delivered yet')}
								{/if}
							</div>
							{#if device.last_failure_at && (!device.last_success_at || device.last_failure_at > device.last_success_at)}
								<div class="text-[0.6875rem] text-amber-700 dark:text-amber-400">
									{$i18n.t('Last failure')}: <bdi>{time(device.last_failure_at)}</bdi>
									{#if device.last_error}
										<code dir="ltr" class="ms-1 break-all [unicode-bidi:isolate]"
											>{device.last_error}</code
										>
									{/if}
								</div>
							{/if}
						</li>
					{/each}
				</ul>
			{/if}
		</div>

		<div>
			<h4 class="mb-1 text-[0.6875rem] font-medium text-base-600 dark:text-base-400">
				{$i18n.t('Recent delivery problems')}
			</h4>
			{#if problems.length === 0}
				<p class="text-[0.6875rem] text-base-400 dark:text-base-600">
					{$i18n.t('No delivery problems.')}
				</p>
			{:else}
				<ul class="flex flex-col divide-y divide-base-100 dark:divide-base-900">
					{#each problems as item (item.id)}
						<li class="py-1.5 text-xs">
							<div class="text-base-800 dark:text-base-200">
								<bdi
									>{item.title ||
										(item.kind === 'test'
											? $i18n.t('Test notification')
											: item.kind === 'chat'
												? $i18n.t('Reply ready')
												: $i18n.t('Reminder'))}</bdi
								>
							</div>
							<div class="mt-0.5 text-[0.6875rem] text-base-400 dark:text-base-600">
								<bdi>{time(item.created_at)}</bdi>
								·
								{item.status === 'no_device'
									? $i18n.t('No device was registered')
									: $i18n.t('Delivery failed')}
								{#if item.kind === 'reminder' && item.occurrence_at}
									· {$i18n.t('Reminder for')} <bdi>{time(item.occurrence_at)}</bdi>
								{/if}
							</div>
							{#if item.error}
								<code
									dir="ltr"
									class="mt-0.5 block break-all text-[0.6875rem] text-amber-700 [unicode-bidi:isolate] dark:text-amber-400"
									>{item.error}</code
								>
							{/if}
						</li>
					{/each}
				</ul>
			{/if}
		</div>
	</UserSettingSection>
{/if}
