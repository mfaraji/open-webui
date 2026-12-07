// @ts-nocheck -- runs in the Playwright image (see genui.e2e.ts); its types are not installed in the app.
import { defineConfig, devices } from '@playwright/test';

// The app under test is a Vite dev server on the host (dev-only /genui-playground route).
const baseURL = process.env.GENUI_BASE_URL ?? 'http://127.0.0.1:5180';

export default defineConfig({
	testDir: '.',
	testMatch: '*.e2e.ts',
	outputDir: process.env.GENUI_OUTPUT_DIR ?? '/tmp/genui-e2e-results',
	timeout: 60_000,
	expect: { timeout: 15_000 },
	retries: 0,
	workers: 2,
	reporter: [['list']],
	use: { baseURL, trace: 'retain-on-failure' },
	projects: [
		{ name: 'desktop', use: { ...devices['Desktop Chrome'], viewport: { width: 1280, height: 900 } } },
		{ name: 'mobile', use: { ...devices['Pixel 7'] } }
	]
});
