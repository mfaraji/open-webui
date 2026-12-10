import { expect, test } from '@playwright/test';

import { mockApp, ready, REGULAR } from './fixtures';

test.skip(({ isMobile }) => !isMobile, 'phone only');

/** On a phone the first tap on Send sends: the composer keeps focus, so the keyboard stays up and
 *  nothing (the keyboard, the tab bar) moves under the finger between the tap and the click. */
test('one tap on Send sends and keeps the composer focused', async ({ page }) => {
	await mockApp(page);
	let sent = 0;
	await page.route('**/api/chat/completions', (route) => {
		sent += 1;
		return route.fulfill({
			status: 200,
			contentType: 'application/json',
			body: JSON.stringify({ status: true, task_id: 't1' })
		});
	});
	await page.goto(`/c/${REGULAR}`);
	await ready(page);
	const editor = page.locator('#chat-input');
	await editor.tap();
	await page.keyboard.type('Is it okay to go outside?');
	await expect(page.locator('.dana-tabbar')).toBeHidden();

	const send = page.locator('#send-message-button');
	const before = await send.boundingBox();
	await send.tap();
	await page.waitForTimeout(300);

	expect(sent).toBe(1);
	// Focus never left the composer, so the tab bar did not come back and shift the layout.
	expect(await page.evaluate(() => !!document.activeElement?.closest('#chat-input'))).toBe(true);
	await expect(page.locator('.dana-tabbar')).toBeHidden();
	expect(before).not.toBeNull();
});
