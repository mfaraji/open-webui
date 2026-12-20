// @ts-nocheck -- compiled by the Playwright runner image, whose @playwright/test types are not installed in the app.
//
// Chat and the personal agent are two experiences: each has its own sidebar, neither shows the other's
// conversations, and switching between them returns to where each was left. Every /api request is
// mocked (fixtures.ts); the server-side filtering itself is covered by backend/tests/test_dana_separation.py.
import { expect, test, type Page } from '@playwright/test';

import { FITNESS, PRIMARY, REGULAR, WORK, mockApp, type Options } from './fixtures';

const open = async (page: Page, path: string, options: Options = {}) => {
	const mock = await mockApp(page, { history: true, ...options });
	await page.goto(path);
	return mock;
};

const agentNav = (page: Page) => page.locator('#dana-agent-sidebar');
// Chat's history row for the regular chat "Travel".
const history = (page: Page) =>
	page.locator(`a[href="/c/${REGULAR}"]`).filter({ hasText: 'Travel' });
// Chat's own entries, which never appear in the agent's sidebar or rail.
const CHAT_ONLY = [
	'#sidebar-new-chat-button',
	'#sidebar-search-button',
	'#sidebar-notes-button',
	'#sidebar-workspace-button',
	'#sidebar-automations-button'
];

// How many elements matching the selector are actually on screen (laid out and not hidden).
const shown = (page: Page, selector: string) =>
	page
		.locator(selector)
		.evaluateAll(
			(els) =>
				els.filter(
					(el) => el.getClientRects().length > 0 && getComputedStyle(el).visibility !== 'hidden'
				).length
		);

const expectAgentSidebarOnly = async (page: Page) => {
	const nav = agentNav(page);
	await expect(nav).toBeVisible();
	for (const name of [
		'Today',
		'Conversation',
		'Needs attention',
		'Fitness',
		'Ongoing work',
		'Tasks',
		'Memory',
		'Settings'
	])
		await expect(nav.getByText(name, { exact: true }).first()).toBeVisible();
	// Never Chat's conversations, history sections or tools.
	await expect(history(page)).toHaveCount(0);
	await expect(page.getByText('Other conversations')).toHaveCount(0);
	for (const id of CHAT_ONLY) await expect.poll(() => shown(page, id), id).toBe(0);
};

test.describe('desktop: two experiences', () => {
	test.beforeEach(({}, info) => test.skip(info.project.name !== 'desktop', 'desktop layout'));

	test('Chat lists only Chat’s conversations and the agent only its own places', async ({
		page
	}) => {
		await open(page, '/');
		// Chat: its history, New Chat, search and tools; nothing of the agent's but the one shortcut.
		await expect(history(page)).toBeVisible();
		await expect(page.locator('a#sidebar-new-chat-button')).toBeVisible();
		await expect(page.locator('#sidebar-search-button')).toBeVisible();
		await expect(agentNav(page)).toHaveCount(0);
		for (const name of ['Conversation', 'Fitness'])
			await expect(page.getByText(name, { exact: true })).toHaveCount(0);

		await page.locator('#dana-agent-shortcut a').click();
		await expect(page).toHaveURL(/\/agent$/);
		await expectAgentSidebarOnly(page);

		// Every agent place keeps the agent's sidebar: channels and pages alike.
		await agentNav(page).getByRole('link', { name: 'Fitness' }).click();
		await expect(page).toHaveURL(new RegExp(`/c/${FITNESS}$`));
		await expectAgentSidebarOnly(page);
		for (const href of [
			'/agent/attention',
			'/agent/work',
			'/tasks',
			'/agent/memory',
			'/agent/settings'
		]) {
			await agentNav(page).locator(`a[href="${href}"]`).click();
			await expect(page).toHaveURL(new RegExp(`${href}$`));
			await expectAgentSidebarOnly(page);
		}
	});

	test('the collapsed sidebar carries only the agent’s places in the agent, and Chat’s in Chat', async ({
		page
	}) => {
		await open(page, `/c/${PRIMARY}`);
		await expect(agentNav(page)).toBeVisible();
		await page.getByRole('button', { name: 'Close Sidebar' }).first().click();
		const rail = page.locator('#dana-agent-rail');
		await expect(rail).toBeVisible();
		const labels = await rail
			.locator('a, button')
			.evaluateAll((els) => els.map((el) => el.getAttribute('aria-label')));
		expect(labels).toEqual([
			'Chat',
			'Today',
			'Conversation',
			'Needs attention',
			'Ongoing work',
			'Tasks',
			'Channels',
			'Memory',
			'Settings'
		]);
		const collapsed = page.locator('#sidebar[role="navigation"]');
		for (const name of ['New chat', 'Search', 'Notes', 'Workspace', 'Automations'])
			await expect(
				collapsed
					.getByRole('link', { name, exact: true })
					.or(collapsed.getByRole('button', { name, exact: true }))
			).toHaveCount(0);

		// Its pages open without opening the sidebar; Channels opens it, where they are listed.
		await rail.getByRole('link', { name: 'Memory' }).click();
		await expect(page).toHaveURL(/\/agent\/memory$/);
		await expect(rail).toBeVisible();
		await rail.getByRole('button', { name: 'Channels' }).click();
		await expect(agentNav(page).getByRole('link', { name: 'Fitness' })).toBeVisible();

		// Back in Chat, the rail is Chat's again.
		await agentNav(page).locator('#dana-back-to-chat').click();
		await page.getByRole('button', { name: 'Close Sidebar' }).first().click();
		await expect(page.locator('#dana-agent-rail')).toHaveCount(0);
		await expect(collapsed.getByRole('link', { name: 'New chat' })).toBeVisible();
	});

	test('Chat returns to its last place; the assistant always opens on Today', async ({ page }) => {
		await open(page, `/c/${REGULAR}`);
		await expect(page.getByText('Try Isfahan in May.')).toBeVisible();
		// The first switch opens Today.
		await page.locator('#dana-agent-shortcut a').click();
		await expect(page).toHaveURL(/\/agent$/);
		await page.locator('#dana-main-conversation').click();
		await expect(page).toHaveURL(new RegExp(`/c/${PRIMARY}$`));
		await agentNav(page).getByRole('link', { name: 'Fitness' }).click();
		await expect(page).toHaveURL(new RegExp(`/c/${FITNESS}$`));

		// Chat returns to the chat that was open; the way into the assistant is always Today.
		await agentNav(page).locator('#dana-back-to-chat').click();
		await expect(page).toHaveURL(new RegExp(`/c/${REGULAR}$`));
		await expect(page.getByText('Try Isfahan in May.')).toBeVisible();
		await expect(page.locator('#dana-agent-shortcut a')).toHaveAttribute('href', '/agent');
		await page.locator('#dana-agent-shortcut a').click();
		await expect(page).toHaveURL(/\/agent$/);

		// A page does not change the way in.
		await agentNav(page).locator('a[href="/agent/memory"]').click();
		await agentNav(page).locator('#dana-back-to-chat').click();
		await expect(page).toHaveURL(new RegExp(`/c/${REGULAR}$`));
		await page.locator('#dana-agent-shortcut a').click();
		await expect(page).toHaveURL(/\/agent$/);
	});

	test('a link to work sent to the agent opens in the agent before the chat has loaded', async ({
		page
	}) => {
		const mock = await open(page, `/c/${WORK}`, { slowChats: 12000 });
		// The server says whose it is; the sidebar does not wait for the chat (as from a notification).
		await expect(agentNav(page)).toBeVisible();
		await expect(page.getByText('Train options for Friday are ready.')).toHaveCount(0);
		await expect(history(page)).toHaveCount(0);
		expect(mock.calls).toContain(`GET /dana/chats/${WORK}/experience`);
		await expect(page.getByText('Train options for Friday are ready.')).toBeVisible({
			timeout: 20000
		});
		// It is reachable, but not listed: the agent's sidebar has no general history.
		await expect(agentNav(page).getByText('Plan the trip')).toHaveCount(0);
	});

	test('a link to a regular chat opens in Chat', async ({ page }) => {
		await open(page, `/c/${REGULAR}`);
		await expect(page.getByText('Try Isfahan in May.')).toBeVisible();
		await expect(agentNav(page)).toHaveCount(0);
		await expect(history(page)).toBeVisible();
	});
});

test.describe('phone: two experiences', () => {
	test.beforeEach(({}, info) => test.skip(info.project.name !== 'mobile', 'phone layout'));

	const tab = (page: Page, which: 'chat' | 'agent') => page.locator(`#dana-phone-tab-${which}`);

	test('each drawer lists only its own experience, and the tabs return to where each was left', async ({
		page
	}) => {
		await open(page, `/c/${REGULAR}`);
		await expect(page.getByText('Try Isfahan in May.')).toBeVisible();
		// Chat's drawer: its history, nothing of the agent's.
		await page.getByRole('button', { name: 'Open Sidebar' }).first().click();
		await expect(history(page)).toBeVisible();
		await expect(agentNav(page)).toHaveCount(0);
		await history(page).click();
		await expect(page).toHaveURL(new RegExp(`/c/${REGULAR}$`));

		await tab(page, 'agent').click();
		await expect(page).toHaveURL(new RegExp(`/c/${PRIMARY}$`));
		await page.getByRole('button', { name: 'Open Sidebar' }).first().click();
		await expectAgentSidebarOnly(page);
		await agentNav(page).getByRole('link', { name: 'Fitness' }).click();
		await expect(page).toHaveURL(new RegExp(`/c/${FITNESS}$`));

		await tab(page, 'chat').click();
		await expect(page).toHaveURL(new RegExp(`/c/${REGULAR}$`));
		await tab(page, 'agent').click();
		await expect(page).toHaveURL(new RegExp(`/c/${FITNESS}$`));
		await expect(tab(page, 'agent')).toHaveAttribute('aria-selected', 'true');
	});

	test('a notification’s link to work sent to the agent opens on the agent’s tab', async ({
		page
	}) => {
		await open(page, `/c/${WORK}`, { slowChats: 12000 });
		await expect(tab(page, 'agent')).toHaveAttribute('aria-selected', 'true');
		// Before the chat itself has arrived.
		await expect(page.getByText('Train options for Friday are ready.')).toHaveCount(0);
		await page.getByRole('button', { name: 'Open Sidebar' }).first().click();
		await expectAgentSidebarOnly(page);
	});
});

test('neither sidebar is drawn while a deep-linked conversation is being classified', async ({
	page
}, info) => {
	await open(page, `/c/${WORK}`, { slowExperience: 4000 });
	if (info.project.name === 'mobile')
		await page
			.locator('#sidebar-toggle-button, [aria-label="Open Sidebar"]')
			.first()
			.click()
			.catch(() => {});
	// The server has not answered yet: no Chat history or Chat tools, and no agent sidebar either.
	await page.waitForTimeout(1500);
	await expect(agentNav(page)).toHaveCount(0);
	await expect(history(page)).toHaveCount(0);
	for (const id of CHAT_ONLY) expect(await shown(page, id), id).toBe(0);
	// Once it has: the agent's sidebar, and never Chat's.
	if (info.project.name === 'mobile') {
		await expect
			.poll(() => shown(page, '#dana-agent-sidebar'), { timeout: 15000 })
			.toBeGreaterThan(0);
	} else {
		await expectAgentSidebarOnly(page);
	}
	await expect(history(page)).toHaveCount(0);
});

test('refresh and back keep each page in its own experience and remember where each was left', async ({
	page
}, info) => {
	const phone = info.project.name === 'mobile';
	const toAgent = () =>
		phone
			? page.locator('#dana-phone-tab-agent').click()
			: page.locator('#dana-agent-shortcut a').click();
	const inAgent = async () => {
		if (phone)
			await expect(page.locator('#dana-phone-tab-agent')).toHaveAttribute('aria-selected', 'true');
		else await expect(agentNav(page)).toBeVisible();
		await expect(history(page)).toHaveCount(0);
	};
	const inChat = async () => {
		if (phone)
			await expect(page.locator('#dana-phone-tab-chat')).toHaveAttribute('aria-selected', 'true');
		else await expect(history(page)).toBeVisible();
		await expect(agentNav(page)).toHaveCount(0);
	};

	await open(page, `/c/${REGULAR}`);
	await expect(page.getByText('Try Isfahan in May.')).toBeVisible();
	await toAgent();
	await expect(page).toHaveURL(new RegExp(`/c/${PRIMARY}$`));
	await page.goto(`/c/${FITNESS}`);
	await inAgent();

	// Refresh: still the agent, still the channel.
	await page.reload();
	await expect(page).toHaveURL(new RegExp(`/c/${FITNESS}$`));
	await inAgent();

	// Back: each earlier page comes back in its own experience.
	await page.goBack();
	await expect(page).toHaveURL(new RegExp(`/c/${PRIMARY}$`));
	await inAgent();
	await page.goBack();
	await expect(page).toHaveURL(new RegExp(`/c/${REGULAR}$`));
	await inChat();
	await expect(page.getByText('Try Isfahan in May.')).toBeVisible();

	// Going back passed through the main conversation, so that is the agent's last place; it is kept
	// for the tab (session storage) across a refresh in Chat.
	await page.reload();
	await inChat();
	await toAgent();
	await expect(page).toHaveURL(new RegExp(`/c/${PRIMARY}$`));
	await inAgent();
});
