/* Dana push-only service worker. Served from /push-sw.js with scope "/".
 * It handles Web Push and notification clicks only: no fetch handler and no caching,
 * so it can never serve stale app files or interfere with navigation. */

const ICON = '/static/web-app-manifest-192x192.png';
const FALLBACK_TITLE = 'Dana | دانا';

self.addEventListener('install', () => {
	self.skipWaiting();
});

self.addEventListener('activate', (event) => {
	event.waitUntil(self.clients.claim());
});

const parsePayload = (event) => {
	if (!event.data) return {};
	try {
		const value = event.data.json();
		return value && typeof value === 'object' ? value : {};
	} catch {
		try {
			return { body: event.data.text() };
		} catch {
			return {};
		}
	}
};

// Same-origin paths only, so a payload can never send a click to another site.
const safeUrl = (value) => {
	try {
		const url = new URL(value || '/', self.location.origin);
		return url.origin === self.location.origin ? url.href : self.location.origin + '/';
	} catch {
		return self.location.origin + '/';
	}
};

self.addEventListener('push', (event) => {
	const payload = parsePayload(event);
	const title = typeof payload.title === 'string' && payload.title ? payload.title : FALLBACK_TITLE;
	const options = {
		body: typeof payload.body === 'string' ? payload.body : '',
		icon: ICON,
		lang: typeof payload.lang === 'string' ? payload.lang : undefined,
		dir: 'auto',
		renotify: true,
		// A tag is required for renotify; fall back to a shared one for malformed payloads.
		tag: typeof payload.tag === 'string' && payload.tag ? payload.tag : 'dana-notification',
		data: { url: safeUrl(payload.url), ...(payload.data && typeof payload.data === 'object' ? payload.data : {}) }
	};
	// Always show something: iOS revokes the subscription after a push that shows nothing.
	event.waitUntil(self.registration.showNotification(title, options));
});

self.addEventListener('notificationclick', (event) => {
	event.notification.close();
	const target = safeUrl(event.notification.data && event.notification.data.url);

	event.waitUntil(
		(async () => {
			const windows = await self.clients.matchAll({ type: 'window', includeUncontrolled: true });
			for (const client of windows) {
				if (new URL(client.url).origin !== self.location.origin) continue;
				try {
					const focused = await client.focus();
					if ('navigate' in (focused || client)) {
						await (focused || client).navigate(target);
					}
					return;
				} catch {
					// Fall through to opening a new window.
				}
			}
			await self.clients.openWindow(target);
		})()
	);
});

// The service worker has no auth token, so it cannot re-register the subscription itself.
// Tell open pages; otherwise the page re-syncs on its next load.
self.addEventListener('pushsubscriptionchange', (event) => {
	event.waitUntil(
		(async () => {
			const windows = await self.clients.matchAll({ type: 'window', includeUncontrolled: true });
			for (const client of windows) client.postMessage({ type: 'dana-push-subscription-changed' });
		})()
	);
});
