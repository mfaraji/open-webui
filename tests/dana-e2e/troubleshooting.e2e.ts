// @ts-nocheck -- compiled by the Playwright runner image, whose @playwright/test types are not installed in the app.
//
// Illustrated troubleshooting replies (genui `causes` + `questions`), using the «علت صدای جلوبندی خودرو»
// conversation: a short opening, compact illustrated causes and a questionnaire whose answers go out as
// one visible user message.
import { expect, test } from '@playwright/test';

import { mockApp, ready } from './fixtures';

test.skip(({ isMobile }) => !isMobile, 'phone width');

const NOW = Math.floor(Date.now() / 1000);
const NOT_SURE = 'مطمئن نیستم';
// 1×1 PNG served for every "remote" picture.
const PNG = Buffer.from(
	'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==',
	'base64'
);

const SPEC = {
	v: 1,
	title: 'علت‌های احتمالی صدای جلوبندی',
	root: {
		type: 'stack',
		gap: 'md',
		children: [
			{
				type: 'causes',
				items: [
					{
						title: 'میل موج‌گیر و بوش‌های آن',
						detail: 'بوش‌های خشک یا مفصل لق روی دست‌اندازهای موج‌دار تق‌تق می‌کنند.',
						sign: 'صدا روی جادهٔ موج‌دار بیشتر است و با پیچیدن فرمان تغییری نمی‌کند.',
						image: 'https://img.example.com/sway-bar-link.png',
						alt: 'میل موج‌گیر فرسوده'
					},
					{
						title: 'سیبک‌ها و بوش‌های طبق',
						detail: 'فرسودگی سیبک طبق یا سیبک فرمان لقی و کوبش ایجاد می‌کند.',
						sign: 'فرمان کمی بازی دارد یا ماشین روی دست‌انداز به یک سمت می‌کشد.',
						image: 'https://img.example.com/ball-joint.png'
					},
					{
						title: 'لقی کالیپر یا لنت ترمز',
						detail: 'پین‌های کالیپر لق روی ناهمواری صدا می‌دهند.',
						sign: 'با گرفتن خیلی آرام ترمز، صدا قطع می‌شود.'
					}
				]
			},
			{
				type: 'questions',
				submitLabel: 'ارسال پاسخ‌ها',
				items: [
					{ id: 'car', label: 'خودرو، مدل و سال ساخت؟', kind: 'text', placeholder: 'مثلاً Toyota RAV4 2026' },
					{ id: 'where', label: 'صدا از کجاست؟', kind: 'choice', options: ['جلو چپ', 'جلو راست', 'وسط', NOT_SURE] },
					{ id: 'change', label: 'با پیچیدن یا ترمز تغییر می‌کند؟', kind: 'choice', options: ['با پیچیدن بیشتر', 'با ترمز قطع می‌شود', 'تغییری نمی‌کند', NOT_SURE] }
				]
			}
		]
	}
};

const OPENING = 'به احتمال زیاد این صدا از **لقی در قطعات جلوبندی** است و میل موج‌گیر اولین مظنون است.';
const REPLY = `${OPENING}\n\n\`\`\`genui\n${JSON.stringify(SPEC)}\n\`\`\`\n\nتا بررسی، از روی دست‌اندازها آرام رد شوید.`;
const QUESTION = 'وقتی با ماشینم حرکت می‌کنم یه صدایی مثل تق تق از جلوی ماشین میاد، علتش چیه؟';

const message = (id, parentId, role, extra) => ({ id, parentId, childrenIds: [], role, done: true, timestamp: NOW - 300, ...extra });
const chat = (id, content, done = true) => {
	const user = message('u1', null, 'user', { content: QUESTION, models: ['gpt-mini'] });
	const assistant = message('a1', 'u1', 'assistant', { model: 'gpt-mini', content, done });
	user.childrenIds = ['a1'];
	return {
		id, user_id: 'u1', title: 'علت صدای جلوبندی خودرو',
		chat: { title: 'علت صدای جلوبندی خودرو', models: ['gpt-mini'], history: { messages: { u1: user, a1: assistant }, currentId: 'a1' }, messages: [], tags: [], timestamp: NOW * 1000 },
		updated_at: NOW, created_at: NOW - 3600, share_id: null, archived: false, pinned: false, meta: {}, folder_id: null
	};
};

const open = async (page, { id = 'car-noise', content = REPLY, done = true, locale = 'fa-IR' } = {}) => {
	await mockApp(page, { locale });
	await page.route('**/api/v1/genui/config', (route) =>
		route.fulfill({ json: { enabled: true, components: null, limits: {}, actions: { prompt: 'fill', link: 'confirm', copy: true, forms: true, tools: false }, resources: { images: 'https', domains: [] } } })
	);
	await page.route('https://img.example.com/**', (route) => route.fulfill({ status: 200, contentType: 'image/png', body: PNG }));
	await page.route(`**/api/v1/chats/${id}`, (route) => route.fulfill({ json: chat(id, content, done) }));
	const sent = [];
	await page.route('**/api/chat/completions', async (route) => {
		sent.push(route.request().postDataJSON());
		await new Promise((resolve) => setTimeout(resolve, 400)); // a slow server: the form must stay locked
		return route.fulfill({ json: { status: true, task_id: `t${sent.length}` } });
	});
	await page.goto(`/c/${id}`);
	await ready(page);
	return { sent };
};

test('Persian reply: short opening, compact illustrated causes, questionnaire sends one visible message', async ({ page }, info) => {
	const { sent } = await open(page);
	const root = page.locator('.genui-root');
	await expect(root.locator('.genui-causes')).toBeVisible();

	// The opening stays ordinary prose above the view; no protocol JSON anywhere.
	const prose = page.locator('#messages-container');
	await expect(prose).toContainText('لقی در قطعات جلوبندی');
	await expect(prose).not.toContainText('"type"');

	// Causes: ranked, RTL, picture on the right with the text beside it, full width without a picture.
	const rows = root.locator('.genui-cause');
	await expect(rows).toHaveCount(3);
	await expect(rows.nth(0).locator('.genui-cause-title')).toHaveText(/^۱\.\s*میل موج‌گیر/);
	const layout = await root.locator('.genui-causes').evaluate((list) => {
		const box = (el) => el.getBoundingClientRect();
		const rowsEl = [...list.querySelectorAll('.genui-cause')];
		return {
			dir: getComputedStyle(list).direction,
			rows: rowsEl.map((row) => {
				const img = row.querySelector('img');
				const text = row.querySelector('div');
				return {
					row: box(row), text: box(text), img: img ? box(img) : null,
					align: getComputedStyle(text).textAlign, loaded: img ? img.complete && img.naturalWidth > 0 : null
				};
			}),
			viewport: window.innerWidth
		};
	});
	expect(layout.dir).toBe('rtl');
	// The telltale sign keeps its icon on the same line as the text.
	const sign = await rows.nth(0).locator('.genui-cause-sign').evaluate((el) => {
		const icon = el.querySelector('svg').getBoundingClientRect();
		const text = el.querySelector('span').getBoundingClientRect();
		return { display: getComputedStyle(el).display, iconTop: icon.top, textTop: text.top, iconLeft: icon.left, textRight: text.right };
	});
	expect(sign.display).toBe('flex');
	expect(Math.abs(sign.iconTop - sign.textTop)).toBeLessThan(12);
	expect(sign.textRight).toBeLessThanOrEqual(sign.iconLeft + 1);
	for (const row of layout.rows.slice(0, 2)) {
		expect(row.loaded).toBe(true);
		expect(Math.abs(row.img.right - row.row.right)).toBeLessThanOrEqual(1); // picture on the right
		expect(row.text.right).toBeLessThanOrEqual(row.img.left); // text beside it
		expect(row.img.width).toBeLessThanOrEqual(90); // compact thumbnail
	}
	expect(layout.rows[2].img).toBeNull();
	expect(layout.rows[2].text.width).toBeGreaterThan(layout.rows[2].row.width - 2); // full width
	expect(['start', 'right']).toContain(layout.rows[0].align);
	expect(layout.rows[0].row.right).toBeLessThanOrEqual(layout.viewport);
	await root.locator('.genui-causes').screenshot({ path: `${process.env.DANA_OUTPUT_DIR ?? "."}/troubleshooting-causes-${info.project.name}.png` });

	// The questionnaire: Persian labels, chips with «مطمئن نیستم», one submit below.
	const form = root.locator('.genui-questions');
	await expect(form).toHaveAttribute('dir', 'rtl');
	await expect(form.getByText(NOT_SURE)).toHaveCount(2);
	const submit = form.locator('[data-genui-questions-submit]');
	await expect(submit).toHaveText('ارسال پاسخ‌ها');
	await expect(submit).toBeDisabled(); // nothing answered yet

	const car = form.getByLabel('خودرو، مدل و سال ساخت؟');
	await car.tap();
	await car.fill('Toyota RAV4 مدل ۲۰۲۶');
	await form.getByText('جلو راست').tap();
	await form.getByText(NOT_SURE).nth(1).tap();
	await expect(form.locator('.genui-choice-on')).toHaveCount(2);
	await form.screenshot({ path: `${process.env.DANA_OUTPUT_DIR ?? "."}/troubleshooting-form-${info.project.name}.png` });

	// Two quick taps send once; the answers arrive as one user message in the same chat.
	await submit.tap();
	await submit.tap({ force: true }).catch(() => {});
	await expect(submit).toHaveText('پاسخ‌ها ارسال شد');
	await expect(car).toBeDisabled();
	expect(sent).toHaveLength(1);
	const body = sent[0];
	expect(body.chat_id).toBe('car-noise');
	const last = body.user_message;
	expect(last.role).toBe('user');
	expect(last.content).toBe(
		'- خودرو، مدل و سال ساخت: Toyota RAV4 مدل ۲۰۲۶\n- صدا از کجاست: جلو راست\n- با پیچیدن یا ترمز تغییر می‌کند: ' + NOT_SURE
	);
	// The submitted answers are visible in the thread.
	const bubble = page.locator('#messages-container').getByText('Toyota RAV4 مدل ۲۰۲۶');
	await expect(bubble).toBeVisible();
	await page.screenshot({ path: `${process.env.DANA_OUTPUT_DIR ?? "."}/troubleshooting-sent-${info.project.name}.png`, fullPage: false });
});

test('a reply still being written keeps the answers and sends nothing', async ({ page }) => {
	const { sent } = await open(page, { id: 'car-busy' });
	const form = page.locator('.genui-questions');
	await expect(form).toBeVisible();
	// Another message is sent from the composer; its reply is still being written.
	await page.locator('#chat-input').tap();
	await page.keyboard.type('یک سؤال دیگر');
	await page.locator('#send-message-button').tap();
	await expect.poll(() => sent.length).toBe(1);
	await form.getByText('وسط').tap();
	await form.locator('[data-genui-questions-submit]').tap();
	await expect(page.getByText('صبر کنید پاسخ کامل شود، بعد پاسخ‌هایتان را بفرستید.')).toBeVisible();
	expect(sent).toHaveLength(1);
	await expect(form.locator('.genui-choice-on')).toHaveText('وسط');
	await expect(form.locator('[data-genui-questions-submit]')).toBeEnabled();
});

test('a broken block falls back to readable Markdown, never JSON', async ({ page }) => {
	const broken = { ...SPEC, v: 9 }; // unsupported version: the view is rejected
	await open(page, { id: 'car-broken', content: `${OPENING}\n\n\`\`\`genui\n${JSON.stringify(broken)}\n\`\`\`` });
	const fallback = page.locator('[data-genui-fallback]');
	await expect(fallback).toBeVisible();
	await expect(fallback).toContainText('میل موج‌گیر و بوش‌های آن');
	await expect(fallback.locator('ol li')).toHaveCount(3);
	await expect(page.locator('#messages-container')).not.toContainText('"type"');
	await expect(page.locator('.genui-questions')).toHaveCount(0);
});

test('ordinary Markdown replies render as before, in English and Persian', async ({ page }) => {
	const md = '## Likely causes\n\nThe **sway bar link** is the usual suspect.\n\n1. Sway bar link\n2. Ball joints\n\n- Toyota RAV4 2026\n\n`code stays LTR`';
	await open(page, { id: 'plain-en', content: md, locale: 'en-US' });
	const prose = page.locator('.markdown-prose').last();
	await expect(prose.locator('h2')).toHaveText('Likely causes');
	await expect(prose.locator('strong')).toHaveText('sway bar link');
	await expect(prose.locator('ol li')).toHaveCount(2);
	await expect(page.locator('.genui-root')).toHaveCount(0);
	expect(await prose.locator('p').first().evaluate((p) => getComputedStyle(p).direction)).toBe('ltr');

	const fa = '## علت‌های احتمالی\n\nبه احتمال زیاد **میل موج‌گیر** است.\n\n1. میل موج‌گیر\n2. سیبک‌ها';
	await page.unrouteAll({ behavior: 'ignoreErrors' });
	await open(page, { id: 'plain-fa', content: fa });
	const persian = page.locator('.markdown-prose').last();
	await expect(persian.locator('h2')).toHaveText('علت‌های احتمالی');
	await expect(persian.locator('ol li')).toHaveCount(2);
	expect(await persian.locator('p').first().evaluate((p) => getComputedStyle(p).direction)).toBe('rtl');
});
