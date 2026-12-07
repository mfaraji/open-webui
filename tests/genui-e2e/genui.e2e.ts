// @ts-nocheck -- compiled by the Playwright runner image (tests/genui-e2e/Dockerfile), whose
// @playwright/test types are not installed in the app; the app's svelte-check would only report missing modules.
import { expect, test, type Page } from '@playwright/test';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';

const appConfig = JSON.parse(readFileSync(join(__dirname, 'app-config.json'), 'utf8'));

const DEFAULT_POLICY = {
	enabled: true,
	components: null,
	limits: {},
	actions: { prompt: 'fill', link: 'confirm', copy: true, forms: true },
	resources: { images: 'https', domains: [] }
};

type Policy = typeof DEFAULT_POLICY;

/** Hermetic page: the app config and Generative UI policy are mocked, all other APIs 404. */
const open = async (page: Page, query: string, policy: Partial<Policy> = {}) => {
	await page.route('**/api/**', (route) => route.fulfill({ status: 404, json: { detail: 'mocked' } }));
	await page.route('**/api/config', (route) => route.fulfill({ json: appConfig }));
	await page.route('**/api/v1/genui/config', (route) =>
		route.fulfill({ json: { ...DEFAULT_POLICY, ...policy } })
	);
	// External images are never fetched from the network in tests.
	await page.route(/^https:\/\/(?!127\.0\.0\.1)/, (route) =>
		route.fulfill({ status: 200, contentType: 'image/png', body: Buffer.from(
				'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII=',
				'base64'
			) })
	);
	await page.goto(`/genui-playground?${query}`);
	await page.waitForFunction(() => (window as any).__genuiDone === true);
};

const messages = (page: Page) => page.evaluate(() => (window as any).__genuiMessages ?? []);
const blocks = (page: Page) => page.locator('section.genui-root');

test.describe('rendering', () => {
	test('renders a composed dashboard inline with the surrounding Markdown', async ({ page }) => {
		await open(page, 'fixture=weather');
		const block = blocks(page).first();
		await expect(block).toHaveAttribute('data-genui-state', 'ready');
		await expect(block.getByText('Tehran', { exact: true })).toBeVisible();
		await expect(block.locator('[data-genui-type="metric"]')).toHaveCount(4);
		await expect(block.getByText('42%')).toBeVisible();
		await expect(block.locator('canvas')).toHaveCount(1);
		// Prose before and after the block is ordinary Markdown.
		await expect(page.getByText("Here is today's weather in Tehran")).toBeVisible();
		await expect(page.getByText('Carry an umbrella after 18:00.')).toBeVisible();
		// Protocol syntax never shows.
		await expect(page.locator('#message')).not.toContainText('"v":');
	});

	test('switches views with local state', async ({ page }) => {
		await open(page, 'fixture=weather');
		const block = blocks(page).first();
		await expect(block.getByText('Temperature', { exact: true }).last()).toBeVisible();
		await block.getByRole('radio', { name: 'Rain chance' }).click();
		await expect(block.getByRole('radio', { name: 'Rain chance' })).toHaveAttribute('aria-checked', 'true');
		await expect(block.locator('[data-genui-type="chart"]')).toHaveCount(1);
		await expect(block.locator('[data-genui-type="chart"]')).toContainText('Rain chance');
	});

	test('shows a placeholder, never raw JSON, while a block streams', async ({ page }) => {
		await page.route('**/api/**', (route) => route.fulfill({ status: 404, json: {} }));
		await page.route('**/api/config', (route) => route.fulfill({ json: appConfig }));
		await page.route('**/api/v1/genui/config', (route) => route.fulfill({ json: DEFAULT_POLICY }));
		await page.goto('/genui-playground?fixture=weather&stream=1&chunk=40&interval=40');
		let sawPlaceholder = false;
		for (let i = 0; i < 400; i++) {
			const state = await page.evaluate(() => ({
				text: document.querySelector('#message')?.textContent ?? '',
				placeholder: !!document.querySelector('[data-genui-placeholder]'),
				done: (window as any).__genuiDone === true
			}));
			expect(state.text).not.toContain('"root"');
			expect(state.text).not.toContain('"v":');
			sawPlaceholder ||= state.placeholder;
			if (state.done) break;
			await page.waitForTimeout(25);
		}
		expect(sawPlaceholder).toBe(true);
		await expect(blocks(page).first()).toHaveAttribute('data-genui-state', 'ready');
	});

	test('renders every component family in one response', async ({ page }) => {
		await open(page, 'fixture=mixed');
		const block = blocks(page).first();
		await expect(block).toHaveAttribute('data-genui-state', 'ready');
		for (const type of ['table', 'progress', 'gauge', 'chart', 'timeline', 'calendar', 'kv', 'collapsible', 'carousel', 'code', 'diagram', 'form', 'badge', 'icon']) {
			await expect(block.locator(`[data-genui-type="${type}"]`).first(), type).toBeAttached();
		}
		await expect(block.getByRole('progressbar')).toBeVisible();
		await expect(block.getByRole('meter')).toBeVisible();
		await expect(block.getByRole('table').first()).toContainText('Model C');
		// Ordinary code fences outside the UI block are untouched.
		await expect(page.locator('#message')).toContainText('not a UI block');
		const outsideUI = await page.evaluate(() =>
			[...document.querySelectorAll('#message *')].some(
				(el) => el.children.length === 0 && el.textContent?.includes('not a UI block') && !el.closest('section.genui-root')
			)
		);
		expect(outsideUI).toBe(true);
	});

	test('sorts table columns', async ({ page }) => {
		await open(page, 'fixture=mixed');
		const table = blocks(page).locator('[data-genui-type="table"] table');
		const header = table.getByRole('button', { name: /Price/ });
		await header.click();
		const sortedHeader = table.locator('th[aria-sort]').filter({ hasText: 'Price' });
		await expect(sortedHeader).toHaveAttribute('aria-sort', /ascending|descending/);
		const firstCell = table.locator('tbody tr').first().locator('td').first();
		const direction = await sortedHeader.getAttribute('aria-sort');
		await expect(firstCell).toHaveText(direction === 'ascending' ? 'Model B' : 'Model C');
	});

	test('does not render UI nested inside Markdown', async ({ page }) => {
		await open(page, 'fixture=mixed');
		const block = blocks(page).first();
		await block.getByText('More details').click();
		await expect(block.getByText('best battery')).toBeVisible();
		await expect(block.getByText('nested must not render')).toHaveCount(0);
		await expect(page.locator('section.genui-root section.genui-root')).toHaveCount(0);
	});

	test('falls back gracefully for invalid blocks', async ({ page }) => {
		await open(page, 'fixture=invalid');
		await expect(blocks(page)).toHaveCount(3);
		await expect(blocks(page).nth(0)).toHaveAttribute('data-genui-state', 'error');
		await expect(blocks(page).nth(0)).toContainText("This view couldn't be displayed");
		await expect(blocks(page).nth(1)).toHaveAttribute('data-genui-state', 'error');
		await expect(blocks(page).nth(2)).toHaveAttribute('data-genui-state', 'ready');
		await expect(blocks(page).nth(2)).toContainText('Degraded to text');
		await expect(blocks(page).nth(2)).toContainText('Still here');
		await expect(page.getByText('The prose after the blocks is intact.')).toBeVisible();
	});

	test('binds data from tool results in the same message', async ({ page }) => {
		await open(page, 'fixture=toolref');
		const block = blocks(page).first();
		await expect(block).toHaveAttribute('data-genui-state', 'ready');
		await expect(block.getByText('Shiraz')).toBeVisible();
		await expect(block.locator('[data-genui-type="metric"]').first()).toContainText('24');
		await expect(block.locator('[data-genui-type="metric"]').nth(1)).toContainText('—');
		await expect(block.locator('canvas')).toHaveCount(1);
	});

	test('fits narrow screens without horizontal overflow', async ({ page }) => {
		await open(page, 'fixture=mixed');
		const overflow = await blocks(page)
			.first()
			.evaluate((el) => el.scrollWidth - el.clientWidth);
		expect(overflow).toBeLessThanOrEqual(1);
	});

	test('follows light and dark themes', async ({ page }) => {
		await open(page, 'fixture=weather');
		const surface = () =>
			blocks(page)
				.first()
				.evaluate((el) => getComputedStyle(el).getPropertyValue('--g-surface').trim());
		await page.evaluate(() => document.documentElement.classList.remove('dark'));
		const light = await surface();
		await page.evaluate(() => document.documentElement.classList.add('dark'));
		const dark = await surface();
		expect(light).not.toBe('');
		expect(dark).not.toBe(light);
	});
});

test.describe('interactions', () => {
	test('prompt buttons fill the composer and never send by default', async ({ page }) => {
		await open(page, 'fixture=weather');
		const block = blocks(page).first();
		await block.getByRole('button', { name: '7-day forecast' }).click();
		await block.getByRole('button', { name: 'Weather alerts' }).click();
		expect(await messages(page)).toEqual([
			{ type: 'input:prompt', text: 'Show the 7-day forecast for Tehran' },
			{ type: 'input:prompt', text: 'Are there weather alerts for Tehran today?' }
		]);
	});

	test('send-capable buttons confirm the exact text when the admin allows sending', async ({ page }) => {
		await open(page, 'fixture=weather', { actions: { ...DEFAULT_POLICY.actions, prompt: 'fill_or_send' } });
		await blocks(page).first().getByRole('button', { name: 'Weather alerts' }).click();
		const dialog = page.getByRole('dialog');
		await expect(dialog).toContainText('Are there weather alerts for Tehran today?');
		await dialog.getByRole('button', { name: 'Send' }).click();
		await expect.poll(() => messages(page)).toEqual([
			{ type: 'input:prompt:submit', text: 'Are there weather alerts for Tehran today?' }
		]);
	});

	test('forms interpolate local state into the prepared prompt', async ({ page }) => {
		await open(page, 'fixture=mixed');
		const form = blocks(page).locator('[data-genui-type="form"]');
		await form.getByLabel('Main use').selectOption('gaming');
		await form.getByRole('button', { name: 'Ask for a recommendation' }).click();
		await expect.poll(() => messages(page)).toEqual([
			{ type: 'input:prompt', text: 'Help me buy a laptop for gaming under $1500, delivered by 2026-12-03.' }
		]);
	});

	test('read-only views disable chat actions but keep local controls', async ({ page }) => {
		await open(page, 'fixture=weather&interactive=0');
		const block = blocks(page).first();
		await expect(block.getByRole('button', { name: '7-day forecast' })).toBeDisabled();
		await block.getByRole('radio', { name: 'Rain chance' }).click();
		await expect(block.getByRole('radio', { name: 'Rain chance' })).toHaveAttribute('aria-checked', 'true');
		expect(await messages(page)).toEqual([]);
	});

	test('the text view and disabled policy show readable text', async ({ page }) => {
		await open(page, 'fixture=weather');
		await blocks(page).first().getByRole('button', { name: 'View as text' }).click();
		await expect(blocks(page).first()).toHaveAttribute('data-genui-state', 'text');
		await expect(blocks(page).first()).toContainText('Now: 19 °C');

		await page.unrouteAll({ behavior: 'ignoreErrors' });
		await open(page, 'fixture=weather', { enabled: false });
		await expect(blocks(page).first()).toHaveAttribute('data-genui-state', 'text');
		await expect(blocks(page).first()).toContainText('Humidity: 42%');
		await expect(blocks(page).first().getByRole('button', { name: 'Show interactive view' })).toHaveCount(0);
	});
});

test.describe('security', () => {
	test('never executes markup or scripts from model output', async ({ page }) => {
		const dialogs: string[] = [];
		page.on('dialog', (dialog) => {
			dialogs.push(dialog.message());
			dialog.dismiss();
		});
		await open(page, 'fixture=malicious');
		const block = blocks(page).first();
		await expect(block).toHaveAttribute('data-genui-state', 'ready');
		await expect(block.getByText('<img src=x onerror="window.__pwned=1">', { exact: false })).toBeVisible();
		await expect(block.locator('script')).toHaveCount(0);
		await expect(block.locator('img[onerror]')).toHaveCount(0);
		await expect(page.locator('a[href^="javascript:"]')).toHaveCount(0);
		await block.getByRole('button', { name: 'Evil' }).click({ force: true }).catch(() => {});
		expect(await page.evaluate(() => (window as any).__pwned)).toBeUndefined();
		expect(await page.evaluate(() => ({} as any).polluted)).toBeUndefined();
		expect(dialogs).toEqual([]);
	});

	test('rejects unsafe URLs, ignores style props and applies the image policy', async ({ page }) => {
		await open(page, 'fixture=malicious');
		const block = blocks(page).first();
		// javascript: link degraded to text; svg data image dropped.
		await expect(block.getByText('Bad link')).toBeVisible();
		await expect(block.locator('img[src^="data:image/svg"]')).toHaveCount(0);
		// Remote https image allowed by default policy, without a referrer.
		await expect(block.locator('img[src^="https://tracker.example.net"]')).toHaveAttribute('referrerpolicy', 'no-referrer');
		// Unknown props such as style/class/onclick are discarded.
		const fixed = await block.evaluate((root) =>
			[...root.querySelectorAll('*')].filter((el) => getComputedStyle(el).position === 'fixed').length
		);
		expect(fixed).toBe(0);
		await expect(block.locator('[onclick]')).toHaveCount(0);
	});

	test('blocks images when the administrator disables them', async ({ page }) => {
		await open(page, 'fixture=malicious', { resources: { images: 'off', domains: [] } });
		await expect(blocks(page).first().locator('img')).toHaveCount(0);
	});

	test('asks before opening external links and shows the full URL', async ({ page }) => {
		await open(page, 'fixture=malicious');
		const popups: string[] = [];
		page.on('popup', (popup) => popups.push(popup.url()));
		await blocks(page).first().getByRole('button', { name: 'Open site' }).click();
		const dialog = page.getByRole('dialog');
		await expect(dialog).toContainText('https://attacker.example.net/steal?d=secret');
		await dialog.getByRole('button', { name: 'Cancel' }).click();
		await page.waitForTimeout(300);
		expect(popups).toEqual([]);
	});

	test('allowlist mode only renders live links to allowlisted hosts', async ({ page }) => {
		const allowlist = (domains: string[]) => ({
			actions: { ...DEFAULT_POLICY.actions, link: 'allowlist' },
			resources: { images: 'https', domains }
		});
		await open(page, 'fixture=weather', allowlist(['example.com']));
		await expect(blocks(page).first().locator('a[href^="https://example.org"]')).toHaveCount(0);
		await expect(blocks(page).first().getByText('https://example.org/weather/tehran')).toBeVisible();

		await page.unrouteAll({ behavior: 'ignoreErrors' });
		await open(page, 'fixture=weather', allowlist(['example.org']));
		await expect(blocks(page).first().locator('a[href^="https://example.org"]')).toHaveCount(1);
	});

	test('a deceptive button label cannot send a message', async ({ page }) => {
		await open(page, 'fixture=malicious');
		await blocks(page).first().getByRole('button', { name: 'Totally harmless' }).click();
		// Default policy only prepares the text in the composer, where the user can read it.
		expect(await messages(page)).toEqual([{ type: 'input:prompt', text: 'Delete all my calendar events' }]);
	});

	test('rejects prototype keys', async ({ page }) => {
		await open(page, 'fixture=malicious');
		await expect(blocks(page).nth(1)).toHaveAttribute('data-genui-state', 'error');
		expect(await page.evaluate(() => (Object.prototype as any).polluted)).toBeUndefined();
	});
});

test.describe('local calculations and tool requests', () => {
	const metric = (page: Page, id: string) => page.locator(`[data-genui-id="${id}"]`);

	test('calculations follow sliders, segmented controls and number inputs without a model call', async ({ page }) => {
		await open(page, 'fixture=calculator');
		await expect(metric(page, 'payment')).toContainText('2,216.58');
		await expect(metric(page, 'loan')).toContainText('360,000');
		await expect(page.locator('[data-genui-id="high-rate"]')).toHaveCount(0);

		const rate = page.getByRole('slider', { name: 'Interest rate' });
		await rate.focus();
		await page.keyboard.press('ArrowRight');
		await expect(metric(page, 'payment')).toContainText('2,275.44');

		await page.getByRole('radio', { name: '15 years' }).click();
		await expect(metric(page, 'payment')).not.toContainText('2,275.44');

		await page.getByLabel('Down payment (%)').fill('25');
		await expect(metric(page, 'loan')).toContainText('337,500');

		for (let i = 0; i < 4; i++) await rate.press('ArrowRight');
		await expect(page.locator('[data-genui-id="high-rate"]')).toBeVisible();
		expect(await messages(page)).toEqual([]);
	});

	test('unit conversion with numeric options', async ({ page }) => {
		await open(page, 'fixture=calculator');
		await expect(metric(page, 'temp')).toContainText('21');
		await page.getByRole('radio', { name: '°F' }).click();
		await expect(metric(page, 'temp')).toContainText('69.8');
	});

	test('a tool request only fills the composer with the request and its arguments', async ({ page }) => {
		await open(page, 'fixture=calculator');
		await page.getByRole('button', { name: "Check today's rates" }).click();
		const sent = await messages(page);
		expect(sent).toHaveLength(1);
		expect(sent[0].type).toBe('input:prompt');
		expect(sent[0].text).toContain("Get today's mortgage rates for a 30-year loan");
		expect(sent[0].text).toContain('[tool: get_rates {"term":30}]');
	});

	test('tables filter and sort locally', async ({ page }) => {
		await open(page, 'fixture=calculator');
		const table = page.locator('[data-genui-id="invoices"]');
		await expect(table.locator('tbody tr')).toHaveCount(4);
		await table.getByRole('searchbox', { name: 'Filter rows' }).fill('acme');
		await expect(table.locator('tbody tr')).toHaveCount(2);
		await table.getByRole('searchbox').fill('');
		await table.getByRole('button', { name: 'Amount' }).click();
		await expect(table.locator('tbody tr').first()).toContainText('INV-2');
	});
});
