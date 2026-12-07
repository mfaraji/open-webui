import { describe, expect, it } from 'vitest';

import cases from '../../../../backend/tests/genui_expr_cases.json';
import { compileExpr, evaluateExpr, ExprError, exprVariables, MAX_EXPR_LENGTH, safeEvaluate } from '../protocol/expr';
import { DEFAULT_POLICY } from '../protocol/policy';
import { evaluateWhen, resolveProp } from '../protocol/bindings';
import { validateSpec } from '../protocol/validate';
import type { JsonValue } from '../protocol/types';

describe('expression engine (shared vectors)', () => {
	for (const [source, expected] of cases.valid as [string, unknown][]) {
		it(`evaluates ${source}`, () => {
			expect(evaluateExpr(compileExpr(source), cases.state)).toEqual(expected);
		});
	}
	for (const source of cases.invalid) {
		it(`rejects ${JSON.stringify(source)}`, () => {
			expect(() => compileExpr(source)).toThrow(ExprError);
		});
	}
});

describe('expression bounds', () => {
	it('rejects overly long or complex expressions', () => {
		expect(() => compileExpr('1+'.repeat(MAX_EXPR_LENGTH))).toThrow(ExprError);
		expect(() => compileExpr(Array(150).fill('a').join('+'))).toThrow(/complex/);
	});

	it('caps generated lists', () => {
		expect((safeEvaluate('range(1000000)', {}) as unknown[]).length).toBe(2000);
	});

	it('only reads own state keys', () => {
		expect(safeEvaluate('toString + 1', {})).toBeNull();
		expect(safeEvaluate('hasOwnProperty', {})).toBeNull();
	});

	it('reports the state keys it reads', () => {
		expect([...exprVariables(compileExpr('a * PI + max(b, 2)'))].sort()).toEqual(['a', 'b']);
	});
});

describe('$expr in specs', () => {
	const spec = (root: unknown) => validateSpec({ v: 1, state: { amount: 100, show: true }, root } as JsonValue, DEFAULT_POLICY);

	it('accepts calculated values and conditions', () => {
		const result = spec({
			type: 'metric',
			label: 'Total',
			value: { $expr: 'amount * 1.2' },
			when: { $expr: 'amount > 50' }
		});
		expect(result.ok).toBe(true);
		expect(result.spec!.root.value).toEqual({ $expr: 'amount * 1.2' });
		expect(result.spec!.root.when).toEqual({ $expr: 'amount > 50' });
		const ctx = { state: result.spec!.state, data: {}, tools: [], policy: DEFAULT_POLICY };
		expect(resolveProp(result.spec!.root.value, { type: 'text' }, ctx)).toBe(120);
		expect(evaluateWhen(result.spec!.root.when, { amount: 10 })).toBe(false);
	});

	it('degrades invalid formulas instead of failing the view', () => {
		const result = spec({ type: 'stack', children: [{ type: 'metric', label: 'X', value: { $expr: 'alert(1)' } }, { type: 'text', value: 'kept' }] });
		expect(result.ok).toBe(true);
		expect(result.issues.some((issue) => issue.message.includes('Invalid $expr'))).toBe(true);
		expect(JSON.stringify(result.spec)).toContain('kept');
	});

	it('is not allowed where structure is expected', () => {
		const result = spec({ type: 'table', columns: { $expr: '1' }, rows: [] });
		expect(result.issues.some((issue) => issue.message.includes('$expr can only fill'))).toBe(true);
	});

	it('fills chart series from range()', () => {
		const result = spec({
			type: 'chart',
			kind: 'line',
			labels: { $expr: 'range(1, 4)' },
			series: [{ name: 'Balance', data: { $expr: 'round(amount * 1.1 ^ range(1, 4))' } }]
		});
		expect(result.ok).toBe(true);
		const ctx = { state: { amount: 100 }, data: {}, tools: [], policy: DEFAULT_POLICY };
		expect(resolveProp(result.spec!.root.labels, { type: 'strings' }, ctx)).toEqual(['1', '2', '3']);
		const series = resolveProp(result.spec!.root.series, { type: 'list', fields: { data: { type: 'values' } } }, ctx) as { data: number[] }[];
		expect(series[0].data).toEqual([110, 121, 133]);
	});
});
