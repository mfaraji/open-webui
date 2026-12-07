// @ts-nocheck -- compiled by the Playwright runner image (tests/genui-e2e/Dockerfile), whose
// @playwright/test types are not installed in the app; the app's svelte-check would only report missing modules.
import { test } from '@playwright/test';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';

// Visual review aid, not an assertion suite: GENUI_SCREENSHOTS=1 writes PNGs to $GENUI_SHOTS_DIR.
const enabled = process.env.GENUI_SCREENSHOTS === '1';
const dir = process.env.GENUI_SHOTS_DIR ?? '/tmp/genui-shots';
const appConfig = JSON.parse(readFileSync(join(__dirname, 'app-config.json'), 'utf8'));
const policy = {
	enabled: true,
	components: null,
	limits: {},
	actions: { prompt: 'fill', link: 'confirm', copy: true, forms: true },
	resources: { images: 'https', domains: [] }
};

for (const fixture of ['weather', 'mixed', 'invalid', 'toolref']) {
	for (const theme of ['light', 'dark']) {
		test(`screenshot ${fixture} ${theme}`, async ({ page }, info) => {
			test.skip(!enabled, 'screenshots disabled');
			await page.route('**/api/**', (route) => route.fulfill({ status: 404, json: {} }));
			await page.route('**/api/config', (route) => route.fulfill({ json: appConfig }));
			await page.route('**/api/v1/genui/config', (route) => route.fulfill({ json: policy }));
			const viewport = page.viewportSize()!;
			await page.setViewportSize({ width: viewport.width, height: 4200 });
			await page.goto(`/genui-playground?fixture=${fixture}`);
			await page.waitForFunction(() => (window as any).__genuiDone === true);
			await page.evaluate((dark) => {
				document.documentElement.classList.toggle('dark', dark);
				document.documentElement.classList.toggle('light', !dark);
			}, theme === 'dark');
			await page.waitForTimeout(1500);
			const sections = page.locator('section.genui-root');
			for (let i = 0; i < (await sections.count()); i++) {
				await sections.nth(i).screenshot({ path: `${dir}/${fixture}-${i}-${theme}-${info.project.name}.png` });
			}
		});
	}
}
