// @ts-nocheck -- compiled by the Playwright runner image, whose @playwright/test types are not installed in the app.
import { expect, test, type Page } from '@playwright/test';
import { mkdirSync } from 'node:fs';
import { join } from 'node:path';

import { FITNESS, PRIMARY, REGULAR, channel, mockApp, workflow, type Options } from './fixtures';

const SHOTS = join(__dirname, 'screenshots');
mkdirSync(SHOTS, { recursive: true });

const open = async (page: Page, path: string, options: Options = {}) => {
	const mock = await mockApp(page, options);
	await page.goto(path);
	return mock;
};

const regenerate = (page: Page) => page.locator('button.regenerate-response-button');
const edit = (page: Page) => page.locator('button.edit-user-message-button');

const sidebarVisible = (page: Page) => page.locator('a#sidebar-new-chat-button').isVisible();

test.describe('desktop sidebar', () => {
	test.beforeEach(({}, info) => test.skip(info.project.name !== 'desktop', 'desktop layout'));

	test('the pinned shortcut opens Today in one click, the Conversation one more', async ({
		page
	}) => {
		const mock = await open(page, '/');
		const shortcut = page.locator('#dana-agent-shortcut a');
		await expect(shortcut).toBeVisible();
		await expect(shortcut).toContainText('Assistant');
		await shortcut.click();
		await expect(page).toHaveURL(/\/agent$/);
		await expect(page.getByRole('heading', { name: 'Today', level: 1 })).toBeVisible();
		await page.locator('#dana-main-conversation').click();
		await expect(page).toHaveURL(new RegExp(`/c/${PRIMARY}$`));
		expect(mock.calls.filter((c) => c === 'POST /dana/agent/primary')).toHaveLength(1);
		// It is highlighted while an assistant page or chat is open.
		await expect(shortcut).toHaveAttribute('aria-current', 'page');
		await expect(page.getByText('Three stories about energy prices')).toBeVisible();
	});

	test('Chat keeps its history and New Chat; the agent has its own sidebar', async ({ page }) => {
		await open(page, '/');
		// Regular Chat: unchanged, with the agent one click away.
		await expect(page.locator('a#sidebar-new-chat-button')).toBeVisible();
		await expect(page.locator('#dana-agent-shortcut')).toBeVisible();
		await expect(page.locator('#dana-agent-sidebar')).toHaveCount(0);
		await page.locator('#dana-agent-shortcut a').click();
		await expect(page).toHaveURL(/\/agent$/);
		// With the agent: Today, Conversation, channels and its pages; no chat history, no New Chat.
		const nav = page.locator('#dana-agent-sidebar');
		await expect(nav).toBeVisible();
		await expect(page.locator('a#sidebar-new-chat-button')).toBeHidden();
		await expect(page.locator('#sidebar-search-button')).toBeHidden();
		await expect(nav.locator('#dana-overview-link')).toHaveAttribute('aria-current', 'page');
		await expect(nav.getByRole('link', { name: 'Fitness' })).toHaveAttribute(
			'href',
			`/c/${FITNESS}`
		);
		const pages = nav.locator('a[href^="/agent"], a[href="/tasks"]');
		expect(await pages.evaluateAll((els) => els.map((el) => el.getAttribute('href')))).toEqual([
			'/agent',
			'/agent/attention',
			'/agent/work',
			'/tasks',
			'/agent/memory',
			'/agent/settings'
		]);
		// "Chat" goes back to regular Chat.
		await nav.locator('#dana-back-to-chat').click();
		await expect(page.locator('#dana-agent-sidebar')).toHaveCount(0);
		await expect(page.locator('a#sidebar-new-chat-button')).toBeVisible();
	});

	test('a channel opens in one click, with its own name and history', async ({ page }) => {
		await open(page, `/c/${PRIMARY}`);
		await page.locator('#dana-agent-sidebar').getByRole('link', { name: 'Fitness' }).click();
		await expect(page).toHaveURL(new RegExp(`/c/${FITNESS}$`));
		await expect(page.getByText('Done: three sessions')).toBeVisible();
		// The same agent experience as the main conversation: no model to pick, no regenerate or edit.
		await expect(page.locator('#model-selector-model-button')).toHaveCount(0);
		await expect(regenerate(page)).toHaveCount(0);
		await expect(edit(page)).toHaveCount(0);
		await expect(page.getByText('Three stories about energy prices')).toHaveCount(0);
		await expect(
			page.locator('#dana-agent-sidebar').getByRole('link', { name: 'Fitness' })
		).toHaveAttribute('aria-current', 'page');
	});

	test('create, rename, archive and delete a channel by hand', async ({ page }) => {
		const mock = await open(page, `/c/${PRIMARY}`);
		const nav = page.locator('#dana-agent-sidebar');
		// Create: a name and nothing else to configure.
		await nav.locator('#dana-new-channel').click();
		await nav.locator('#dana-new-channel-name').fill('fitness');
		await expect(nav.getByText('There is already a channel with this name')).toBeVisible();
		await nav.locator('#dana-new-channel-name').fill('Travel');
		await nav.getByRole('button', { name: 'Create' }).click();
		await expect(page).toHaveURL(/\/c\/channel-chat-2$/);
		await expect(nav.getByRole('link', { name: 'Travel' })).toBeVisible();
		expect(mock.calls).toContain('POST /channels');
		// Rename keeps the same conversation.
		await nav.getByRole('button', { name: 'Manage Travel' }).click();
		await nav.getByRole('button', { name: 'Rename' }).click();
		await nav.getByRole('textbox', { name: 'Rename channel' }).fill('Trips');
		await nav.getByRole('textbox', { name: 'Rename channel' }).press('Enter');
		await expect(nav.getByRole('link', { name: 'Trips' })).toHaveAttribute(
			'href',
			'/c/channel-chat-2'
		);
		// Archive moves it under Archived, from where it comes back.
		await nav.getByRole('button', { name: 'Manage Trips' }).click();
		await nav.getByRole('button', { name: 'Archive' }).click();
		await expect(nav.getByRole('link', { name: 'Trips' })).toHaveCount(0);
		await nav.getByRole('button', { name: 'Archived (1)' }).click();
		await nav.getByRole('button', { name: 'Restore Trips' }).click();
		await expect(nav.getByRole('link', { name: 'Trips' })).toBeVisible();
		// Archiving a channel with ongoing work warns first that the work keeps running there.
		await nav.getByRole('button', { name: 'Manage Fitness' }).click();
		await nav.getByRole('button', { name: 'Archive' }).click();
		await expect(
			page.getByText(/ongoing work \(1\) keeps running and reporting there/)
		).toBeVisible();
		await page.getByRole('button', { name: 'Cancel' }).click();
		await expect(nav.getByRole('link', { name: 'Fitness' })).toBeVisible();
		expect(mock.calls.filter((call) => call === 'PATCH /channels/ch-fitness')).toHaveLength(0);
		await nav.getByRole('button', { name: 'Manage Fitness' }).click();
		await nav.getByRole('button', { name: 'Archive' }).click();
		await page.getByRole('button', { name: 'Archive' }).last().click();
		// Under Archived (still open from before), from where it comes back.
		await expect(nav.getByRole('button', { name: 'Restore Fitness' })).toBeVisible();
		expect(mock.calls).toContain('PATCH /channels/ch-fitness');
		await nav.getByRole('button', { name: 'Restore Fitness' }).click();
		await expect(nav.getByRole('link', { name: 'Fitness' })).toBeVisible();
		// Delete asks first, says the work is kept, and leaves the deleted channel for the main one.
		await nav.getByRole('button', { name: 'Manage Fitness' }).click();
		await nav.getByRole('button', { name: 'Delete' }).click();
		await expect(
			page.getByText(/ongoing work \(1\) is kept and moves to the main conversation/)
		).toBeVisible();
		await page.getByRole('button', { name: 'Delete' }).last().click();
		await expect(nav.getByRole('link', { name: 'Fitness' })).toHaveCount(0);
		expect(mock.calls).toContain('DELETE /channels/ch-fitness');
		// The main conversation has no manage menu at all.
		await expect(nav.getByRole('button', { name: /Manage Conversation/ })).toHaveCount(0);
	});

	test('the Channels section folds and remembers it', async ({ page }) => {
		await open(page, `/c/${PRIMARY}`);
		const toggle = page.locator('#dana-agent-sidebar').getByRole('button', { name: 'Channels' });
		await expect(toggle).toHaveAttribute('aria-expanded', 'true');
		await toggle.click();
		await expect(page.locator('#dana-channel-list')).toHaveCount(0);
		expect(await page.evaluate(() => localStorage.getItem('dana-channels-open'))).toBe('false');
		await page.reload();
		await expect(page.locator('#dana-channel-list')).toHaveCount(0);
	});

	test('the desktop sidebar collapses and opens again in the agent', async ({ page }) => {
		await open(page, `/c/${PRIMARY}`);
		await expect(page.locator('#dana-agent-sidebar')).toBeVisible();
		const shell = page.locator('div[role="navigation"][data-state]');
		await page.getByRole('button', { name: 'Close Sidebar' }).first().click();
		await expect(shell).toHaveAttribute('data-state', 'false');
		await page.getByRole('button', { name: 'Open Sidebar' }).first().click();
		await expect(shell).toHaveAttribute('data-state', 'true');
		await expect(page.locator('#dana-agent-sidebar')).toBeVisible();
	});

	test('nothing agent-related shows when the agent is not available', async ({ page }) => {
		await open(page, '/', { agentAvailable: false });
		await expect(page.locator('a#sidebar-new-chat-button')).toBeVisible();
		await expect(page.locator('#dana-agent-shortcut')).toHaveCount(0);
		await expect(page.locator('#dana-agent-sidebar')).toHaveCount(0);
	});

	test('/agent is Today, the conversation stays reachable, and /agent/workflows goes to Ongoing work', async ({
		page
	}) => {
		await open(page, '/agent');
		await expect(page).toHaveURL(/\/agent$/);
		await expect(page.getByRole('heading', { name: 'Today', level: 1 })).toBeVisible();
		await page.goto(`/c/${PRIMARY}`);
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
		await expect(card.getByRole('link', { name: 'Open full result' })).toHaveAttribute(
			'href',
			'/c/run-chat-1'
		);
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

	test('the drawer of a Dana chat is the agent’s: main, channels and pages', async ({ page }) => {
		await open(page, `/c/${PRIMARY}`);
		await expect(page.locator('#dana-assistant-menu-button')).toHaveCount(0);
		// No New Chat in the agent's bar.
		await expect(page.locator('nav .dana-topbar-button[aria-label="New chat"]')).toHaveCount(0);
		await page.getByRole('button', { name: 'Open Sidebar' }).first().click();
		const nav = page.locator('#dana-agent-sidebar');
		await expect(nav).toBeVisible();
		for (const name of [
			'Today',
			'Conversation',
			'Needs attention',
			'Ongoing work',
			'Tasks',
			'Memory',
			'Settings'
		])
			await expect(nav.getByText(name, { exact: true })).toBeVisible();
		await nav.getByRole('link', { name: 'Fitness' }).click();
		await expect(page).toHaveURL(new RegExp(`/c/${FITNESS}$`));
		// The drawer closes.
		await expect(page.locator('div[role="navigation"][data-state]')).toHaveAttribute(
			'data-state',
			'false'
		);
		// The bar names the channel.
		await expect(page.locator('.dana-topbar-title').first()).toContainText('# Fitness');
		// The tab bar marks the agent in a channel too.
		await expect(page.locator('#dana-phone-tab-agent')).toHaveAttribute('aria-selected', 'true');
		// A regular chat keeps Chat's drawer.
		await page.goto(`/c/${REGULAR}`);
		await page.getByRole('button', { name: 'Open Sidebar' }).first().click();
		await expect(page.locator('a#sidebar-new-chat-button')).toBeVisible();
		await expect(page.locator('#dana-agent-sidebar')).toHaveCount(0);
	});
});

test.describe('channels and delegation', () => {
	test.beforeEach(({}, info) => test.skip(info.project.name !== 'desktop', 'desktop layout'));

	test('Send to Dana can report in a channel', async ({ page }) => {
		const sent: any[] = [];
		await mockApp(page);
		await page.route('**/api/v1/dana/delegations', (route) => {
			if (route.request().method() !== 'POST') return route.fulfill({ status: 200, json: [] });
			const body = JSON.parse(route.request().postData()!);
			sent.push(body);
			return route.fulfill({
				status: 200,
				json: {
					id: 'd9',
					...body,
					source_title: 'Travel',
					message_count: 1,
					files: [],
					dana_chat_id: 'linked-9',
					status: 'queued',
					proposal_id: null,
					summary: null,
					error: null,
					created_at: 0,
					updated_at: 0
				}
			});
		});
		await page.goto(`/c/${REGULAR}`);
		await page.getByRole('button', { name: 'Send to Dana' }).last().click();
		const sheet = page.getByRole('dialog', { name: 'Send to Dana' });
		await expect(sheet).toBeVisible();
		await sheet.locator('#send-to-dana-channel').selectOption({ label: '# Fitness' });
		await sheet.getByRole('textbox').fill('Add this to my training plan');
		await sheet.getByRole('button', { name: 'Send to Dana' }).click();
		await expect.poll(() => sent.length).toBe(1);
		expect(sent[0].channel_id).toBe('ch-fitness');
		expect(sent[0].mode).toBe('send');
		// The linked chat does not show up in the agent's sidebar.
		await page.goto(`/c/${PRIMARY}`);
		await expect(page.locator('#dana-agent-sidebar')).not.toContainText('linked-9');
	});

	test('ongoing work says which channel it reports in', async ({ page }) => {
		await open(page, '/agent/work', {
			workflows: [
				workflow({
					id: 'wf-workout',
					name: 'Workout plan',
					channel: { id: 'ch-fitness', name: 'Fitness', chat_id: FITNESS }
				}),
				workflow()
			]
		});
		const cards = page.locator('[data-reports-in]');
		await expect(cards.first()).toContainText('# Fitness');
		await expect(cards.first().getByRole('link', { name: '# Fitness' })).toHaveAttribute(
			'href',
			`/c/${FITNESS}`
		);
		await expect(cards.nth(1)).toContainText('Conversation');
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
		await expect(card.getByRole('link', { name: 'Open full result' })).toHaveAttribute(
			'href',
			'/c/run-chat-1'
		);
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
		await expect(card.locator('[data-run-id="run-0"]')).toContainText(
			'The news site did not answer.'
		);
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
		// Lifecycle (still active) and execution (failed) are separate.
		await expect(card).toHaveAttribute('data-lifecycle', 'active');
		await expect(card).toHaveAttribute('data-execution', 'failed');
		await expect(card.locator('[data-execution-badge]')).toContainText('Failed');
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
			const chat = bar.getByRole('tab', { name: 'گفت‌وگو' });
			const agent = bar.getByRole('tab', { name: 'دانا' });
			await expect(agent).toHaveAttribute('aria-selected', 'true');
			// Chat comes first, so in RTL it is on the right.
			const [chatBox, agentBox] = [await chat.boundingBox(), await agent.boundingBox()];
			expect(chatBox!.x).toBeGreaterThan(agentBox!.x);
			await expect(page.locator('[data-workflow-result]')).toContainText('انجام شد');
			await page.screenshot({ path: join(SHOTS, 'mobile-tabbar-fa.png') });
			await page.getByRole('button', { name: 'باز کردن نوار کناری' }).first().click();
			const nav = page.locator('#dana-agent-sidebar');
			await expect(nav).toContainText('گفتگوی اصلی');
			await expect(nav).toContainText('کانال‌ها');
			await page.screenshot({ path: join(SHOTS, 'mobile-agent-drawer-fa.png') });
		} else {
			const nav = page.locator('#dana-agent-sidebar');
			await expect(nav).toContainText('گفتگوی اصلی');
			await expect(nav).toContainText('کارهای در جریان');
			await expect(nav.getByRole('link', { name: 'Fitness' })).toBeVisible();
			const sidebar = await nav.boundingBox();
			expect(sidebar!.x).toBeGreaterThan(640); // the sidebar is on the right
			await page.screenshot({ path: join(SHOTS, 'desktop-agent-sidebar-fa.png') });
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
		await page.screenshot({
			path: join(SHOTS, `${info.project.name}-work-fa.png`),
			fullPage: false
		});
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
		const sheet = page
			.locator('[role="dialog"], #model-selector-list')
			.filter({ visible: true })
			.first();
		await expect(sheet.getByText('GPT Mini').first()).toBeVisible();
		await expect(sheet.getByText('Dana', { exact: true })).toHaveCount(0);
	});
});

test.describe('external actions', () => {
	const unconfirmed = {
		id: 'prop-send',
		user_id: 'u1',
		chat_id: PRIMARY,
		message_id: null,
		title: 'Morning digest',
		status: 'partial',
		created_at: 0,
		updated_at: 0,
		items: [
			{
				id: 'i1',
				kind: 'integration_call',
				status: 'unverified',
				error: 'No answer from the integration (timed out)',
				show: { title: 'Send the digest on Telegram' }
			},
			{
				id: 'i2',
				kind: 'integration_call',
				status: 'done',
				error: null,
				evidence: { id: 'msg-77' },
				show: { title: 'Send the summary by email' }
			}
		]
	};

	for (const locale of ['en-US', 'fa-IR']) {
		test(`a change without confirmation is never shown as done, and the person settles it (${locale})`, async ({
			page
		}, info) => {
			const mock = await mockApp(page, { proposal: unconfirmed, locale });
			await page.goto(`/c/${PRIMARY}`);
			const card = page
				.locator(`section[aria-label]`)
				.filter({ hasText: 'Send the digest on Telegram' });
			await expect(card).toBeVisible();
			const fa = locale === 'fa-IR';
			await expect(
				card.getByText(fa ? 'تأییدنشده' : 'Not confirmed', { exact: true })
			).toBeVisible();
			await expect(
				card.getByText('No answer from the integration', { exact: false })
			).toBeVisible();
			// The confirmed one names what confirms it.
			await expect(card.getByText('msg-77', { exact: false })).toBeVisible();
			await card.screenshot({
				path: join(SHOTS, `proposal-unconfirmed-${locale}-${info.project.name}.png`)
			});
			// No "Retry failed": an unconfirmed change is only sent again by an explicit choice.
			await expect(card.getByRole('button', { name: /Retry failed|تلاش دوباره/ })).toHaveCount(0);
			await expect(
				card.getByRole('button', { name: fa ? 'ارسال دوباره' : 'Send again' })
			).toBeVisible();
			await card.getByRole('button', { name: fa ? 'انجام شد' : 'It went through' }).click();
			await expect
				.poll(() => mock.calls)
				.toContain('POST /dana/proposals/prop-send/items/i1/resolve');
			await expect(
				card.getByText(fa ? 'شما تأیید کردید که انجام شد' : 'You confirmed it went through')
			).toBeVisible();
			await expect(
				card.getByRole('button', { name: fa ? 'ارسال دوباره' : 'Send again' })
			).toHaveCount(0);
		});
	}
});

test.describe('message sides', () => {
	// Your messages sit on the right in every language; the assistant's reply
	// starts from the language's start side.
	for (const locale of ['en-US', 'fa-IR']) {
		for (const text of ['Hello', 'سلام دانا']) {
			test(`your message "${text}" sits on the right (${locale})`, async ({ page }) => {
				await mockApp(page, { locale, ownText: text });
				await page.goto(`/c/${PRIMARY}`);
				const mine = page.getByText(text, { exact: true }).first();
				const reply = page.getByText('Three stories about energy prices', { exact: false }).first();
				await expect(mine).toBeVisible();
				await expect(reply).toBeVisible();
				const row = (await page.locator('#message-m1').boundingBox())!;
				const bubble = (await mine.boundingBox())!;
				const answer = (await reply.boundingBox())!;
				const mineMid = bubble.x + bubble.width / 2;
				expect(mineMid).toBeGreaterThan(row.x + row.width / 2);
				expect(answer.x).toBeLessThan(mineMid);
			});
		}
	}
});
