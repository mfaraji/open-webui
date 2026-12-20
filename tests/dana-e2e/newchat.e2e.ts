// @ts-nocheck -- compiled by the Playwright runner image, whose @playwright/test types are not installed in the app.
//
// The new-chat page (/): Chat and Dana as separate destinations, the model named once (in the
// composer), three starters that fill the composer without sending, composer labels, the
// sidebar wordmark, language switch in the profile menu, and localized history labels/times.
import { expect, test } from '@playwright/test';

import { mockApp, ready, PRIMARY } from './fixtures';

const NOW = Math.floor(Date.now() / 1000);
const listed = [
	{ id: 'h-today', title: 'Today chat', updated_at: NOW - 9 * 60, created_at: NOW - 9 * 60 },
	{ id: 'h-week', title: 'Week chat', updated_at: NOW - 3 * 86400, created_at: NOW - 3 * 86400 },
	{ id: 'h-month', title: 'Month chat', updated_at: NOW - 20 * 86400, created_at: NOW - 20 * 86400 }
];

const STRINGS = {
	'fa-IR': {
		chat: 'گفت‌وگو',
		newChat: 'گفت‌وگوی جدید',
		starters: ['خبرهای امروز را خلاصه کن', 'این متن را بازنویسی کن', 'برای این کار یک برنامه بریز'],
		dictate: 'دیکته',
		voice: 'گفت‌وگوی صوتی',
		send: 'ارسال',
		week: '۷ روز گذشته',
		month: '۳۰ روز گذشته'
	},
	'en-US': {
		chat: 'Chat',
		newChat: 'New chat',
		starters: ["Summarize today's news", 'Rewrite this text', 'Help me make a plan'],
		dictate: 'Dictate',
		voice: 'Voice mode',
		send: 'Send',
		week: 'Last 7 days',
		month: 'Previous 30 days'
	}
};

const open = async (page, locale) => {
	const mock = await mockApp(page, { locale, history: true });
	const completions: string[] = [];
	await page.route('**/api/chat/completions', (route) => {
		completions.push(route.request().url());
		return route.fulfill({ json: {} });
	});
	await page.route(
		(url) => url.pathname === '/api/v1/chats/' || url.pathname === '/api/v1/chats/list',
		(route) => route.fulfill({ json: new URL(route.request().url()).searchParams.get('page') === '1' ? listed : [] })
	);
	await page.goto('/');
	await ready(page);
	return { mock, completions };
};

for (const locale of ['fa-IR', 'en-US'] as const) {
	const s = STRINGS[locale];

	test(`new chat: destinations, model once, starters fill without sending (${locale})`, async ({ page }, info) => {
		const mobile = info.project.name === 'mobile';
		const { completions } = await open(page, locale);
		await expect(page.locator('html')).toHaveAttribute('dir', locale === 'fa-IR' ? 'rtl' : 'ltr');

		// The model is named once: in the composer, not in the header.
		await expect(page.locator('.dana-model-pill')).toHaveCount(0);
		// Desktop picks in the composer's selector; phones pick in the first row of the + menu.
		if (mobile) {
			await expect(page.locator('.dana-composer-model')).toHaveCount(0);
			await expect(page.locator('.dana-model-group')).toBeHidden();
		} else {
			await expect(page.locator('form #model-selector-model-button').first()).toBeVisible();
			await expect(page.locator('form')).toContainText('GPT Mini');
			await expect(page.locator('.dana-model-group')).toBeVisible();
		}

		// Three starters; each fills and focuses the composer and never sends.
		const starters = page.locator('.dana-suggestions .dana-suggestion');
		await expect(starters).toHaveCount(mobile ? 2 : 3); // phones show two
		for (const [i, text] of s.starters.slice(0, mobile ? 2 : 3).entries())
			await expect(starters.nth(i)).toHaveText(text);
		if (!mobile) {
			const boxes = await Promise.all([0, 1, 2].map((i) => starters.nth(i).boundingBox()));
			expect(new Set(boxes.map((b) => Math.round(b!.y))).size).toBe(1); // one row on desktop
		}
		await page.screenshot({ path: `/e2e/specs/screenshots/newchat-${locale}-${info.project.name}.png` });

		// Before a draft: dictation, and Send waiting. Voice mode stays hidden while realtime voice is off.
		await expect(page.getByRole('button', { name: s.dictate, exact: true })).toBeVisible();
		await expect(page.getByRole('button', { name: s.voice, exact: true })).toHaveCount(0);
		await expect(page.getByRole('button', { name: s.send, exact: true })).toBeDisabled();

		await starters.nth(1).click();
		const editor = page.locator('#chat-input');
		await expect(editor).toContainText(s.starters[1]);
		if (!mobile) await expect(editor).toBeFocused();
		// The draft is ready: Send is the primary action, voice mode steps aside.
		const send = page.getByRole('button', { name: s.send, exact: true });
		await expect(send).toBeEnabled();
		await expect(page.getByRole('button', { name: s.voice, exact: true })).toHaveCount(0);
		await page.waitForTimeout(500);
		expect(completions).toHaveLength(0);
		await page.screenshot({ path: `/e2e/specs/screenshots/newchat-draft-${locale}-${info.project.name}.png` });

		// Model selection still opens from the composer.
		await picker.click();
		await expect(page.getByText('GPT Mini').nth(1)).toBeVisible();
		await page.keyboard.press('Escape');

		if (mobile) {
			// Phones: the tab bar is the destination switch.
			const bar = page.locator('nav.dana-tabbar');
			await expect(bar.getByRole('tab', { name: s.chat })).toHaveAttribute('aria-selected', 'true');
			await bar.getByRole('tab', { name: 'Dana' }).click();
			await expect(page).toHaveURL(new RegExp(`/c/${PRIMARY}$`));
			return;
		}

		// Desktop sidebar: Chat is the selected destination, New chat is its action, Dana is beside it.
		const chat = page.locator('#dana-chat-destination');
		await expect(chat).toHaveText(s.chat);
		await expect(chat).toHaveAttribute('aria-current', 'page');
		await expect(page.locator('#dana-destinations #dana-agent-shortcut')).toBeVisible();
		await expect(page.locator('#sidebar-new-chat-button').last()).toContainText(s.newChat);

		// The wordmark has room (the language switch moved to the profile menu).
		const name = page.locator('#sidebar-webui-name');
		expect(await name.evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(true);
		await expect(page.locator('#sidebar [role="group"][aria-label]').filter({ hasText: 'English' })).toHaveCount(0);

		// History buckets follow the language; rows carry no time of their own.
		const nav = page.locator('#sidebar');
		await expect(nav).toContainText(s.week);
		await expect(nav).toContainText(s.month);
		if (locale === 'fa-IR') await expect(nav).not.toContainText(/\b9m\b/);
		await page.screenshot({ path: `/e2e/specs/screenshots/newchat-sidebar-${locale}.png` });

		// Language: one menu away, in the profile menu.
		await page.getByRole('button', { name: /Sara/ }).last().click();
		const languages = page.getByRole('group', { name: /Language|زبان/ });
		await expect(languages.getByText('English')).toBeVisible();
		await expect(languages.getByText('فارسی')).toBeVisible();
		await page.keyboard.press('Escape');

		// Collapsed rail: the same two destinations, Chat selected.
		await page.getByRole('button', { name: /Close Sidebar|بستن نوار کناری/ }).first().click();
		await expect(page.locator('#dana-chat-destination-rail')).toHaveAttribute('aria-current', 'page');
		await expect(page.locator('#dana-agent-destination-rail')).toBeVisible();
		await page.screenshot({ path: `/e2e/specs/screenshots/newchat-rail-${locale}.png` });
		await page.locator('#dana-agent-destination-rail').click();
		await expect(page).toHaveURL(new RegExp(`/c/${PRIMARY}$`));
	});
}
