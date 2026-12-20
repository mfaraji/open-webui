import { danaToken } from '$dana/lib/auth';
/**
 * Phone (Web Push) notifications for calendar reminders.
 *
 * The service worker is `/push-sw.js` (static/push-sw.js): push-only, no caching. Subscribing must
 * start from a user gesture; `resync()` never asks for permission.
 */
import {
	deletePushSubscription,
	getPushConfig,
	savePushSubscription,
	type PushConfig,
	type PushSubscriptionPayload
} from '$dana/lib/apis/push';

export const PUSH_SW_URL = '/push-sw.js';

export type PushUnsupportedReason = 'ios-needs-home-screen' | 'unsupported';

export type PushStatus =
	| 'unsupported'
	| 'ios-needs-home-screen'
	| 'blocked'
	| 'disabled-by-server'
	| 'off'
	| 'on';

type NavLike = {
	userAgent?: string;
	platform?: string;
	maxTouchPoints?: number;
	standalone?: boolean;
};

/** base64url (VAPID public key) to the bytes `pushManager.subscribe` wants. */
export const urlBase64ToUint8Array = (value: string): Uint8Array => {
	const padding = '='.repeat((4 - (value.length % 4)) % 4);
	const base64 = (value + padding).replace(/-/g, '+').replace(/_/g, '/');
	const raw = atob(base64);
	const bytes = new Uint8Array(raw.length);
	for (let i = 0; i < raw.length; i++) bytes[i] = raw.charCodeAt(i);
	return bytes;
};

/** ArrayBuffer (from `PushSubscription.getKey`) to unpadded base64url. */
export const bufferToBase64Url = (buffer: ArrayBuffer | null): string => {
	if (!buffer) return '';
	let binary = '';
	for (const byte of new Uint8Array(buffer)) binary += String.fromCharCode(byte);
	return btoa(binary).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
};

/** iPhone, iPad and iPadOS (which reports as "MacIntel" with a touch screen). */
export const isIOS = (nav: NavLike): boolean => {
	const ua = nav.userAgent ?? '';
	if (/iPad|iPhone|iPod/.test(ua)) return true;
	return nav.platform === 'MacIntel' && (nav.maxTouchPoints ?? 0) > 1;
};

export const isStandalone = (nav: NavLike, displayModeStandalone: boolean): boolean =>
	displayModeStandalone || nav.standalone === true;

/** Why push cannot work here, or null when the browser can do it. */
export const getUnsupportedReason = (
	env: {
		hasServiceWorker: boolean;
		hasPushManager: boolean;
		hasNotification: boolean;
	},
	nav: NavLike,
	displayModeStandalone: boolean
): PushUnsupportedReason | null => {
	// iOS only exposes the push APIs to a Home Screen web app, so check that first.
	if (isIOS(nav) && !isStandalone(nav, displayModeStandalone)) return 'ios-needs-home-screen';
	if (!env.hasServiceWorker || !env.hasPushManager || !env.hasNotification) return 'unsupported';
	return null;
};

export const getPushUnsupportedReason = (): PushUnsupportedReason | null => {
	if (typeof window === 'undefined' || typeof navigator === 'undefined') return 'unsupported';
	return getUnsupportedReason(
		{
			hasServiceWorker: 'serviceWorker' in navigator,
			hasPushManager: 'PushManager' in window,
			hasNotification: 'Notification' in window
		},
		navigator as unknown as NavLike,
		typeof window.matchMedia === 'function' &&
			window.matchMedia('(display-mode: standalone)').matches
	);
};

export const isPushSupported = (): boolean => getPushUnsupportedReason() === null;

/** Our registration of the push worker, if it exists. */
const getRegistration = async (): Promise<ServiceWorkerRegistration | undefined> => {
	const registrations = await navigator.serviceWorker.getRegistrations();
	return registrations.find(isPushWorkerRegistration);
};

/** True for the push worker, so `unregisterServiceWorkers` in the root layout can keep it. */
export const isPushWorkerRegistration = (registration: ServiceWorkerRegistration): boolean => {
	const worker = registration.active ?? registration.installing ?? registration.waiting;
	return !!worker && worker.scriptURL.endsWith(PUSH_SW_URL);
};

const toPayload = (subscription: PushSubscription): PushSubscriptionPayload => {
	const json = subscription.toJSON();
	return {
		endpoint: subscription.endpoint,
		keys: {
			p256dh: json.keys?.p256dh ?? bufferToBase64Url(subscription.getKey('p256dh')),
			auth: json.keys?.auth ?? bufferToBase64Url(subscription.getKey('auth'))
		},
		user_agent: navigator.userAgent || null
	};
};

/** Current state of push on this device. Never prompts. */
export const getStatus = async (
	token: string = danaToken(),
	knownConfig?: PushConfig | null
): Promise<PushStatus> => {
	const reason = getPushUnsupportedReason();
	if (reason) return reason;

	const config = knownConfig ?? (await getPushConfig(token).catch(() => null));
	if (!config?.enabled || !config.public_key) return 'disabled-by-server';

	if (Notification.permission === 'denied') return 'blocked';
	if (Notification.permission !== 'granted') return 'off';

	const registration = await getRegistration();
	const subscription = await registration?.pushManager.getSubscription();
	return subscription ? 'on' : 'off';
};

/** The subscription's endpoint on this device, or null. */
export const getCurrentEndpoint = async (): Promise<string | null> => {
	if (!isPushSupported()) return null;
	const registration = await getRegistration();
	return (await registration?.pushManager.getSubscription())?.endpoint ?? null;
};

/**
 * Ask permission, register the worker, subscribe and tell the server.
 * Call directly from a click handler; browsers reject the permission prompt otherwise.
 * Returns the resulting status; throws on server errors.
 */
export const enable = async (token: string = danaToken()): Promise<PushStatus> => {
	const reason = getPushUnsupportedReason();
	if (reason) return reason;

	// Request first and synchronously with the gesture; awaiting the network before it can lose the gesture.
	const permission = await Notification.requestPermission();
	if (permission === 'denied') return 'blocked';
	if (permission !== 'granted') return 'off';

	const config = await getPushConfig(token);
	if (!config.enabled || !config.public_key) return 'disabled-by-server';

	await navigator.serviceWorker.register(PUSH_SW_URL, { scope: '/' });
	const registration = await navigator.serviceWorker.ready;

	let subscription = await registration.pushManager.getSubscription();
	if (!subscription) {
		subscription = await registration.pushManager.subscribe({
			userVisibleOnly: true,
			applicationServerKey: urlBase64ToUint8Array(config.public_key) as BufferSource
		});
	}
	await savePushSubscription(token, toPayload(subscription));
	return 'on';
};

/** Unsubscribe this device and remove it on the server. */
export const disable = async (token: string = danaToken()): Promise<void> => {
	if (!isPushSupported()) return;
	const registration = await getRegistration();
	const subscription = await registration?.pushManager.getSubscription();
	if (!subscription) return;

	const endpoint = subscription.endpoint;
	await subscription.unsubscribe();
	await deletePushSubscription(token, endpoint);
};

let resynced = false;

/**
 * Re-send an existing subscription to the server (it may have been rotated or the row lost).
 * Cheap, silent and never prompts: does nothing unless permission is already granted and a
 * subscription exists. Safe to call more than once; only the first call per page load does work
 * unless `force` is set.
 */
export const resync = async (token: string = danaToken(), force = false): Promise<void> => {
	if (!token || (resynced && !force)) return;
	if (!isPushSupported() || Notification.permission !== 'granted') return;
	resynced = true;

	try {
		const registration = await getRegistration();
		const subscription = await registration?.pushManager.getSubscription();
		if (!subscription) return;
		await savePushSubscription(token, toPayload(subscription));
	} catch (error) {
		resynced = false;
		console.warn('Push subscription sync failed', error);
	}
};

/** Whether the user is looking at this page: shown, and (where the browser can tell) its window has focus. */
export const isPageInFront = (doc: Pick<Document, 'visibilityState' | 'hasFocus'>): boolean =>
	doc.visibilityState === 'visible' && (typeof doc.hasFocus !== 'function' || doc.hasFocus());
