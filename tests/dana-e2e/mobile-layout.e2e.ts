// @ts-nocheck -- runs in the Playwright runner, whose @playwright/test types are not installed in the app.
//
// Phone layout geometry: the composer stays above the tab bar and inside the screen, the header
// does not sit on the greeting, the composer is one row, controls have 44px hit areas, nothing
// scrolls sideways, and Persian (RTL) mirrors English. Every /api request is mocked.
//
//   npx vite dev --host 127.0.0.1 --port 5191   # from the repo root
//   DANA_BASE_URL=http://127.0.0.1:5191 playwright test mobile-layout.e2e.ts   # this spec only
//
// Screenshots go to tests/dana-e2e/screenshots (git-ignored) or DANA_SHOTS.
import { expect, test } from '@playwright/test';

import { mockApp, ready, REGULAR, PRIMARY } from './fixtures';

const SHOTS = process.env.DANA_SHOTS ?? 'screenshots';
const SIZES = [
	{ width: 320, height: 568 },
	{ width: 375, height: 667 },
	{ width: 390, height: 844 }
];
const TOUCH = 44;

/** Rectangles and checks run inside the page. */
const measure = (page) =>
	page.evaluate((TOUCH) => {
		const rect = (el) => {
			if (!el) return null;
			const r = el.getBoundingClientRect();
			return { top: r.top, bottom: r.bottom, left: r.left, right: r.right, width: r.width, height: r.height };
		};
		const visible = (el) => {
			const r = el.getBoundingClientRect();
			const cs = getComputedStyle(el);
			return r.width > 0 && r.height > 0 && cs.visibility !== 'hidden' && cs.display !== 'none';
		};
		const q = (sel) => [...document.querySelectorAll(sel)].find(visible) ?? null;
		const header = [...document.querySelectorAll('nav.sticky .dana-topbar-button, nav.sticky .dana-topbar-title')]
			.filter(visible)
			.map(rect);
		const headerBottom = header.length ? Math.max(...header.map((r) => r.bottom)) : 0;

		// A control's hit area is the 44px box around its centre: the four edge midpoints of that box
		// must land on the control (or something inside it).
		const small = [];
		const scopes = ['nav.sticky', '#message-input-container', '.dana-tabbar'];
		for (const scope of scopes) {
			for (const el of document.querySelectorAll(`${scope} button, ${scope} [role='tab']`)) {
				if (!visible(el) || el.closest('[aria-hidden="true"]') || el.closest('#chat-input')) continue;
				const r = el.getBoundingClientRect();
				const cx = r.left + r.width / 2;
				const cy = r.top + r.height / 2;
				const half = TOUCH / 2 - 1;
				const probes = [
					[cx - half, cy],
					[cx + half, cy],
					[cx, cy - half],
					[cx, cy + half]
				].filter(([x, y]) => x >= 0 && y >= 0 && x < innerWidth && y < innerHeight);
				const miss = probes.filter(([x, y]) => {
					const hit = document.elementFromPoint(x, y);
					return !(hit && (el === hit || el.contains(hit) || hit.contains(el)));
				});
				if (miss.length) {
					small.push(
						`${el.id || el.getAttribute('aria-label') || el.className.toString().slice(0, 40)} ${Math.round(r.width)}x${Math.round(r.height)}`
					);
				}
			}
		}
		const card = q('#message-input-container');
		return {
			scrollW: document.documentElement.scrollWidth,
			innerW: innerWidth,
			innerH: innerHeight,
			headerBottom,
			h1: rect(q('h1.dana-welcome-heading')),
			card: rect(card),
			tabbar: rect(q('.dana-tabbar')),
			plus: rect(q('#input-menu-button')),
			mic: rect(q('#voice-input-button')),
			send: rect(q('#send-message-button')),
			voice: !!q('button[aria-label="Voice mode"], button[aria-label="گفت‌وگوی صوتی"]'),
			suggestions: [...document.querySelectorAll('.dana-suggestions .dana-suggestion')].filter(visible).length,
			shortcuts: document.querySelectorAll('.dana-shortcuts').length,
			emptyGroup: [...document.querySelectorAll('.dana-model-group')].filter(visible).length,
			small
		};
	}, TOUCH);

for (const size of SIZES) {
	for (const locale of ['en-US', 'fa-IR']) {
		for (const scheme of ['light', 'dark']) {
			for (const touch of [true, false]) {
				const name = `${size.width}x${size.height} ${locale} ${scheme} ${touch ? 'touch' : 'mouse'}`;
				test.describe(name, () => {
					// One project is enough: each case sets its own phone viewport.
					test.beforeEach(({}, info) => {
						test.skip(info.project.name === 'desktop', 'sets its own phone viewport');
					});
					test.use({
						viewport: size,
						hasTouch: touch,
						isMobile: touch,
						colorScheme: scheme
					});

					const tag = `${size.width}x${size.height}-${locale}-${scheme}-${touch ? 'touch' : 'mouse'}`;

					test('new chat', async ({ page }) => {
						await mockApp(page, { locale, history: true });
						await page.goto('/');
						await ready(page);
						await page.waitForSelector('#message-input-container');
						await page.waitForTimeout(500); // starters fade in
						const m = await measure(page);
						await page.screenshot({ path: `${SHOTS}/mobile-new-${tag}.png` });

						expect(m.scrollW, 'no horizontal overflow').toBeLessThanOrEqual(m.innerW);
						expect(m.tabbar, 'tab bar shown').not.toBeNull();
						// Composer fully on screen and above the tab bar.
						expect(m.card.bottom).toBeLessThanOrEqual(m.tabbar.top + 0.5);
						expect(m.card.top).toBeGreaterThanOrEqual(m.headerBottom - 0.5);
						// Header does not overlap the greeting.
						if (m.h1) expect(m.h1.top).toBeGreaterThanOrEqual(m.headerBottom - 0.5);
						if (m.h1) expect(m.h1.bottom).toBeLessThanOrEqual(m.card.top + 0.5);
						// One row: +, field, mic, send share a line.
						expect(m.card.height, 'single composer row').toBeLessThanOrEqual(76);
						for (const control of [m.plus, m.mic, m.send]) {
							expect(control).not.toBeNull();
							expect(control.top).toBeGreaterThanOrEqual(m.card.top - 0.5);
							expect(control.bottom).toBeLessThanOrEqual(m.card.bottom + 0.5);
						}
						expect(Math.abs(m.plus.top - m.send.top)).toBeLessThanOrEqual(6);
						// RTL parity: + sits at the inline-start edge.
						if (locale === 'fa-IR') expect(m.plus.left).toBeGreaterThan(m.send.left);
						else expect(m.plus.left).toBeLessThan(m.send.left);
						expect(m.suggestions).toBeLessThanOrEqual(2);
						expect(m.shortcuts).toBe(0);
						expect(m.voice, 'voice mode hidden').toBe(false);
						expect(m.emptyGroup).toBe(0);
						expect(m.small, 'controls below a 44px hit area').toEqual([]);
					});

					test('existing chat', async ({ page }) => {
						await mockApp(page, { locale, history: true });
						await page.goto(`/c/${REGULAR}`);
						await ready(page);
						await page.waitForSelector('#message-input-container');
						await page.waitForTimeout(300);
						const m = await measure(page);
						await page.screenshot({ path: `${SHOTS}/mobile-chat-${tag}.png` });
						expect(m.scrollW).toBeLessThanOrEqual(m.innerW);
						expect(m.card.bottom).toBeLessThanOrEqual(m.tabbar.top + 0.5);
						expect(m.card.height).toBeLessThanOrEqual(76);
						expect(m.small, 'controls below a 44px hit area').toEqual([]);
					});

					test('assistant chat has no model control', async ({ page }) => {
						await mockApp(page, { locale, history: true });
						await page.goto(`/c/${PRIMARY}`);
						await ready(page);
						await page.waitForSelector('#message-input-container');
						await page.waitForTimeout(300);
						const m = await measure(page);
						await page.screenshot({ path: `${SHOTS}/mobile-agent-${tag}.png` });
						expect(m.scrollW).toBeLessThanOrEqual(m.innerW);
						expect(m.emptyGroup, 'no empty bordered model control').toBe(0);
						expect(
							await page.evaluate(() => document.querySelectorAll('.dana-model-group').length)
						).toBe(0);
						expect(m.card.bottom).toBeLessThanOrEqual(m.tabbar.top + 0.5);
						expect(m.small, 'controls below a 44px hit area').toEqual([]);
					});

					if (size.height === 568 && touch) {
						test('keyboard open keeps the composer on screen', async ({ page }) => {
							await mockApp(page, { locale, history: true });
							await page.goto('/');
							await ready(page);
							await page.waitForSelector('#chat-input');
							await page.locator('#chat-input').tap();
							// Emulate a resizing keyboard (Android with resizes-content).
							await page.setViewportSize({ width: size.width, height: 300 });
							await page.waitForTimeout(400);
							const m = await measure(page);
							await page.screenshot({ path: `${SHOTS}/mobile-keyboard-${tag}.png` });
							expect(m.tabbar, 'tab bar steps aside while typing').toBeNull();
							expect(m.card.bottom).toBeLessThanOrEqual(m.innerH + 0.5);
							expect(m.card.top).toBeGreaterThanOrEqual(m.headerBottom - 0.5);
							expect(m.scrollW).toBeLessThanOrEqual(m.innerW);
						});
					}

					if (size.width === 375 && touch) {
						test('the + menu opens the model sheet', async ({ page }) => {
							await mockApp(page, { locale, history: true });
							await page.goto('/');
							await ready(page);
							await page.locator('#input-menu-button').tap();
							const row = page.locator('#dana-model-row');
							await expect(row).toBeVisible();
							await expect(row).toContainText('GPT Mini');
							const box = await row.boundingBox();
							expect(box.height).toBeGreaterThanOrEqual(TOUCH);
							await page.screenshot({ path: `${SHOTS}/mobile-plusmenu-${tag}.png` });
							await row.tap();
							await expect(page.getByRole('listbox')).toBeVisible();
							await page.screenshot({ path: `${SHOTS}/mobile-modelsheet-${tag}.png` });
						});
					}
				});
			}
		}
	}
}
