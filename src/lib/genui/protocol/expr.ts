/**
 * Bounded calculation language for local interactivity (calculators, unit conversion, totals).
 *
 * Hand-written parser over a closed grammar: numbers, booleans, state-key identifiers,
 * arithmetic, comparison, logic, a ternary and a fixed function table. There is no member
 * access, no strings, no assignment, no loops and no user-defined functions, so evaluation
 * is pure and its cost is bounded by MAX_NODES × MAX_LIST. Never uses eval/Function.
 *
 * Mirrored by backend/open_webui/genui/expr.py; keep the grammar and function table in sync.
 *
 *   expr    := or ('?' expr ':' expr)?
 *   or      := and ('||' and)*          and := cmp ('&&' cmp)*
 *   cmp     := add (('=='|'!='|'<'|'<='|'>'|'>=') add)?
 *   add     := mul (('+'|'-') mul)*     mul := unary (('*'|'/'|'%') unary)*
 *   unary   := ('-'|'+'|'!') unary | pow
 *   pow     := primary ('^' unary)?     (right associative)
 *   primary := number | true | false | ident | ident '(' args ')' | '(' expr ')'
 */

export const MAX_EXPR_LENGTH = 500;
export const MAX_EXPR_NODES = 200;
/** Ceiling for list values (range(), list state) inside one expression. */
export const MAX_LIST = 2000;

export type ExprValue = number | boolean | null | ExprValue[];

export type ExprNode =
	| { k: 'num'; v: number }
	| { k: 'bool'; v: boolean }
	| { k: 'var'; name: string }
	| { k: 'un'; op: string; a: ExprNode }
	| { k: 'bin'; op: string; a: ExprNode; b: ExprNode }
	| { k: 'if'; c: ExprNode; a: ExprNode; b: ExprNode }
	| { k: 'call'; fn: string; args: ExprNode[] };

export class ExprError extends Error {}

const IDENT_RE = /^[A-Za-z_][A-Za-z0-9_]{0,39}$/;
const RESERVED = new Set(['__proto__', 'constructor', 'prototype']);

/** name -> [min args, max args]. */
export const EXPR_FUNCTIONS: Record<string, [number, number]> = {
	min: [1, 20],
	max: [1, 20],
	abs: [1, 1],
	round: [1, 2],
	floor: [1, 1],
	ceil: [1, 1],
	sqrt: [1, 1],
	pow: [2, 2],
	exp: [1, 1],
	log: [1, 1],
	log10: [1, 1],
	clamp: [3, 3],
	if: [3, 3],
	range: [1, 3],
	sum: [1, 1],
	avg: [1, 1],
	count: [1, 1],
	at: [2, 2]
};

export const EXPR_CONSTANTS: Record<string, number> = { PI: Math.PI, E: Math.E };

type Token = { t: 'num'; v: number } | { t: 'id'; v: string } | { t: 'op'; v: string };

const OPS = ['<=', '>=', '==', '!=', '&&', '||', '+', '-', '*', '/', '%', '^', '(', ')', ',', '<', '>', '!', '?', ':'];

const tokenize = (source: string): Token[] => {
	const tokens: Token[] = [];
	let i = 0;
	while (i < source.length) {
		const ch = source[i];
		if (ch === ' ' || ch === '\t' || ch === '\n') {
			i++;
			continue;
		}
		const number = /^(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?/.exec(source.slice(i));
		if (number) {
			tokens.push({ t: 'num', v: Number(number[0]) });
			i += number[0].length;
			continue;
		}
		const ident = /^[A-Za-z_][A-Za-z0-9_]*/.exec(source.slice(i));
		if (ident) {
			tokens.push({ t: 'id', v: ident[0] });
			i += ident[0].length;
			continue;
		}
		const op = OPS.find((candidate) => source.startsWith(candidate, i));
		if (!op) throw new ExprError(`Unexpected character "${ch}"`);
		tokens.push({ t: 'op', v: op });
		i += op.length;
	}
	return tokens;
};

class Parser {
	pos = 0;
	nodes = 0;
	constructor(private tokens: Token[]) {}

	node<T extends ExprNode>(node: T): T {
		if (++this.nodes > MAX_EXPR_NODES) throw new ExprError('Expression is too complex');
		return node;
	}

	peek(value: string) {
		const token = this.tokens[this.pos];
		return token?.t === 'op' && token.v === value;
	}

	take(value: string) {
		if (!this.peek(value)) return false;
		this.pos++;
		return true;
	}

	expect(value: string) {
		if (!this.take(value)) throw new ExprError(`Expected "${value}"`);
	}

	parse(): ExprNode {
		const node = this.expr();
		if (this.pos < this.tokens.length) throw new ExprError('Unexpected input after expression');
		return node;
	}

	expr(): ExprNode {
		const condition = this.or();
		if (!this.take('?')) return condition;
		const a = this.expr();
		this.expect(':');
		const b = this.expr();
		return this.node({ k: 'if', c: condition, a, b });
	}

	binary(next: () => ExprNode, ops: string[]): ExprNode {
		let left = next();
		for (;;) {
			const op = ops.find((candidate) => this.peek(candidate));
			if (!op) return left;
			this.pos++;
			left = this.node({ k: 'bin', op, a: left, b: next() });
		}
	}

	or = (): ExprNode => this.binary(this.and, ['||']);
	and = (): ExprNode => this.binary(this.cmp, ['&&']);
	add = (): ExprNode => this.binary(this.mul, ['+', '-']);
	mul = (): ExprNode => this.binary(this.unary, ['*', '/', '%']);

	cmp = (): ExprNode => {
		const left = this.add();
		const op = ['==', '!=', '<=', '>=', '<', '>'].find((candidate) => this.peek(candidate));
		if (!op) return left;
		this.pos++;
		return this.node({ k: 'bin', op, a: left, b: this.add() });
	};

	unary = (): ExprNode => {
		for (const op of ['-', '+', '!']) {
			if (this.take(op)) return this.node({ k: 'un', op, a: this.unary() });
		}
		return this.pow();
	};

	pow(): ExprNode {
		const base = this.primary();
		if (!this.take('^')) return base;
		return this.node({ k: 'bin', op: '^', a: base, b: this.unary() });
	}

	primary(): ExprNode {
		const token = this.tokens[this.pos++];
		if (!token) throw new ExprError('Unexpected end of expression');
		if (token.t === 'num') return this.node({ k: 'num', v: token.v });
		if (token.t === 'op') {
			if (token.v !== '(') throw new ExprError(`Unexpected "${token.v}"`);
			const inner = this.expr();
			this.expect(')');
			return inner;
		}
		const name = token.v;
		if (name === 'true' || name === 'false') return this.node({ k: 'bool', v: name === 'true' });
		if (this.take('(')) {
			const arity = Object.prototype.hasOwnProperty.call(EXPR_FUNCTIONS, name) ? EXPR_FUNCTIONS[name] : null;
			if (!arity) throw new ExprError(`Unknown function "${name}"`);
			const args: ExprNode[] = [];
			if (!this.peek(')')) {
				do args.push(this.expr());
				while (this.take(','));
			}
			this.expect(')');
			if (args.length < arity[0] || args.length > arity[1]) {
				throw new ExprError(`${name}() takes ${arity[0]}–${arity[1]} arguments`);
			}
			return this.node({ k: 'call', fn: name, args });
		}
		if (!IDENT_RE.test(name) || RESERVED.has(name)) throw new ExprError(`Invalid name "${name}"`);
		return this.node({ k: 'var', name });
	}
}

const cache = new Map<string, ExprNode>();

/** Parse (cached). Throws ExprError on any syntax or bound violation. */
export const compileExpr = (source: unknown): ExprNode => {
	if (typeof source !== 'string' || !source.trim()) throw new ExprError('Expected an expression string');
	if (source.length > MAX_EXPR_LENGTH) throw new ExprError(`Expression longer than ${MAX_EXPR_LENGTH} characters`);
	const hit = cache.get(source);
	if (hit) return hit;
	const node = new Parser(tokenize(source)).parse();
	if (cache.size > 500) cache.clear();
	cache.set(source, node);
	return node;
};

/** State keys an expression reads (for validation warnings and docs). */
export const exprVariables = (node: ExprNode, out = new Set<string>()): Set<string> => {
	if (node.k === 'var') {
		if (!Object.prototype.hasOwnProperty.call(EXPR_CONSTANTS, node.name)) out.add(node.name);
	} else if (node.k === 'un') exprVariables(node.a, out);
	else if (node.k === 'bin') {
		exprVariables(node.a, out);
		exprVariables(node.b, out);
	} else if (node.k === 'if') {
		exprVariables(node.c, out);
		exprVariables(node.a, out);
		exprVariables(node.b, out);
	} else if (node.k === 'call') node.args.forEach((arg) => exprVariables(arg, out));
	return out;
};

// ---- evaluation ------------------------------------------------------------------------

/** Convert untrusted state into an expression value; anything else is null. */
const fromState = (value: unknown, depth = 0): ExprValue => {
	if (typeof value === 'number') return Number.isFinite(value) ? value : null;
	if (typeof value === 'boolean') return value;
	if (typeof value === 'string') {
		const trimmed = value.trim().replace(/,/g, '');
		if (trimmed === '') return null;
		const number = Number(trimmed);
		return Number.isFinite(number) ? number : null;
	}
	if (Array.isArray(value) && depth === 0) return value.slice(0, MAX_LIST).map((item) => fromState(item, 1));
	return null;
};

const num = (value: ExprValue): number | null => {
	if (typeof value === 'number') return value;
	if (typeof value === 'boolean') return value ? 1 : 0;
	return null;
};

const truthy = (value: ExprValue): boolean =>
	Array.isArray(value) ? value.length > 0 : value !== null && value !== false && value !== 0;

const finite = (value: number): number | null => (Number.isFinite(value) ? value : null);

/** Apply a scalar function element-wise when any argument is a list (numpy-style broadcast). */
const broadcast = (args: ExprValue[], fn: (...xs: (number | null)[]) => ExprValue): ExprValue => {
	const length = args.reduce<number>((n, arg) => (Array.isArray(arg) ? Math.max(n, arg.length) : n), -1);
	if (length < 0) return fn(...args.map(num));
	const out: ExprValue[] = [];
	for (let i = 0; i < Math.min(length, MAX_LIST); i++) {
		out.push(fn(...args.map((arg) => (Array.isArray(arg) ? num(arg[i] ?? null) : num(arg)))));
	}
	return out;
};

const arith = (op: string, a: number | null, b: number | null): ExprValue => {
	if (a === null || b === null) return null;
	switch (op) {
		case '+':
			return finite(a + b);
		case '-':
			return finite(a - b);
		case '*':
			return finite(a * b);
		case '/':
			return b === 0 ? null : finite(a / b);
		case '%':
			return b === 0 ? null : finite(a % b);
		case '^':
			return finite(a ** b);
		case '<':
			return a < b;
		case '<=':
			return a <= b;
		case '>':
			return a > b;
		case '>=':
			return a >= b;
		case '==':
			return a === b;
		case '!=':
			return a !== b;
	}
	return null;
};

const flatNumbers = (value: ExprValue): number[] =>
	(Array.isArray(value) ? value : [value]).map(num).filter((n): n is number => n !== null);

const callFn = (fn: string, args: ExprValue[]): ExprValue => {
	switch (fn) {
		case 'min':
		case 'max': {
			const values = args.flatMap(flatNumbers);
			if (!values.length) return null;
			return fn === 'min' ? Math.min(...values) : Math.max(...values);
		}
		case 'sum':
			return flatNumbers(args[0]).reduce((a, b) => a + b, 0);
		case 'avg': {
			const values = flatNumbers(args[0]);
			return values.length ? values.reduce((a, b) => a + b, 0) / values.length : null;
		}
		case 'count':
			return Array.isArray(args[0]) ? args[0].length : args[0] === null ? 0 : 1;
		case 'at': {
			const index = num(args[1]);
			if (!Array.isArray(args[0]) || index === null || !Number.isInteger(index)) return null;
			return args[0].at(index) ?? null;
		}
		case 'range': {
			const [a, b, c] = args.map(num);
			const start = args.length === 1 ? 0 : a;
			const stop = args.length === 1 ? a : b;
			const step = args.length === 3 ? c : 1;
			if (start === null || stop === null || step === null || step === 0) return null;
			const out: number[] = [];
			for (let x = start; step > 0 ? x < stop : x > stop; x += step) {
				if (out.length >= MAX_LIST) break;
				out.push(Math.round(x * 1e9) / 1e9);
			}
			return out;
		}
		case 'if':
			return truthy(args[0]) ? args[1] : args[2];
		case 'round':
			return broadcast(args, (x, digits) => {
				if (x === null) return null;
				const d = Math.max(0, Math.min(10, Math.trunc(digits ?? 0)));
				const factor = 10 ** d;
				return Math.round(x * factor) / factor;
			});
		case 'clamp':
			return broadcast(args, (x, lo, hi) => (x === null || lo === null || hi === null ? null : Math.min(Math.max(x, lo), hi)));
		case 'pow':
			return broadcast(args, (x, y) => arith('^', x, y));
	}
	const unaryFns: Record<string, (x: number) => number> = {
		abs: Math.abs,
		floor: Math.floor,
		ceil: Math.ceil,
		sqrt: Math.sqrt,
		exp: Math.exp,
		log: Math.log,
		log10: Math.log10
	};
	const f = unaryFns[fn];
	return f ? broadcast(args, (x) => (x === null ? null : finite(f(x)))) : null;
};

/** Remove floating point noise (0.1 + 0.2) without hiding meaningful precision. */
const tidy = (value: ExprValue): ExprValue => {
	if (typeof value === 'number') return Number(value.toPrecision(12));
	if (Array.isArray(value)) return value.map(tidy);
	return value;
};

export const evaluateExpr = (node: ExprNode, state: Record<string, unknown>): ExprValue => {
	const run = (n: ExprNode): ExprValue => {
		switch (n.k) {
			case 'num':
			case 'bool':
				return n.v;
			case 'var':
				if (Object.prototype.hasOwnProperty.call(state, n.name)) return fromState(state[n.name]);
				return Object.prototype.hasOwnProperty.call(EXPR_CONSTANTS, n.name) ? EXPR_CONSTANTS[n.name] : null;
			case 'un': {
				const a = run(n.a);
				if (n.op === '!') return !truthy(a);
				return broadcast([a], (x) => (x === null ? null : n.op === '-' ? -x : x));
			}
			case 'bin': {
				if (n.op === '&&') return truthy(run(n.a)) && truthy(run(n.b));
				if (n.op === '||') return truthy(run(n.a)) || truthy(run(n.b));
				return broadcast([run(n.a), run(n.b)], (a, b) => arith(n.op, a, b));
			}
			case 'if':
				return truthy(run(n.c)) ? run(n.a) : run(n.b);
			case 'call':
				return callFn(n.fn, n.args.map(run));
		}
	};
	return tidy(run(node));
};

/** Compile and evaluate; any error yields null so one bad formula never breaks a view. */
export const safeEvaluate = (source: unknown, state: Record<string, unknown>): ExprValue => {
	try {
		return evaluateExpr(compileExpr(source), state);
	} catch {
		return null;
	}
};

export const exprTruthy = truthy;
