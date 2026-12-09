// @ts-nocheck -- runs in the Playwright image (tests/genui-e2e/Dockerfile); its types are not installed in the app.
//
// Browser tests for the conversational navigation (sidebar shortcut and group, phone tab bar,
// Ongoing work, result cards). Every /api request is mocked, so no backend or model is needed.
//
//   npx vite dev --host 127.0.0.1 --port 5181          # from the repo root
//   docker run --rm --network host -e DANA_BASE_URL=http://127.0.0.1:5181 \
//     -v "$PWD/tests/dana-e2e:/e2e/specs" genui-e2e --config specs/playwright.config.ts
//
// (the image is built from tests/genui-e2e/Dockerfile; screenshots land in tests/dana-e2e/screenshots)
import { defineConfig, devices } from '@playwright/test';

const baseURL = process.env.DANA_BASE_URL ?? 'http://127.0.0.1:5181';

export default defineConfig({
	testDir: '.',
	testMatch: '*.e2e.ts',
	outputDir: process.env.DANA_OUTPUT_DIR ?? '/tmp/dana-e2e-results',
	timeout: 60_000,
	expect: { timeout: 15_000 },
	retries: 0,
	workers: 2,
	reporter: [['list']],
	use: { baseURL, trace: 'retain-on-failure', screenshot: 'only-on-failure' },
	projects: [
		{ name: 'desktop', use: { ...devices['Desktop Chrome'], viewport: { width: 1280, height: 900 } } },
		{ name: 'mobile', use: { ...devices['Pixel 7'] } }
	]
});
