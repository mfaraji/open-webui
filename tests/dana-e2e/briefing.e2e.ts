// @ts-nocheck -- compiled by the Playwright runner image, whose @playwright/test types are not installed in the app.
//
// News briefings (src/dana/lib/briefing.ts): scan-first summary with researched sources, the rest
// under "More details", the search trace on one line; older and ordinary replies unchanged; the
// Dana hand-off labels; the last reply clears the composer on phones.
import { expect, test } from '@playwright/test';

import { mockApp, ready, REGULAR } from './fixtures';

const NOW = Math.floor(Date.now() / 1000);
const ARTICLE = 'https://www.aljazeera.com/news/2026/12/16/un-peacekeepers-killed-in-south-syria';
const OIL = 'https://www.reuters.com/markets/commodities/brent-falls-below-85-2026-12-16/';

const searchResult = JSON.stringify({
	query: 'Iran Middle East news',
	results: [
		{ title: 'UN peacekeepers killed in south Syria', url: ARTICLE },
		{ title: 'Brent falls below $85', url: `${OIL}?utm_source=rss` }
	]
});

const output = (text: string) => [
	{ type: 'function_call', id: 'c0', call_id: 'c0', name: 'mcp-web_system_get_current_time', arguments: '{}', status: 'completed', tool_type: 'mcp' },
	{ type: 'function_call_output', id: 'o0', call_id: 'c0', output: [{ type: 'input_text', text: '{"now":"2026-12-16T21:00:00Z"}' }] },
	{ type: 'function_call', id: 'c1', call_id: 'c1', name: 'mcp-web_web_search', arguments: '{"query":"Iran Middle East news"}', status: 'completed', tool_type: 'mcp' },
	{ type: 'function_call_output', id: 'o1', call_id: 'c1', output: [{ type: 'input_text', text: searchResult }] },
	{ type: 'function_call', id: 'c2', call_id: 'c2', name: 'mcp-web_fetch_page', arguments: `{"url":"${ARTICLE}"}`, status: 'completed', tool_type: 'mcp' },
	{ type: 'function_call_output', id: 'o2', call_id: 'c2', output: [{ type: 'input_text', text: '{"title":"Peacekeepers","markdown":"..."}' }] },
	{ type: 'message', id: 'm1', role: 'assistant', status: 'completed', content: [{ type: 'output_text', text }] }
];

const fence = (spec: object) => '```genui\n' + JSON.stringify(spec) + '\n```';

const FA_TEXT =
	fence({
		v: 1,
		title: 'ایران و خاورمیانه در یک نگاه',
		brief: {
			updated: '۲۵ آذر ۱۴۰۵',
			items: [
				{ headline: 'کشته شدن ۴ صلح‌بان سازمان ملل', why: 'خطر درگیری در جبهه جولان را بالا می‌برد.', source: ARTICLE },
				{ headline: 'نفت برنت کمتر از ۸۵ دلار', why: 'امید به مهار جنگ قیمت انرژی را پایین آورده است.', source: OIL },
				{ headline: 'تعطیلی سراسری برای کمبود گاز', why: 'زندگی روزمره و اقتصاد را مختل می‌کند.', source: 'https://www.bbc.com/persian/made-up' },
				{ headline: 'تغییر دولت در اسرائیل', why: 'سیاست جنگ غزه ممکن است تغییر کند.' },
				{ headline: 'حمله حوثی‌ها به ریاض', why: 'آتش‌بس یمن و عربستان را شکسته است.' },
				{ headline: 'مورد ششم', why: 'نباید نمایش داده شود.' }
			]
		},
		root: {
			type: 'grid',
			cols: { base: 2, md: 2 },
			children: [
				{ type: 'metric', label: 'نفت برنت', value: 'کمتر از ۸۵', unit: 'دلار', source: OIL },
				{ type: 'metric', label: 'صادرات دریایی نفت', value: 'تقریباً صفر', caption: 'برآورد IMF' }
			]
		}
	}) + '\n\nجزئیات: صندوق بین‌المللی پول صادرات دریایی ایران را تقریباً صفر گزارش کرده است.';

const EN_TEXT =
	fence({
		v: 1,
		title: 'Iran and the Middle East at a glance',
		brief: {
			updated: 'Dec 16, 2026',
			items: [
				{ headline: 'Four UN peacekeepers killed', why: 'It raises the risk of escalation on the Golan front.', source: ARTICLE },
				{ headline: 'Brent below $85', why: 'Hopes of containing the war are easing energy prices.', source: `${OIL}?utm_source=rss` }
			]
		},
		root: { type: 'metric', label: 'Brent crude', value: 'below $85', source: OIL }
	}) + '\n\nMore context follows here.';

const OLD_TEXT =
	fence({ v: 1, title: 'Prices', root: { type: 'metric', label: 'Gold', value: 2400, unit: 'USD' } }) +
	'\n\nGold held steady this week [1].';

const LONG = Array.from({ length: 14 }, (_, i) => `Paragraph ${i + 1}: a longer explanation line so the reply needs scrolling.`).join('\n\n');

const message = (id, parentId, role, extra) => ({
	id,
	parentId,
	childrenIds: [],
	role,
	done: true,
	timestamp: NOW - 300,
	...extra
});

const chat = (id: string, title: string, reply: Record<string, unknown>) => {
	const user = message('u1', null, 'user', { content: 'What is happening?', models: ['gpt-mini'] });
	const assistant = message('a1', 'u1', 'assistant', { model: 'gpt-mini', ...reply });
	user.childrenIds = ['a1'];
	return {
		id,
		user_id: 'u1',
		title,
		chat: {
			title,
			models: ['gpt-mini'],
			history: { messages: { u1: user, a1: assistant }, currentId: 'a1' },
			messages: [],
			tags: [],
			timestamp: NOW * 1000
		},
		updated_at: NOW,
		created_at: NOW - 3600,
		share_id: null,
		archived: false,
		pinned: false,
		meta: {},
		folder_id: null
	};
};

const CHATS = {
	'brief-fa': chat('brief-fa', 'اخبار', {
		content: FA_TEXT,
		output: output(FA_TEXT),
		followUps: ['پیامد اقتصادی چیست؟', 'وضعیت لبنان؟', 'خبر بیشتر از غزه', 'سؤال چهارم']
	}),
	'brief-en': chat('brief-en', 'News', { content: EN_TEXT, output: output(EN_TEXT), followUps: ['What next?'] }),
	'old-reply': chat('old-reply', 'Gold', {
		content: OLD_TEXT,
		sources: [
			{
				source: { name: 'kitco.com', type: 'web_search' },
				document: ['Gold held steady.'],
				metadata: [{ source: 'https://www.kitco.com/news/gold-steady', name: 'Gold steady' }]
			}
		]
	}),
	'long-reply': chat('long-reply', 'Long', { content: LONG, followUps: ['One', 'Two', 'Three'] })
};

const open = async (page, id: string, locale = 'fa-IR') => {
	await mockApp(page, { locale });
	await page.route('**/api/v1/genui/config', (route) =>
		route.fulfill({
			json: {
				enabled: true,
				components: null,
				limits: {},
				actions: { prompt: 'fill', link: 'confirm', copy: true, forms: true, tools: false },
				resources: { images: 'https', domains: [] }
			}
		})
	);
	for (const [chatId, body] of Object.entries(CHATS))
		await page.route(`**/api/v1/chats/${chatId}`, (route) => route.fulfill({ json: body }));
	await page.goto(`/c/${id}`);
	await ready(page);
};

test('Persian briefing: scan-first, researched sources, details folded', async ({ page }, info) => {
	await open(page, 'brief-fa');
	const brief = page.locator('.dana-brief');
	await expect(brief.getByRole('heading', { name: 'ایران و خاورمیانه در یک نگاه' })).toBeVisible();
	await expect(brief).toContainText('به‌روزرسانی: ۲۵ آذر ۱۴۰۵');
	await expect(brief.locator('.dana-brief-item')).toHaveCount(5);
	await expect(brief).not.toContainText('مورد ششم');

	// Researched sources link; the made-up BBC URL does not.
	const sources = brief.locator('a.dana-brief-source');
	await expect(sources).toHaveCount(2);
	await expect(sources.first()).toHaveAttribute('href', ARTICLE);
	await expect(sources.first()).toHaveText('aljazeera.com');
	// Linked without the query the research had? The research had ?utm_source=rss, the model none.
	await expect(sources.nth(1)).toHaveAttribute('href', OIL);
	await expect(brief).not.toContainText('bbc.com');

	// The detail is folded; the trace is one localized line with no raw identifiers.
	const container = page.locator('#messages-container');
	await expect(container).not.toContainText('جزئیات: صندوق');
	await expect(container).toContainText('جزئیات جست‌وجو');
	await expect(container).not.toContainText('mcp-web');

	const toggle = brief.getByRole('button', { name: 'جزئیات بیشتر' });
	await expect(toggle).toHaveAttribute('aria-expanded', 'false');
	await toggle.focus();
	await page.keyboard.press('Enter');
	await expect(brief.getByRole('button', { name: 'پنهان کردن جزئیات' })).toHaveAttribute('aria-expanded', 'true');
	await expect(container).toContainText('جزئیات: صندوق');
	// Qualifier, value and unit stay together; the metric links its researched source.
	const metric = container.locator('.genui-root').getByText('کمتر از ۸۵', { exact: true });
	await expect(metric).toBeVisible();
	const valueLine = metric.locator('xpath=..');
	await expect(valueLine).toHaveText(/کمتر از ۸۵\s+دلار/);
	await expect(container.locator('a.genui-source')).toHaveCount(1);
	await expect(container).toContainText('تقریباً صفر');

	// Raw identifiers only inside the opened trace.
	await page.getByText('جزئیات جست‌وجو').click();
	await container.locator('span:visible', { hasText: 'در وب جست‌وجو شد' }).first().click();
	await expect(container).toContainText('mcp-web_web_search');

	// At most three follow-up chips.
	await expect(page.getByRole('group', { name: /پیگیری|Follow up/ }).getByRole('button')).toHaveCount(3);
	await page.screenshot({ path: `/e2e/specs/screenshots/briefing-fa-${info.project.name}.png`, fullPage: false });
});

test('English briefing renders LTR with sources', async ({ page }, info) => {
	await open(page, 'brief-en', 'en-US');
	const brief = page.locator('.dana-brief');
	await expect(brief.getByRole('heading', { name: 'Iran and the Middle East at a glance' })).toBeVisible();
	await expect(brief).toContainText('Updated Dec 16, 2026');
	await expect(brief.locator('a.dana-brief-source')).toHaveCount(2);
	await expect(brief.locator('a.dana-brief-source').nth(1)).toHaveAttribute('href', `${OIL}?utm_source=rss`);
	expect(await page.locator('html').getAttribute('dir')).toBe('ltr');
	await expect(page.locator('#messages-container')).toContainText('Search details');
	await brief.getByRole('button', { name: 'More details' }).click();
	await expect(page.locator('#messages-container')).toContainText('below $85');
	await page.screenshot({ path: `/e2e/specs/screenshots/briefing-en-${info.project.name}.png` });
});

test('older reply without claim links keeps its view and source list', async ({ page }) => {
	await open(page, 'old-reply', 'en-US');
	const container = page.locator('#messages-container');
	await expect(container.locator('.dana-brief')).toHaveCount(0);
	await expect(container).toContainText('Gold held steady this week');
	await expect(container.locator('.genui-root')).toContainText('Gold');
	await expect(container.getByRole('button', { name: /source|kitco|Gold steady/i }).first()).toBeVisible();
});

test('ordinary reply renders as before', async ({ page }) => {
	await open(page, REGULAR, 'fa-IR');
	await expect(page.locator('#messages-container')).toContainText('Try Isfahan in May.');
	await expect(page.locator('.dana-brief')).toHaveCount(0);
});

test('Dana hand-off labels match their scope', async ({ page }, info) => {
	await open(page, 'brief-fa');
	// One reply: "Send to Dana" (stays here); the scope is shown before anything is sent.
	const more = page.locator('.dana-more-button');
	if (await more.isVisible()) await more.click();
	// The mocked agent is called "Dana" (the person's own name for it, untranslated).
	await page.getByRole('button', { name: /^ارسال به (دانا|Dana)$/ }).first().click();
	const sheet = page.getByRole('dialog');
	await expect(sheet).toContainText(/آنچه به (دانا|Dana) می‌رسد/);
	await expect(sheet).toContainText('این پاسخ');
	await expect(sheet.getByRole('button', { name: /^ارسال به (دانا|Dana)$/ })).toBeVisible();
	await expect(sheet.getByRole('button', { name: /^ارسال و باز کردن (دانا|Dana)$/ })).toBeVisible();
	await page.screenshot({ path: `/e2e/specs/screenshots/handoff-reply-${info.project.name}.png` });
});

test('the last reply and its chips clear the composer', async ({ page }, info) => {
	await open(page, 'long-reply', 'en-US');
	const container = page.locator('#messages-container');
	await expect(container).toContainText('Paragraph 14');
	await container.evaluate((el) => el.scrollTo(0, el.scrollHeight));
	await page.waitForTimeout(400);
	const chips = page.getByRole('group', { name: 'Follow up' });
	await expect(chips.getByRole('button')).toHaveCount(3);
	const chipBox = await chips.boundingBox();
	const composer = await page.locator('#chat-input').boundingBox();
	const view = await container.boundingBox();
	expect(chipBox!.y + chipBox!.height).toBeLessThanOrEqual(view!.y + view!.height);
	expect(chipBox!.y + chipBox!.height).toBeLessThanOrEqual(composer!.y);
	await page.screenshot({ path: `/e2e/specs/screenshots/composer-clearance-${info.project.name}.png` });
});
