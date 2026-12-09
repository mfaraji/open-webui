import { beforeEach, describe, expect, it } from 'vitest';
import { get } from 'svelte/store';
import type { Delegation } from '$dana/lib/apis/dana';
import { concernsOpenChat, delegations, replaceDelegation, upsertDelegation } from './delegations';

const make = (id: string, created_at: number, extra: Partial<Delegation> = {}) =>
	({ id, created_at, status: 'running', ...extra }) as Delegation;

describe('delegations store', () => {
	beforeEach(() => delegations.set([]));

	it('inserts in creation order and updates in place', () => {
		upsertDelegation(make('b', 2));
		upsertDelegation(make('a', 1));
		upsertDelegation(make('b', 2, { status: 'done' }));
		expect(get(delegations).map((d) => [d.id, d.status])).toEqual([
			['a', 'running'],
			['b', 'done']
		]);
	});

	it('replaces a failed delegation with its retry', () => {
		upsertDelegation(make('a', 1, { status: 'failed' }));
		replaceDelegation('a', make('c', 3));
		expect(get(delegations).map((d) => d.id)).toEqual(['c']);
	});

	it('matches events by source chat or known id', () => {
		const known = [make('a', 1)];
		expect(concernsOpenChat({ id: 'x', chat_id: 'chat1' }, 'chat1', [])).toBe(true);
		expect(concernsOpenChat({ id: 'a', chat_id: 'other' }, 'chat1', known)).toBe(true);
		expect(concernsOpenChat({ id: 'x', chat_id: 'other' }, 'chat1', known)).toBe(false);
		expect(concernsOpenChat({ id: 'a' }, '', known)).toBe(false);
	});
});
