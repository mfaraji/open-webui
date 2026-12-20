import { describe, expect, it } from 'vitest';

import { danaToolLabels, humanToolName } from '$dana/lib/toolLabels';

const t = (key: string) => key;

describe('danaToolLabels', () => {
	it('words the assistant’s own tools for people', () => {
		expect(danaToolLabels(t, 'propose_actions')).toEqual([
			'Preparing changes for your approval',
			'Proposed changes for your approval',
			'Failed to prepare changes'
		]);
		expect(danaToolLabels(t, 'run_workflow_now')?.[1]).toBe('Started a run');
		expect(danaToolLabels(t, 'archive_channel')?.[0]).toBe('Archiving a channel');
	});
	it('is null for tools it does not know', () => {
		expect(danaToolLabels(t, 'search_web')).toBeNull();
		expect(danaToolLabels(t, undefined)).toBeNull();
	});
	it('never returns an identifier as a label', () => {
		for (const name of ['propose_actions', 'list_my_tasks', 'update_my_task', 'find_free_slots', 'delegate_task', 'create_workflow', 'find_workflows', 'update_workflow', 'get_workflow_history', 'pause_workflow', 'resume_workflow', 'stop_workflow', 'run_workflow_now', 'list_channels', 'create_channel', 'rename_channel', 'archive_channel'])
			for (const label of danaToolLabels(t, name) ?? []) expect(label).not.toMatch(/_/);
	});
});

describe('humanToolName', () => {
	it('turns identifiers into words', () => {
		expect(humanToolName('get_calendar_events')).toBe('Get calendar events');
		expect(humanToolName('mcp-notion_search_pages')).toBe('Notion search pages');
		expect(humanToolName('builtin:send_message')).toBe('Send message');
		expect(humanToolName('server:mcp:telegram-mcp')).toBe('Mcp telegram mcp');
		expect(humanToolName('createEvent')).toBe('Create event');
	});
	it('leaves names that already read as words', () => {
		expect(humanToolName('Search the web')).toBe('Search the web');
		expect(humanToolName('جست‌وجو')).toBe('جست‌وجو');
		expect(humanToolName('')).toBe('');
		expect(humanToolName(undefined)).toBe('');
	});
});
