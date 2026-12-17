// @ts-nocheck -- compiled by the Playwright runner image, whose @playwright/test types are not installed in the app.
//
// Generated tables (src/lib/genui/components/data/Table.svelte): direction comes from the table's own
// words, not from the interface language or the (possibly LTR) surrounding prose.
import { expect, test } from '@playwright/test';

import { mockApp, ready } from './fixtures';

const NOW = Math.floor(Date.now() / 1000);
const fence = (spec: object) => '```genui\n' + JSON.stringify(spec) + '\n```';
const LONG =
	'این بخش توضیح می‌دهد که چگونه آزمون‌ها در طول زمان اجرا می‌شوند و نتیجه هر مرحله چگونه گزارش و بررسی می‌شود تا تیم بتواند سریع‌تر تصمیم بگیرد و خطاها را پیش از انتشار پیدا کند.';

const FA = fence({
	v: 1,
	root: {
		type: 'table',
		columns: [{ label: 'بخش تست' }, { label: 'مثال' }, { label: 'توضیح کامل درباره‌ی این بخش از آزمون' }],
		rows: [
			['۱. حس‌جویی (Seeking)', 'مثال اول', LONG],
			['۲. ترس (Fear)', 'مثال دوم', 'کوتاه']
		]
	}
});
const EN = fence({
	v: 1,
	root: {
		type: 'table',
		columns: [{ label: 'Section' }, { label: 'Example' }, { label: 'Description' }],
		rows: [
			['Seeking', 'First', 'A long description of how the section is measured and reported over time.'],
			['Fear', 'Second', 'Short']
		]
	}
});

const message = (id, parentId, role, extra) => ({ id, parentId, childrenIds: [], role, done: true, timestamp: NOW - 300, ...extra });
const chat = (id, content) => {
	const user = message('u1', null, 'user', { content: 'table', models: ['gpt-mini'] });
	const assistant = message('a1', 'u1', 'assistant', { model: 'gpt-mini', content });
	user.childrenIds = ['a1'];
	return {
		id, user_id: 'u1', title: id,
		chat: { title: id, models: ['gpt-mini'], history: { messages: { u1: user, a1: assistant }, currentId: 'a1' }, messages: [], tags: [], timestamp: NOW * 1000 },
		updated_at: NOW, created_at: NOW - 3600, share_id: null, archived: false, pinned: false, meta: {}, folder_id: null
	};
};

const open = async (page, id: string, content: string, locale: string) => {
	await mockApp(page, { locale });
	await page.route('**/api/v1/genui/config', (route) =>
		route.fulfill({ json: { enabled: true, components: null, limits: {}, actions: { prompt: 'fill', link: 'confirm', copy: true, forms: true, tools: false }, resources: { images: 'https', domains: [] } } })
	);
	await page.route(`**/api/v1/chats/${id}`, (route) => route.fulfill({ json: chat(id, content) }));
	await page.goto(`/c/${id}`);
	await ready(page);
	await expect(page.locator('.genui-root table')).toBeVisible();
};

const probe = (page) =>
	page.locator('.genui-root table').evaluate((table) => {
		const cells = [...table.querySelectorAll('tbody tr:first-child td')].map((td) => td.getBoundingClientRect());
		const heads = [...table.querySelectorAll('thead th')];
		const wrap = table.parentElement;
		return {
			direction: getComputedStyle(table).direction,
			order: heads.map((h) => h.textContent.trim()),
			firstLeft: cells[0].left,
			lastLeft: cells[cells.length - 1].left,
			headAlign: heads.map((h) => getComputedStyle(h).textAlign),
			prose: [...table.querySelectorAll('tbody tr:first-child td:last-child span[dir=auto]')].map((e) => e.getBoundingClientRect().width)[0],
			tableWidth: table.getBoundingClientRect().width,
			scrolls: getComputedStyle(wrap).overflowX
		};
	});

for (const ui of ['fa-IR', 'en-US']) {
	test(`Persian table is RTL, original order, wrapped columns (UI ${ui})`, async ({ page }, info) => {
		await open(page, 'fa-table', FA, ui);
		const r = await probe(page);
		expect(r.direction).toBe('rtl');
		expect(r.order).toEqual(['بخش تست', 'مثال', 'توضیح کامل درباره‌ی این بخش از آزمون']); // DOM order kept
		expect(r.firstLeft).toBeGreaterThan(r.lastLeft); // first column sits on the right
		expect(r.scrolls).toBe('auto');
		// The long description wraps at a readable measure (26rem) instead of swallowing the table.
		expect(r.prose).toBeLessThanOrEqual(26 * 16 + 1);
		// Mixed text stays whole and reads naturally.
		await expect(page.getByText('۱. حس‌جویی (Seeking)')).toBeVisible();
		const mixed = await page.getByText('۱. حس‌جویی (Seeking)').evaluate((el) => {
			const cell = el.closest('td');
			return { align: getComputedStyle(cell).textAlign, right: cell.getBoundingClientRect().right - el.getBoundingClientRect().right };
		});
		expect(['start', 'right']).toContain(mixed.align);
		expect(mixed.right).toBeLessThan(40); // hugging the right edge of its cell
		// Sorting and the text view still work.
		await page.getByRole('button', { name: 'بخش تست' }).click();
		await expect(page.locator('th[aria-sort="ascending"]')).toHaveCount(1);
		await page.screenshot({ path: `/e2e/specs/screenshots/table-fa-ui-${ui}-${info.project.name}.png` });
		await page.getByRole('button', { name: /View as text|نمایش به‌صورت متن/ }).click();
		await expect(page.locator('.genui-root')).toHaveAttribute('data-genui-state', 'text');
	});

	test(`English table is LTR (UI ${ui})`, async ({ page }, info) => {
		await open(page, 'en-table', EN, ui);
		const r = await probe(page);
		expect(r.direction).toBe('ltr');
		expect(r.order).toEqual(['Section', 'Example', 'Description']);
		expect(r.firstLeft).toBeLessThan(r.lastLeft);
		expect(r.headAlign.every((a) => ['start', 'left'].includes(a))).toBe(true);
		await page.screenshot({ path: `/e2e/specs/screenshots/table-en-ui-${ui}-${info.project.name}.png` });
	});
}

test('narrow screens keep horizontal scrolling', async ({ page }) => {
	await page.setViewportSize({ width: 360, height: 800 });
	await open(page, 'fa-table', FA, 'fa-IR');
	const wrap = page.locator('.genui-root table').locator('xpath=..');
	const { scrollWidth, clientWidth } = await wrap.evaluate((el) => ({ scrollWidth: el.scrollWidth, clientWidth: el.clientWidth }));
	expect(scrollWidth).toBeGreaterThanOrEqual(clientWidth);
	expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1)).toBe(true);
});
