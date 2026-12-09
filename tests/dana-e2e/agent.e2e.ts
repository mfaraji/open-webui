// @ts-nocheck -- compiled by the Playwright runner image, whose @playwright/test types are not installed in the app.
import { expect, test, type Page } from '@playwright/test';
import { mkdirSync } from 'node:fs';
import { join } from 'node:path';

import { PRIMARY, REGULAR, mockApp, workflow, type Options } from './fixtures';

const SHOTS = join(__dirname, 'screenshots');
mkdirSync(SHOTS, { recursive: true });

const open = async (page: Page, path: string, options: Options = {}) => {
	const mock = await mockApp(page, options);
	await page.goto(path);
	return mock;
};

const sidebarVisible = (page: Page) =>
	page.locator('a#sidebar-new-chat-button').isVisible();

test.describe('desktop sidebar', () => {
	test.beforeEach(({}, info) => test.skip(info.project.name !== 'desktop', 'desktop layout'));

	test('the pinned shortcut opens the primary conversation in one click', async ({ page }) => {
		const mock = await open(page, '/');
		const shortcut = page.locator('#dana-agent-shortcut a');
		await expect(shortcut).toBeVisible();
		await expect(shortcut).toContainText('Dana');
		await shortcut.click();
		await expect(page).toHaveURL(new RegExp(`/c/${PRIMARY}$`));
		expect(mock.calls.filter((c) => c === 'POST /dana/agent/primary')).toHaveLength(1);
		// It is highlighted while a Dana chat is open.
		await expect(shortcut).toHaveAttribute('aria-current', 'page');
		await expect(page.getByText('Three stories about energy prices')).toBeVisible();
	});

	test('the group lists the agent’s pages and the tab strip is gone', async ({ page }) => {
		await open(page, '/');
		const group = page.locator('#dana-agent-group');
		await expect(group).toBeVisible();
		const links = group.locator('a[href^="/agent"], a[href="/tasks"]');
		await expect(links).toHaveCount(4);
		expect(await links.evaluateAll((els) => els.map((el) => el.getAttribute('href')))).toEqual([
			'/agent/work',
			'/agent/memory',
			'/tasks',
			'/agent/settings'
		]);
		await expect(group.getByText('Ongoing work')).toBeVisible();
		await expect(group.getByText('Memory')).toBeVisible();
		await expect(group.getByText('Tasks')).toBeVisible();
		await expect(group.getByText('Settings')).toBeVisible();
		// No Primary conversation row, and the other conversations follow.
		await expect(group.getByText('Primary conversation')).toHaveCount(0);
		await expect(group.getByText('Other conversations')).toBeVisible();
		await expect(group.getByRole('link', { name: /Trip planning/ })).toBeVisible();
		// The old Chat | agent tab strip is not there, and New Chat is.
		// The old Chat/agent switch was a tablist inside the sidebar (the page tabs above a chat are upstream's).
		await expect(page.locator('#dana-sidebar-panel, nav [role="tablist"]')).toHaveCount(0);
		await expect(page.locator('a#sidebar-new-chat-button')).toBeVisible();
	});

	test('the group folds and remembers it', async ({ page }) => {
		await open(page, '/');
		const toggle = page.locator('#dana-agent-shortcut button');
		await expect(toggle).toHaveAttribute('aria-expanded', 'true');
		await toggle.click();
		await expect(page.locator('#dana-agent-group')).toHaveCount(0);
		expect(await page.evaluate(() => localStorage.getItem('dana-agent-group'))).toBe('false');
		await page.reload();
		await expect(page.locator('#dana-agent-shortcut button')).toHaveAttribute('aria-expanded', 'false');
		await expect(page.locator('#dana-agent-group')).toHaveCount(0);
		await page.locator('#dana-agent-shortcut button').click();
		await expect(page.locator('#dana-agent-group')).toBeVisible();
	});

	test('nothing agent-related shows when the agent is not available', async ({ page }) => {
		await open(page, '/', { agentAvailable: false });
		await expect(page.locator('a#sidebar-new-chat-button')).toBeVisible();
		await expect(page.locator('#dana-agent-shortcut')).toHaveCount(0);
		await expect(page.locator('#dana-agent-group')).toHaveCount(0);
	});

	test('/agent goes to the primary conversation and /agent/workflows to Ongoing work', async ({ page }) => {
		await open(page, '/agent');
		await expect(page).toHaveURL(new RegExp(`/c/${PRIMARY}$`));
		await page.goto('/agent/workflows');
		await expect(page).toHaveURL(/\/agent\/work$/);
		await expect(page.getByRole('heading', { name: 'Ongoing work', level: 1 })).toBeVisible();
	});

	test('the primary conversation shows the workflow result card', async ({ page }) => {
		await open(page, `/c/${PRIMARY}`);
		const card = page.locator('[data-workflow-result="run-1"]');
		await expect(card).toBeVisible();
		await expect(card).toContainText('Morning digest');
		await expect(card).toContainText('Done');
		await expect(card.getByRole('link', { name: 'Open full result' })).toHaveAttribute('href', '/c/run-chat-1');
	});
});

test.describe('phone tab bar', () => {
	test.beforeEach(({}, info) => test.skip(info.project.name !== 'mobile', 'phone layout'));

	const bar = (page: Page) => page.locator('nav.dana-tabbar');
	const tab = (page: Page, name: string) => bar(page).getByRole('tab', { name });

	test('switches Chat and the agent without opening the drawer', async ({ page }) => {
		const mock = await open(page, `/c/${REGULAR}`);
		await expect(bar(page)).toBeVisible();
		await expect(bar(page).getByRole('tablist')).toBeVisible();
		await expect(tab(page, 'Chat')).toHaveAttribute('aria-selected', 'true');
		await expect(tab(page, 'Dana')).toHaveAttribute('aria-selected', 'false');
		await expect(page.getByText('Try Isfahan in May.')).toBeVisible();

		await tab(page, 'Dana').click();
		await expect(page).toHaveURL(new RegExp(`/c/${PRIMARY}$`));
		await expect(tab(page, 'Dana')).toHaveAttribute('aria-selected', 'true');
		await expect(tab(page, 'Chat')).toHaveAttribute('aria-selected', 'false');
		expect(mock.calls.filter((c) => c === 'POST /dana/agent/primary')).toHaveLength(1);
		expect(await sidebarVisible(page)).toBe(false);

		// Chat returns to the chat that was open before.
		await tab(page, 'Chat').click();
		await expect(page).toHaveURL(new RegExp(`/c/${REGULAR}$`));
		await expect(tab(page, 'Chat')).toHaveAttribute('aria-selected', 'true');
		expect(await sidebarVisible(page)).toBe(false);

		// Pressing Chat again starts a new chat.
		await tab(page, 'Chat').click();
		await expect(page).toHaveURL(/\/$/);
		expect(await sidebarVisible(page)).toBe(false);
	});

	test('is on the agent pages and the agent tab is marked there', async ({ page }) => {
		await open(page, '/agent/work');
		await expect(bar(page)).toBeVisible();
		await expect(tab(page, 'Dana')).toHaveAttribute('aria-selected', 'true');
		await page.goto('/tasks');
		await expect(bar(page)).toBeVisible();
		await expect(tab(page, 'Dana')).toHaveAttribute('aria-selected', 'true');
	});

	test('is absent without an agent and off the chat and agent pages', async ({ page }) => {
		await open(page, '/', { agentAvailable: false });
		await expect(page.locator('#sidebar-toggle-button')).toBeVisible();
		await expect(bar(page)).toHaveCount(0);
		await page.goto('/notes');
		await expect(bar(page)).toHaveCount(0);
	});

	test('hides while the composer has focus and returns after', async ({ page }) => {
		await open(page, '/');
		await expect(bar(page)).toBeVisible();
		await page.locator('#chat-input').first().click();
		await expect(bar(page)).toHaveCount(0);
		// The shell gives the space back.
		await expect(page.locator('html')).not.toHaveClass(/dana-tabbar-on/);
		await page.locator('#chat-input').first().blur();
		await expect(bar(page)).toBeVisible();
		await expect(page.locator('html')).toHaveClass(/dana-tabbar-on/);
	});

	test('the composer sits above the bar', async ({ page }) => {
		await open(page, '/');
		await expect(bar(page)).toBeVisible();
		const composer = page.locator('#chat-input').first();
		await expect(composer).toBeVisible();
		const [bottom, barTop] = await page.evaluate(() => [
			document.querySelector('#message-input-container')!.getBoundingClientRect().bottom,
			document.querySelector('nav.dana-tabbar')!.getBoundingClientRect().top
		]);
		expect(bottom).toBeLessThanOrEqual(barTop + 0.5);
		// 44px touch targets at least.
		const box = await tab(page, 'Chat').boundingBox();
		expect(box!.height).toBeGreaterThanOrEqual(44);
		expect(box!.width).toBeGreaterThanOrEqual(44);
	});

	test('a Dana chat has the assistant menu with the other pages', async ({ page }) => {
		await open(page, `/c/${PRIMARY}`);
		await page.locator('#dana-assistant-menu-button').click();
		const sheet = page.getByRole('dialog', { name: 'Dana menu' });
		await expect(sheet).toBeVisible();
		for (const name of ['Ongoing work', 'Memory', 'Tasks', 'Settings', 'Other conversations'])
			await expect(sheet.getByText(name, { exact: true })).toBeVisible();
		await sheet.getByRole('link', { name: 'Ongoing work' }).click();
		await expect(page).toHaveURL(/\/agent\/work$/);
		// A regular chat has no such button.
		await page.goto(`/c/${REGULAR}`);
		await expect(page.locator('#new-chat-button')).toHaveCount(1);
		await expect(page.locator('#dana-assistant-menu-button')).toHaveCount(0);
	});

	test('Other conversations opens the drawer with the agent group', async ({ page }) => {
		await open(page, `/c/${PRIMARY}`);
		await page.locator('#dana-assistant-menu-button').click();
		await page.getByRole('dialog', { name: 'Dana menu' }).getByText('Other conversations').click();
		await expect(page.locator('#dana-agent-group')).toBeVisible();
		await expect(page.locator('#dana-agent-group').getByRole('link', { name: /Trip planning/ })).toBeVisible();
	});
});

test.describe('ongoing work', () => {
	const calls = (mock, prefix: string) => mock.calls.filter((c) => c.startsWith(prefix));

	test('shows the card and its controls call the right routes', async ({ page }) => {
		const mock = await open(page, '/agent/work');
		const card = page.locator('[data-workflow-id="wf-digest"]');
		await expect(card).toBeVisible();
		await expect(card).toContainText('Morning digest');
		await expect(card).toContainText('A short news digest every morning');
		await expect(card).toContainText('Active');
		await expect(card).toContainText('Every day at 8:00 AM');
		await expect(card).toContainText('Next run');
		await expect(card).toContainText('Three stories about energy prices');
		await expect(card).toContainText('Delivered');
		await expect(card.getByRole('link', { name: 'Open full result' })).toHaveAttribute('href', '/c/run-chat-1');
		await expect(page.locator('a[href^="/automations"]')).toHaveCount(0);

		await card.getByRole('button', { name: 'Pause' }).click();
		await expect.poll(() => calls(mock, 'POST /workflows/wf-digest/pause')).toHaveLength(1);
		await page.locator('[data-segment="paused"]').click();
		await expect(card).toContainText('Paused');

		await card.getByRole('button', { name: 'Resume' }).click();
		await expect.poll(() => calls(mock, 'POST /workflows/wf-digest/resume')).toHaveLength(1);
		await page.locator('[data-segment="active"]').click();

		await card.getByRole('button', { name: 'Run now' }).click();
		await expect.poll(() => calls(mock, 'POST /workflows/wf-digest/run')).toHaveLength(1);

		// Stop asks first.
		await card.getByRole('button', { name: 'Stop' }).click();
		await expect(page.getByRole('dialog')).toBeVisible();
		expect(calls(mock, 'POST /workflows/wf-digest/stop')).toHaveLength(0);
		await page.getByRole('dialog').getByRole('button', { name: 'Stop' }).click();
		await expect.poll(() => calls(mock, 'POST /workflows/wf-digest/stop')).toHaveLength(1);
		await page.locator('[data-segment="ended"]').click();
		await expect(page.locator('[data-workflow-id="wf-digest"]')).toContainText('Ended');
		await expect(page.locator('a[href^="/automations"]')).toHaveCount(0);
	});

	test('recent results load on demand, with errors and delivery', async ({ page }) => {
		const mock = await open(page, '/agent/work');
		const card = page.locator('[data-workflow-id="wf-digest"]');
		await card.getByRole('button', { name: 'Show recent results' }).click();
		await expect.poll(() => calls(mock, 'GET /workflows/wf-digest/runs?limit=10')).toHaveLength(1);
		await expect(card.locator('[data-run-id="run-0"]')).toContainText('The news site did not answer.');
		await expect(card.locator('[data-run-id="run-0"]')).toContainText('Notification not delivered');
	});

	test('a failing workflow says so, with its error', async ({ page }) => {
		await open(page, '/agent/work', {
			workflows: [
				workflow({
					failing: true,
					last_run: {
						id: 'run-9',
						status: 'error',
						error: 'The mailbox is not connected.',
						chat_id: null,
						created_at: Math.floor(Date.now() / 1000) - 600,
						summary: '',
						delivery: null
					}
				})
			]
		});
		const card = page.locator('[data-workflow-id="wf-digest"]');
		await expect(card).toHaveAttribute('data-state', 'failing');
		await expect(card).toContainText('Failing');
		await expect(card).toContainText('The mailbox is not connected.');
	});

	test('Change with … opens the conversation with the composer prefilled', async ({ page }) => {
		await open(page, '/agent/work');
		await page.getByRole('button', { name: 'Change with Dana' }).click();
		await expect(page).toHaveURL(new RegExp(`/c/${PRIMARY}$`));
		await expect(page.locator('#chat-input')).toContainText('Change "Morning digest":');
	});

	test('the empty state opens the conversation', async ({ page }) => {
		const mock = await open(page, '/agent/work', { workflows: [] });
		await expect(page.getByText('Tell Dana about something you want done regularly')).toBeVisible();
		await expect(page.locator('a[href^="/automations"]')).toHaveCount(0);
		await page.getByRole('button', { name: 'Talk to Dana' }).click();
		await expect(page).toHaveURL(new RegExp(`/c/${PRIMARY}$`));
		expect(calls(mock, 'POST /dana/agent/primary').length).toBeGreaterThan(0);
	});
});

test.describe('RTL (fa-IR)', () => {
	test('the tab bar and the sidebar read right to left', async ({ page }, info) => {
		const mobile = info.project.name === 'mobile';
		await open(page, `/c/${PRIMARY}`, { locale: 'fa-IR', agentName: 'دانا' });
		await expect(page.locator('html')).toHaveAttribute('dir', 'rtl');
		if (mobile) {
			const bar = page.locator('nav.dana-tabbar');
			await expect(bar).toBeVisible();
			const chat = bar.getByRole('tab', { name: 'گفتگو' });
			const agent = bar.getByRole('tab', { name: 'دانا' });
			await expect(agent).toHaveAttribute('aria-selected', 'true');
			// Chat comes first, so in RTL it is on the right.
			const [chatBox, agentBox] = [await chat.boundingBox(), await agent.boundingBox()];
			expect(chatBox!.x).toBeGreaterThan(agentBox!.x);
			await expect(page.locator('[data-workflow-result]')).toContainText('انجام شد');
			await page.screenshot({ path: join(SHOTS, 'mobile-tabbar-fa.png') });
			await page.locator('#dana-assistant-menu-button').click();
			await expect(page.getByRole('dialog', { name: 'منوی دانا' })).toBeVisible();
			await page.screenshot({ path: join(SHOTS, 'mobile-assistant-menu-fa.png') });
		} else {
			const shortcut = page.locator('#dana-agent-shortcut');
			await expect(shortcut).toContainText('دانا');
			await expect(page.locator('#dana-agent-group')).toContainText('کارهای در جریان');
			const sidebar = await page.locator('#dana-agent-group').boundingBox();
			expect(sidebar!.x).toBeGreaterThan(640); // the sidebar is on the right
			await page.screenshot({ path: join(SHOTS, 'desktop-sidebar-fa.png') });
		}
	});

	test('Ongoing work in Persian, with Solar Hijri dates', async ({ page }, info) => {
		await open(page, '/agent/work', { locale: 'fa-IR', agentName: 'دانا' });
		const card = page.locator('[data-workflow-id="wf-digest"]');
		await expect(page.getByRole('heading', { name: 'کارهای در جریان', level: 1 })).toBeVisible();
		await expect(card).toContainText('هر روز ساعت');
		await expect(card).toContainText('فعال');
		await expect(card).toContainText('اجرای فوری');
		await expect(card).toContainText('متوقف کردن');
		await expect(card).toContainText('تغییر با دانا');
		await expect(card).toContainText('تحویل داده شده');
		await expect(card).toContainText(/[۰-۹]/); // Persian digits
		await expect(card).not.toContainText(/20\d\d/); // and no Gregorian year
		await page.screenshot({ path: join(SHOTS, `${info.project.name}-work-fa.png`), fullPage: false });
		await page.locator('[data-segment="paused"]').click();
		await expect(page.getByText('کار متوقف‌شده‌ای وجود ندارد.')).toBeVisible();
	});

	test('the empty state speaks Persian', async ({ page }, info) => {
		await open(page, '/agent/work', { locale: 'fa-IR', agentName: 'دانا', workflows: [] });
		await expect(page.getByText('به دانا بگویید چه کاری را مرتب برایتان انجام دهد')).toBeVisible();
		await page.screenshot({ path: join(SHOTS, `${info.project.name}-work-empty-fa.png`) });
	});
});

test.describe('agent experience', () => {
	const regenerate = (page: Page) => page.locator('button.regenerate-response-button');
	const edit = (page: Page) => page.locator('button.edit-user-message-button');

	test('the agent conversation has no model picker, regenerate or edit', async ({ page }) => {
		await open(page, `/c/${PRIMARY}`);
		await expect(page.locator('[data-workflow-result="run-1"]')).toBeVisible();
		await expect(page.locator('#dana-model-pill')).toHaveCount(0);
		await expect(page.locator('.dana-composer-model')).toHaveCount(0);
		await expect(page.locator('#model-selector-model-button')).toHaveCount(0);
		await expect(regenerate(page)).toHaveCount(0);
		await expect(edit(page)).toHaveCount(0);
	});

	test('a regular chat keeps its controls and never offers the agent engine', async ({ page }) => {
		await open(page, `/c/${REGULAR}`);
		await expect(page.getByText('Try Isfahan in May.')).toBeVisible();
		await expect(regenerate(page).first()).toBeAttached();
		await expect(edit(page).first()).toBeAttached();
		const picker = page
			.locator('#dana-model-pill, #model-selector-model-button, .dana-composer-model')
			.filter({ visible: true })
			.first();
		await expect(picker).toBeVisible();
		await picker.click();
		const sheet = page.locator('[role="dialog"], #model-selector-list').filter({ visible: true }).first();
		await expect(sheet.getByText('GPT Mini').first()).toBeVisible();
		await expect(sheet.getByText('Dana', { exact: true })).toHaveCount(0);
	});
});
