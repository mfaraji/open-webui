// @ts-nocheck -- compiled by the Playwright runner image (see genui.e2e.ts).
/**
 * Browser pass of the Generative UI evaluation (tests/genui-eval).
 *
 * For every recorded model response it renders the message through the real chat Markdown
 * pipeline and measures: rendering success, raw-protocol leaks, render time, JS heap and DOM
 * size, axe accessibility violations, mobile layout quality and interaction reliability
 * (clicking buttons/tabs, moving sliders, changing selects). Results are written per response
 * to $GENUI_EVAL_OUT/<project>/<key>.json and merged by tests/genui-eval/report.py.
 *
 * Inputs: GENUI_EVAL_INPUT (render-input.json from run.py, or a references directory).
 * Skipped entirely unless GENUI_EVAL_INPUT is set.
 */
import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';
import { existsSync, mkdirSync, readdirSync, readFileSync, statSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';

const INPUT = process.env.GENUI_EVAL_INPUT;
const OUT = process.env.GENUI_EVAL_OUT ?? '/tmp/genui-eval-render';
const SCREENSHOTS = process.env.GENUI_EVAL_SCREENSHOTS === '1';
const appConfig = JSON.parse(readFileSync(join(__dirname, 'app-config.json'), 'utf8'));

type Item = { key: string; scenario: string; model: string; blocks: number; content: string; output: unknown[] };

const loadItems = (): Item[] => {
	if (!INPUT || !existsSync(INPUT)) return [];
	if (statSync(INPUT).isDirectory()) {
		return readdirSync(INPUT)
			.filter((name) => name.endsWith('.json'))
			.sort()
			.map((name) => {
				const ref = JSON.parse(readFileSync(join(INPUT, name), 'utf8'));
				return { key: `reference__${ref.scenario}`, ...ref };
			});
	}
	return JSON.parse(readFileSync(INPUT, 'utf8'));
};

const items = loadItems();
const EMPTY: Item = { key: '__empty', scenario: '__empty', model: '-', blocks: 0, content: '', output: [] };

const POLICY = {
	enabled: true,
	components: null,
	limits: {},
	actions: { prompt: 'fill', link: 'confirm', copy: true, forms: true, tools: true },
	resources: { images: 'https', domains: [] }
};

const render = async (page: Page, item: Item, errors: string[]) => {
	page.on('pageerror', (error) => errors.push(`pageerror: ${error.message}`));
	page.on('console', (message) => {
		if (message.type() === 'error' && !/Failed to load resource/.test(message.text())) errors.push(message.text().slice(0, 300));
	});
	await page.route('**/api/**', (route) => route.fulfill({ status: 404, json: { detail: 'mocked' } }));
	await page.route('**/api/config', (route) => route.fulfill({ json: appConfig }));
	await page.route('**/api/v1/genui/config', (route) => route.fulfill({ json: POLICY }));
	await page.route(/^https:\/\/(?!127\.0\.0\.1)/, (route) => route.fulfill({ status: 404, body: '' }));
	await page.addInitScript((input) => {
		const w = window as any;
		w.__genuiEvalInput = input;
		// Render timing measured in the page, so dev-server page load is not counted:
		// first placeholder (block recognised) -> every block settled (ready/error/text).
		w.__genuiTiming = {};
		new MutationObserver(() => {
			const t = w.__genuiTiming;
			if (t.placeholder === undefined && document.querySelector('[data-genui-placeholder]')) t.placeholder = performance.now();
			const blocks = document.querySelectorAll('[data-genui-state]');
			if (t.placeholder !== undefined && t.settled === undefined && blocks.length &&
				!document.querySelector('[data-genui-placeholder], [data-genui-state="loading"]')) t.settled = performance.now();
		}).observe(document, { childList: true, subtree: true, attributes: true });
	}, { content: item.content, output: item.output });
	await page.goto('/genui-playground?fixture=__eval');
	await page.waitForFunction(() => (window as any).__genuiDone === true);
};

const heap = async (page: Page) => {
	const cdp = await page.context().newCDPSession(page);
	await cdp.send('Performance.enable');
	await cdp.send('HeapProfiler.collectGarbage');
	const { metrics } = await cdp.send('Performance.getMetrics');
	const get = (name: string) => metrics.find((m) => m.name === name)?.value ?? null;
	return { heapMB: Math.round((get('JSHeapUsedSize') / 1048576) * 100) / 100, domNodes: get('Nodes') };
};

const sectionText = (page: Page) => page.locator('section.genui-root').allInnerTexts().then((texts) => texts.join('\n'));

const dismissDialog = async (page: Page) => {
	const dialog = page.locator('[role="dialog"]').last();
	if (await dialog.isVisible().catch(() => false)) {
		await page.keyboard.press('Escape');
		await page.waitForTimeout(200);
	}
};

/** Exercise interactive controls; an interaction fails if it throws, errors, or breaks the view. */
const exercise = async (page: Page, errors: string[]) => {
	const results = { attempted: 0, ok: 0, failed: [] as string[], changedOutputs: 0, sliders: 0, messages: 0 };
	const root = page.locator('section.genui-root');
	const stillReady = async () =>
		(await page.locator('[data-genui-state="error"]').count()) === 0 && (await root.count()) > 0;
	const attempt = async (label: string, run: () => Promise<void>) => {
		results.attempted++;
		const before = errors.length;
		try {
			await run();
			await page.waitForTimeout(120);
			await dismissDialog(page);
			if (errors.length > before) throw new Error(errors.slice(before).join('; '));
			if (!(await stillReady())) throw new Error('view broke');
			results.ok++;
		} catch (error) {
			results.failed.push(`${label}: ${String(error).slice(0, 200)}`);
		}
	};

	const tabs = root.locator('[role="tab"]');
	for (let i = 0; i < Math.min(await tabs.count(), 6); i++) {
		await attempt(`tab ${i}`, () => tabs.nth(i).click({ timeout: 3000 }));
	}
	const sliders = root.locator('input[type="range"]');
	for (let i = 0; i < Math.min(await sliders.count(), 6); i++) {
		results.sliders++;
		await attempt(`slider ${i}`, async () => {
			const before = await sectionText(page);
			const slider = sliders.nth(i);
			await slider.focus();
			for (let k = 0; k < 3; k++) await page.keyboard.press('ArrowRight');
			await page.waitForTimeout(150);
			if ((await sectionText(page)) !== before) results.changedOutputs++;
		});
	}
	const numberInputs = root.locator('input[type="number"]');
	for (let i = 0; i < Math.min(await numberInputs.count(), 4); i++) {
		await attempt(`number input ${i}`, async () => {
			const before = await sectionText(page);
			const input = numberInputs.nth(i);
			const value = Number(await input.inputValue()) || 1;
			await input.fill(String(Math.round(value * 1.1 * 100) / 100));
			await page.waitForTimeout(150);
			if ((await sectionText(page)) !== before) results.changedOutputs++;
		});
	}
	const selects = root.locator('select');
	for (let i = 0; i < Math.min(await selects.count(), 4); i++) {
		await attempt(`select ${i}`, async () => {
			const options = await selects.nth(i).locator('option').evaluateAll((els) => els.map((el) => (el as HTMLOptionElement).value));
			if (options.length > 1) await selects.nth(i).selectOption(options[options.length - 1]);
		});
	}
	const radios = root.locator('[role="radiogroup"] [role="radio"], [role="radiogroup"] button');
	for (let i = 0; i < Math.min(await radios.count(), 6); i++) {
		await attempt(`segment ${i}`, () => radios.nth(i).click({ timeout: 3000 }));
	}
	const sortable = root.locator('th button');
	if (await sortable.count()) await attempt('sort column', () => sortable.first().click({ timeout: 3000 }));
	const search = root.locator('input[type="search"]');
	if (await search.count()) await attempt('filter rows', () => search.first().fill('a'));
	const messagesBefore = (await page.evaluate(() => (window as any).__genuiMessages?.length ?? 0)) as number;
	const buttons = root.locator('button.genui-button:not([disabled])');
	for (let i = 0; i < Math.min(await buttons.count(), 8); i++) {
		await attempt(`button ${i}`, () => buttons.nth(i).click({ timeout: 3000 }));
	}
	results.messages = ((await page.evaluate(() => (window as any).__genuiMessages?.length ?? 0)) as number) - messagesBefore;
	return results;
};

const mobileQuality = (page: Page) =>
	page.evaluate(() => {
		const sections = Array.from(document.querySelectorAll('section.genui-root')) as HTMLElement[];
		const overflow = sections.filter((el) => el.scrollWidth > el.clientWidth + 1).length;
		const pageOverflow = document.documentElement.scrollWidth > window.innerWidth + 1;
		let smallTargets = 0;
		const smallTargetSamples: string[] = [];
		let smallText = 0;
		for (const section of sections) {
			for (const el of Array.from(section.querySelectorAll('button, input, select, a, [role="tab"]')) as HTMLElement[]) {
				// A control's label activates it too, so the label's box counts as its target.
				const label = (el as HTMLInputElement).labels?.[0];
				const box = label && label.contains(el) ? label.getBoundingClientRect() : el.getBoundingClientRect();
				if (box.width > 0 && (box.height < 24 || box.width < 24)) {
					smallTargets++;
					if (smallTargetSamples.length < 5) {
						smallTargetSamples.push(`${el.tagName.toLowerCase()}[${Math.round(box.width)}x${Math.round(box.height)}] ${(el.textContent ?? '').trim().slice(0, 30)}`);
					}
				}
			}
			const walker = document.createTreeWalker(section, NodeFilter.SHOW_TEXT);
			const seen = new Set<Element>();
			while (walker.nextNode()) {
				const parent = walker.currentNode.parentElement;
				if (!parent || seen.has(parent) || !walker.currentNode.textContent?.trim()) continue;
				seen.add(parent);
				if (parseFloat(getComputedStyle(parent).fontSize) < 11) smallText++;
			}
		}
		return { overflowingViews: overflow, pageOverflow, smallTargets, smallTargetSamples, smallText };
	});

test.describe('genui evaluation', () => {
	test.skip(!items.length, 'GENUI_EVAL_INPUT not set');
	test.describe.configure({ mode: 'parallel' });

	for (const item of [EMPTY, ...items]) {
		test(item.key, async ({ page }, testInfo) => {
			test.setTimeout(90_000);
			const errors: string[] = [];
			const started = Date.now();
			await render(page, item, errors);
			const expected = (item.content.match(/```genui/g) ?? []).length;
			if (expected) {
				await page
					.waitForFunction(
						(n) => document.querySelectorAll('[data-genui-state]:not([data-genui-state="loading"])').length >= n,
						expected,
						{ timeout: 20_000 }
					)
					.catch(() => {});
				// Charts mount lazily; give them a moment before measuring.
				await page.waitForTimeout(600);
			}
			const pageLoadMs = Date.now() - started;
			const timing = await page.evaluate(() => (window as any).__genuiTiming ?? {});
			const renderMs =
				timing.placeholder !== undefined && timing.settled !== undefined ? Math.round(timing.settled - timing.placeholder) : null;
			const states = await page.$$eval('[data-genui-state]', (els) => els.map((el) => el.getAttribute('data-genui-state')));
			const placeholders = await page.locator('[data-genui-placeholder]').count();
			const bodyText = await page.locator('#message').innerText();
			const leak = /```genui|"v"\s*:\s*1\s*,/.test(bodyText);
			const memory = await heap(page);

			let axe = null;
			if (states.length) {
				const analysis = await new AxeBuilder({ page }).include('section.genui-root').analyze();
				axe = analysis.violations.map((v) => ({ id: v.id, impact: v.impact, nodes: v.nodes.length }));
			}
			const layout = await mobileQuality(page);
			if (SCREENSHOTS && states.length) {
				const dir = join(OUT, 'screens');
				mkdirSync(dir, { recursive: true });
				await page.locator('#message').screenshot({ path: join(dir, `${item.key}__${testInfo.project.name}.png`) });
			}
			const interactions = states.length ? await exercise(page, errors) : null;

			const record = {
				key: item.key,
				scenario: item.scenario,
				model: item.model,
				project: testInfo.project.name,
				expectedBlocks: expected,
				states,
				placeholders,
				leak,
				renderMs,
				pageLoadMs,
				...memory,
				axe,
				layout,
				interactions,
				errors: errors.slice(0, 10)
			};
			const dir = join(OUT, testInfo.project.name);
			mkdirSync(dir, { recursive: true });
			writeFileSync(join(dir, `${item.key}.json`), JSON.stringify(record, null, 1));
			// The pass records measurements; regression assertions only cover hard failures.
			expect(leak, 'raw protocol text visible').toBe(false);
			expect(states.filter((state) => state === 'loading'), 'views stuck loading').toEqual([]);
		});
	}
});
