import { describe, expect, it } from 'vitest';

import { agentPages, isOnPage } from '$dana/lib/agentPages';
import { isAgentRoute } from '$dana/lib/stores/agent';
import { experienceOfPath, showsPhoneTabBar } from '$dana/lib/stores/phoneNav';
import { pageTabKey } from '$lib/components/chat/Tabs/tabs';

describe('agent pages', () => {
	it('lists Overview first and the operational pages before Memory and Settings', () => {
		expect(agentPages.map((page) => page.href)).toEqual([
			'/agent',
			'/agent/attention',
			'/agent/work',
			'/tasks',
			'/agent/memory',
			'/agent/settings'
		]);
	});

	it('marks Overview only on /agent, the others on their subpages too', () => {
		expect(isOnPage('/agent', '/agent')).toBe(true);
		expect(isOnPage('/agent/work', '/agent')).toBe(false);
		expect(isOnPage('/agent/work', '/agent/work')).toBe(true);
		expect(isOnPage('/tasks/abc', '/tasks')).toBe(true);
		expect(isOnPage('/agent/workflows', '/agent/work')).toBe(false);
	});

	it('treats every page as the assistant and shows the phone tab bar', () => {
		for (const page of agentPages) {
			expect(isAgentRoute(page.href)).toBe(true);
			expect(experienceOfPath(page.href)).toBe('agent');
			expect(showsPhoneTabBar(page.href)).toBe(true);
		}
		expect(isAgentRoute('/tasks/abc')).toBe(true);
	});

	it('never lets upstream tab routing capture them (it once sent /tasks to a disabled view)', () => {
		for (const path of [...agentPages.map((page) => page.href), '/tasks/abc', '/agent/workflows'])
			expect(pageTabKey(new URL(path, 'https://dana.test'))).toBeNull();
		// Chat conversations still open as tabs.
		expect(pageTabKey(new URL('/c/abc', 'https://dana.test'))).toBe('/c/abc');
	});
});
