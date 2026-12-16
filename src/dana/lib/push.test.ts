import { describe, expect, it } from 'vitest';

import {
	bufferToBase64Url,
	getUnsupportedReason,
	isIOS,
	isPageInFront,
	isStandalone,
	urlBase64ToUint8Array
} from '$dana/lib/push';
import { describeUserAgent, formatPushTime } from '$dana/lib/pushFormat';

const IPHONE_UA =
	'Mozilla/5.0 (iPhone; CPU iPhone OS 17_4 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Mobile/15E148 Safari/604.1';
const ANDROID_UA =
	'Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36';
const supported = { hasServiceWorker: true, hasPushManager: true, hasNotification: true };

describe('urlBase64ToUint8Array', () => {
	it('decodes unpadded base64url', () => {
		expect(Array.from(urlBase64ToUint8Array('AQID'))).toEqual([1, 2, 3]);
		expect(Array.from(urlBase64ToUint8Array('-_8'))).toEqual([251, 255]);
	});

	it('round-trips with bufferToBase64Url', () => {
		const bytes = Uint8Array.from([0, 250, 251, 252, 253, 254, 255, 1]);
		const encoded = bufferToBase64Url(bytes.buffer);
		expect(encoded).not.toMatch(/[+/=]/);
		expect(Array.from(urlBase64ToUint8Array(encoded))).toEqual(Array.from(bytes));
	});
});

describe('iOS detection', () => {
	it('recognises iPhone, iPad and iPadOS desktop mode', () => {
		expect(isIOS({ userAgent: IPHONE_UA })).toBe(true);
		expect(isIOS({ userAgent: 'Macintosh', platform: 'MacIntel', maxTouchPoints: 5 })).toBe(true);
		expect(isIOS({ userAgent: 'Macintosh', platform: 'MacIntel', maxTouchPoints: 0 })).toBe(false);
		expect(isIOS({ userAgent: ANDROID_UA })).toBe(false);
	});

	it('detects standalone via display-mode or navigator.standalone', () => {
		expect(isStandalone({}, true)).toBe(true);
		expect(isStandalone({ standalone: true }, false)).toBe(true);
		expect(isStandalone({ standalone: false }, false)).toBe(false);
	});
});

describe('getUnsupportedReason', () => {
	it('asks iOS Safari tabs to add the app to the Home Screen first', () => {
		expect(
			getUnsupportedReason({ ...supported, hasPushManager: false }, { userAgent: IPHONE_UA }, false)
		).toBe('ios-needs-home-screen');
		expect(getUnsupportedReason(supported, { userAgent: IPHONE_UA }, false)).toBe(
			'ios-needs-home-screen'
		);
	});

	it('allows an installed iOS app and normal browsers', () => {
		expect(getUnsupportedReason(supported, { userAgent: IPHONE_UA }, true)).toBeNull();
		expect(getUnsupportedReason(supported, { userAgent: ANDROID_UA }, false)).toBeNull();
	});

	it('reports missing APIs as unsupported', () => {
		expect(
			getUnsupportedReason(
				{ ...supported, hasPushManager: false },
				{ userAgent: ANDROID_UA },
				false
			)
		).toBe('unsupported');
	});
});

describe('push display helpers', () => {
	it('shortens user agents', () => {
		expect(describeUserAgent(IPHONE_UA)).toEqual({ browser: 'Safari', os: 'iPhone' });
		expect(describeUserAgent(ANDROID_UA)).toEqual({ browser: 'Chrome', os: 'Android' });
		expect(describeUserAgent(null)).toEqual({ browser: '', os: '' });
	});

	it('formats times with Persian digits in Persian and Latin digits in English', () => {
		const ts = 1767225600; // 2026-01-01T00:00:00Z
		expect(formatPushTime(ts, 'fa-IR')).toMatch(/[۰-۹]/);
		expect(formatPushTime(ts, 'en-US')).toMatch(/2026|2025/);
		expect(formatPushTime(null, 'en-US')).toBe('');
	});
});

describe('isPageInFront', () => {
	it('is in front only when shown and focused', () => {
		expect(isPageInFront({ visibilityState: 'visible', hasFocus: () => true })).toBe(true);
		expect(isPageInFront({ visibilityState: 'visible', hasFocus: () => false })).toBe(false);
		expect(isPageInFront({ visibilityState: 'hidden', hasFocus: () => true })).toBe(false);
	});
});
