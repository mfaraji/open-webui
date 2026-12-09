import { describe, expect, it } from 'vitest';
import type { AutomationResponse } from '$lib/apis/automations';
import { formatWhen, mergeWorkflows, nextRun, nsToDate, workflowState } from './agentWorkflows';

const item = (over: Partial<AutomationResponse> = {}) =>
	({ id: 'a', is_active: true, last_run: null, next_run_at: null, next_runs: null, ...over }) as AutomationResponse;
const run = (status: string) => ({ id: 'r', automation_id: 'a', chat_id: null, status, error: null, created_at: 1 });

describe('workflowState', () => {
	it('paused wins over a failed run', () => {
		expect(workflowState(item({ is_active: false, last_run: run('error') }))).toBe('paused');
	});
	it('shows a failed last run', () => {
		expect(workflowState(item({ last_run: run('error') }))).toBe('failed');
		expect(workflowState(item({ last_run: run('success') }))).toBe('active');
		expect(workflowState(item())).toBe('active');
	});
});

describe('nextRun', () => {
	const ns = Date.UTC(2026, 11, 10, 9) * 1_000_000;
	it('uses the first listed run, then next_run_at', () => {
		expect(nextRun(item({ next_runs: [ns], next_run_at: 5 }))?.getTime()).toBe(ns / 1_000_000);
		expect(nextRun(item({ next_run_at: ns }))?.getTime()).toBe(ns / 1_000_000);
	});
	it('has none while paused or unscheduled', () => {
		expect(nextRun(item({ is_active: false, next_run_at: ns }))).toBeNull();
		expect(nextRun(item())).toBeNull();
		expect(nsToDate(null)).toBeNull();
	});
});

describe('formatWhen', () => {
	it('formats in the reader locale and is empty without a date', () => {
		const date = new Date(Date.UTC(2026, 11, 10, 9));
		expect(formatWhen(null, 'en-US')).toBe('');
		expect(formatWhen(date, 'en-US')).toMatch(/2026/);
		expect(formatWhen(date, 'fa-IR')).toMatch(/[۰-۹]/);
	});
});

describe('mergeWorkflows', () => {
	it('keeps page 1 on top without repeats', () => {
		const merged = mergeWorkflows([item({ id: 'b' }), item({ id: 'a' })], [item({ id: 'a' }), item({ id: 'c' })]);
		expect(merged.map((w) => w.id)).toEqual(['b', 'a', 'c']);
	});
});
