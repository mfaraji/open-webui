import { expect, test } from '@playwright/test';

import { mockApp, ready, REGULAR } from './fixtures';

/** The chat header, the composer's type size and its placeholder stay readable on phone and desktop. */
for (const locale of ['en-US', 'fa-IR'] as const) {
	test(`chat header, composer size and placeholder are readable (${locale})`, async ({
		page
	}, info) => {
		await mockApp(page, { locale });
		await page.goto(`/c/${REGULAR}`);
		await ready(page);
		await expect(page.locator('#messages-container')).toContainText(/\S/);

		// Where the header floats over the conversation (the phone's title bar) it is opaque, so text
		// scrolling underneath never shows through. Desktop's tab strip sits above the conversation instead.
		const header = page.locator('.dana-navbar-bg');
		if (await header.isVisible()) {
			const alpha = await header.evaluate((el) => {
				const parts = getComputedStyle(el)
					.backgroundColor.match(/[\d.]+/g)!
					.map(Number);
				return parts.length > 3 ? parts[parts.length - 1] : 1;
			});
			expect(alpha).toBeGreaterThanOrEqual(0.9);
		} else {
			const overlap = await page
				.locator('nav')
				.first()
				.evaluate((el) => parseFloat(getComputedStyle(el).marginBottom));
			expect(overlap).toBeGreaterThanOrEqual(0);
		}

		// The composer types at the messages' reading size.
		const editor = page.locator('#chat-input');
		const size = await editor.evaluate((el) => parseFloat(getComputedStyle(el).fontSize));
		expect(size).toBeGreaterThanOrEqual(
			locale === 'en-US' && info.project.name.includes('mobile') ? 17 : 16
		);

		// The empty composer's placeholder is a clearly lighter gray than typed text.
		const colors = await editor.evaluate((el) => {
			const p = el.querySelector('p.is-editor-empty') ?? el.querySelector('p')!;
			return {
				text: getComputedStyle(el).color,
				placeholder: getComputedStyle(p, '::before').color
			};
		});
		expect(colors.placeholder).not.toBe(colors.text);
		const lum = (c: string) => {
			const [r, g, b] = c
				.match(/[\d.]+/g)!
				.slice(0, 3)
				.map(Number);
			return 0.2126 * r + 0.7152 * g + 0.0722 * b;
		};
		expect(Math.abs(lum(colors.placeholder) - lum(colors.text))).toBeGreaterThan(80);

		await page.screenshot({
			path: `${process.env.DANA_OUTPUT_DIR ?? '.'}/readability-${info.project.name}-${locale}.png`
		});
	});
}
