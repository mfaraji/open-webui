// @ts-nocheck -- compiled by the Playwright runner image, whose @playwright/test types are not installed in the app.
//
// iPhone and iPad never fire beforeinstallprompt, so the install card shows the Home Screen
// steps instead (Safari and Chrome on iOS alike). Android keeps the Install button.
import { expect, test } from '@playwright/test';

import { mockApp, ready } from './fixtures';

const SAFARI =
	'Mozilla/5.0 (iPhone; CPU iPhone OS 18_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.2 Mobile/15E148 Safari/604.1';
const CHROME_IOS =
	'Mozilla/5.0 (iPhone; CPU iPhone OS 18_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) CriOS/131.0.6778.73 Mobile/15E148 Safari/604.1';

for (const [browser, ua] of [
	['Safari', SAFARI],
	['Chrome', CHROME_IOS]
] as const) {
	test.describe(`iPhone ${browser}`, () => {
		test.use({ userAgent: ua, viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });

		test(`shows the Home Screen steps in Persian (${browser})`, async ({ page }) => {
			await mockApp(page, { locale: 'fa-IR' });
			await page.goto('/');
			await ready(page);
			const card = page.getByRole('dialog', { name: 'نصب دانا' });
			await expect(card).toBeVisible({ timeout: 8000 });
			await expect(card).toContainText('روی «اشتراک‌گذاری»');
			await expect(card).toContainText('افزودن به صفحهٔ اصلی');
			await expect(card.getByRole('button', { name: 'نصب', exact: true })).toHaveCount(0);
			await page.screenshot({ path: `/e2e/specs/screenshots/install-ios-${browser}-fa.png` });

			// "Got it" hides it for a week, across reloads.
			await card.getByRole('button', { name: 'متوجه شدم' }).click();
			await expect(card).toHaveCount(0);
			await page.reload();
			await ready(page);
			await page.waitForTimeout(5000);
			await expect(page.getByRole('dialog', { name: 'نصب دانا' })).toHaveCount(0);
		});
	});
}

test.describe('iPhone, English', () => {
	test.use({ userAgent: SAFARI, viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });
	test('shows the steps in English', async ({ page }) => {
		await mockApp(page, { locale: 'en-US' });
		await page.goto('/');
		await ready(page);
		const card = page.getByRole('dialog', { name: 'Install Dana' });
		await expect(card).toBeVisible({ timeout: 8000 });
		await expect(card).toContainText('Tap Share');
		await expect(card).toContainText('“Add to Home Screen”');
		await page.screenshot({ path: '/e2e/specs/screenshots/install-ios-en.png' });
	});
});

test.describe('installed iPhone app', () => {
	test.use({ userAgent: SAFARI, viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });
	test('no card once Dana runs from the Home Screen', async ({ page }) => {
		await page.addInitScript(() => Object.defineProperty(navigator, 'standalone', { get: () => true }));
		await mockApp(page, { locale: 'fa-IR' });
		await page.goto('/');
		await ready(page);
		await page.waitForTimeout(5500);
		await expect(page.getByRole('dialog', { name: 'نصب دانا' })).toHaveCount(0);
	});
});

test.describe('Android', () => {
	test.use({
		userAgent:
			'Mozilla/5.0 (Linux; Android 15; Pixel 9) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36',
		viewport: { width: 412, height: 915 },
		hasTouch: true,
		isMobile: true
	});
	test('keeps the Install button, and only when the browser offers install', async ({ page }) => {
		await mockApp(page, { locale: 'fa-IR' });
		await page.goto('/');
		await ready(page);
		await page.waitForTimeout(5500);
		await expect(page.getByRole('dialog', { name: 'نصب دانا' })).toHaveCount(0); // no event yet
		await page.evaluate(() => {
			const event = new Event('beforeinstallprompt', { cancelable: true });
			Object.assign(event, { prompt: async () => {}, userChoice: Promise.resolve({ outcome: 'dismissed', platform: 'web' }) });
			window.dispatchEvent(event);
		});
		const card = page.getByRole('dialog', { name: 'نصب دانا' });
		await expect(card).toBeVisible();
		await expect(card.getByRole('button', { name: 'نصب', exact: true })).toBeVisible();
		await expect(card).not.toContainText('اشتراک‌گذاری');
	});
});
