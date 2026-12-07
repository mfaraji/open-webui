"""Bounded calculation language for Generative UI; mirrors src/lib/genui/protocol/expr.ts.

Closed grammar (numbers, booleans, state-key identifiers, arithmetic, comparison, logic,
ternary, fixed function table). No attribute access, strings, assignment or loops, and
evaluation is bounded by MAX_NODES x MAX_LIST. Never uses eval().
"""

from __future__ import annotations

import math
import re
from functools import lru_cache
from typing import Any

MAX_EXPR_LENGTH = 500
MAX_EXPR_NODES = 200
MAX_LIST = 2000

FUNCTIONS: dict[str, tuple[int, int]] = {
    'min': (1, 20),
    'max': (1, 20),
    'abs': (1, 1),
    'round': (1, 2),
    'floor': (1, 1),
    'ceil': (1, 1),
    'sqrt': (1, 1),
    'pow': (2, 2),
    'exp': (1, 1),
    'log': (1, 1),
    'log10': (1, 1),
    'clamp': (3, 3),
    'if': (3, 3),
    'range': (1, 3),
    'sum': (1, 1),
    'avg': (1, 1),
    'count': (1, 1),
    'at': (2, 2),
}
CONSTANTS = {'PI': math.pi, 'E': math.e}

_IDENT = re.compile(r'[A-Za-z_][A-Za-z0-9_]{0,39}\Z')
_RESERVED = {'__proto__', 'constructor', 'prototype'}
_NUMBER = re.compile(r'(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?')
_NAME = re.compile(r'[A-Za-z_][A-Za-z0-9_]*')
_OPS = ['<=', '>=', '==', '!=', '&&', '||', '+', '-', '*', '/', '%', '^', '(', ')', ',', '<', '>', '!', '?', ':']


class ExprError(ValueError):
    pass


def _tokenize(source: str) -> list[tuple[str, Any]]:
    tokens: list[tuple[str, Any]] = []
    i = 0
    while i < len(source):
        ch = source[i]
        if ch in ' \t\n':
            i += 1
            continue
        m = _NUMBER.match(source, i)
        if m:
            tokens.append(('num', float(m.group(0))))
            i = m.end()
            continue
        m = _NAME.match(source, i)
        if m:
            tokens.append(('id', m.group(0)))
            i = m.end()
            continue
        op = next((o for o in _OPS if source.startswith(o, i)), None)
        if op is None:
            raise ExprError(f'Unexpected character "{ch}"')
        tokens.append(('op', op))
        i += len(op)
    return tokens


class _Parser:
    def __init__(self, tokens):
        self.tokens = tokens
        self.pos = 0
        self.nodes = 0

    def node(self, *value):
        self.nodes += 1
        if self.nodes > MAX_EXPR_NODES:
            raise ExprError('Expression is too complex')
        return value

    def peek(self, value):
        return self.pos < len(self.tokens) and self.tokens[self.pos] == ('op', value)

    def take(self, value):
        if self.peek(value):
            self.pos += 1
            return True
        return False

    def expect(self, value):
        if not self.take(value):
            raise ExprError(f'Expected "{value}"')

    def parse(self):
        node = self.expr()
        if self.pos < len(self.tokens):
            raise ExprError('Unexpected input after expression')
        return node

    def expr(self):
        cond = self.binary(self.and_, ['||'])
        if not self.take('?'):
            return cond
        a = self.expr()
        self.expect(':')
        b = self.expr()
        return self.node('if', cond, a, b)

    def binary(self, nxt, ops):
        left = nxt()
        while True:
            op = next((o for o in ops if self.peek(o)), None)
            if op is None:
                return left
            self.pos += 1
            left = self.node('bin', op, left, nxt())

    def and_(self):
        return self.binary(self.cmp, ['&&'])

    def cmp(self):
        left = self.binary(self.mul, ['+', '-'])
        op = next((o for o in ['==', '!=', '<=', '>=', '<', '>'] if self.peek(o)), None)
        if op is None:
            return left
        self.pos += 1
        return self.node('bin', op, left, self.binary(self.mul, ['+', '-']))

    def mul(self):
        return self.binary(self.unary, ['*', '/', '%'])

    def unary(self):
        for op in ('-', '+', '!'):
            if self.take(op):
                return self.node('un', op, self.unary())
        base = self.primary()
        if self.take('^'):
            return self.node('bin', '^', base, self.unary())
        return base

    def primary(self):
        if self.pos >= len(self.tokens):
            raise ExprError('Unexpected end of expression')
        kind, value = self.tokens[self.pos]
        self.pos += 1
        if kind == 'num':
            return self.node('num', value)
        if kind == 'op':
            if value != '(':
                raise ExprError(f'Unexpected "{value}"')
            inner = self.expr()
            self.expect(')')
            return inner
        if value in ('true', 'false'):
            return self.node('bool', value == 'true')
        if self.take('('):
            arity = FUNCTIONS.get(value)
            if arity is None:
                raise ExprError(f'Unknown function "{value}"')
            args = []
            if not self.peek(')'):
                args.append(self.expr())
                while self.take(','):
                    args.append(self.expr())
            self.expect(')')
            if not arity[0] <= len(args) <= arity[1]:
                raise ExprError(f'{value}() takes {arity[0]}-{arity[1]} arguments')
            return self.node('call', value, args)
        if not _IDENT.match(value) or value in _RESERVED:
            raise ExprError(f'Invalid name "{value}"')
        return self.node('var', value)


@lru_cache(maxsize=512)
def _compile(source: str):
    return _Parser(_tokenize(source)).parse()


def compile_expr(source: Any):
    if not isinstance(source, str) or not source.strip():
        raise ExprError('Expected an expression string')
    if len(source) > MAX_EXPR_LENGTH:
        raise ExprError(f'Expression longer than {MAX_EXPR_LENGTH} characters')
    return _compile(source)


def variables(node, out: set[str] | None = None) -> set[str]:
    out = set() if out is None else out
    kind = node[0]
    if kind == 'var' and node[1] not in CONSTANTS:
        out.add(node[1])
    elif kind == 'un':
        variables(node[2], out)
    elif kind == 'bin':
        variables(node[2], out)
        variables(node[3], out)
    elif kind == 'if':
        for child in node[1:]:
            variables(child, out)
    elif kind == 'call':
        for child in node[2]:
            variables(child, out)
    return out


# -- evaluation -----------------------------------------------------------------------------


def _from_state(value, depth=0):
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return float(value) if math.isfinite(value) else None
    if isinstance(value, str):
        text = value.strip().replace(',', '')
        if not text:
            return None
        try:
            number = float(text)
        except ValueError:
            return None
        return number if math.isfinite(number) else None
    if isinstance(value, list) and depth == 0:
        return [_from_state(item, 1) for item in value[:MAX_LIST]]
    return None


def _num(value):
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    if isinstance(value, (int, float)):
        return float(value)
    return None


def _truthy(value) -> bool:
    if isinstance(value, list):
        return len(value) > 0
    return value is not None and value is not False and value != 0


def _finite(value):
    return value if isinstance(value, float) and math.isfinite(value) else None


def _broadcast(args, fn):
    lengths = [len(a) for a in args if isinstance(a, list)]
    if not lengths:
        return fn(*[_num(a) for a in args])
    out = []
    for i in range(min(max(lengths), MAX_LIST)):
        out.append(fn(*[_num(a[i] if i < len(a) else None) if isinstance(a, list) else _num(a) for a in args]))
    return out


def _arith(op, a, b):
    if a is None or b is None:
        return None
    try:
        if op == '+':
            return _finite(a + b)
        if op == '-':
            return _finite(a - b)
        if op == '*':
            return _finite(a * b)
        if op == '/':
            return None if b == 0 else _finite(a / b)
        if op == '%':
            # JS semantics: the sign follows the dividend.
            return None if b == 0 else _finite(math.fmod(a, b))
        if op == '^':
            result = a**b
            return _finite(result) if isinstance(result, float) else None
    except (OverflowError, ValueError, ZeroDivisionError):
        return None
    return {'<': a < b, '<=': a <= b, '>': a > b, '>=': a >= b, '==': a == b, '!=': a != b}.get(op)


def _numbers(value):
    items = value if isinstance(value, list) else [value]
    return [n for n in (_num(i) for i in items) if n is not None]


def _round(x, digits=None):
    if x is None:
        return None
    d = max(0, min(10, int(digits or 0)))
    factor = 10**d
    # Math.round semantics (half up) rather than Python's banker's rounding.
    return math.floor(x * factor + 0.5) / factor


_UNARY = {
    'abs': abs,
    'floor': lambda x: float(math.floor(x)),
    'ceil': lambda x: float(math.ceil(x)),
    'sqrt': math.sqrt,
    'exp': math.exp,
    'log': math.log,
    'log10': math.log10,
}


def _call(fn, args):
    if fn in ('min', 'max'):
        values = [n for a in args for n in _numbers(a)]
        return (min if fn == 'min' else max)(values) if values else None
    if fn == 'sum':
        return float(sum(_numbers(args[0])))
    if fn == 'avg':
        values = _numbers(args[0])
        return sum(values) / len(values) if values else None
    if fn == 'count':
        return float(len(args[0])) if isinstance(args[0], list) else (0.0 if args[0] is None else 1.0)
    if fn == 'at':
        index = _num(args[1])
        if not isinstance(args[0], list) or index is None or not float(index).is_integer():
            return None
        try:
            return args[0][int(index)]
        except IndexError:
            return None
    if fn == 'range':
        nums = [_num(a) for a in args]
        start, stop = (0.0, nums[0]) if len(nums) == 1 else (nums[0], nums[1])
        step = nums[2] if len(nums) == 3 else 1.0
        if start is None or stop is None or step is None or step == 0:
            return None
        out, x = [], start
        while (x < stop if step > 0 else x > stop) and len(out) < MAX_LIST:
            out.append(round(x, 9))
            x += step
        return out
    if fn == 'if':
        return args[1] if _truthy(args[0]) else args[2]
    if fn == 'round':
        return _broadcast(args, _round)
    if fn == 'clamp':
        return _broadcast(
            args, lambda x, lo, hi: None if None in (x, lo, hi) else min(max(x, lo), hi)
        )
    if fn == 'pow':
        return _broadcast(args, lambda x, y: _arith('^', x, y))
    f = _UNARY.get(fn)
    if f is None:
        return None

    def safe(x):
        if x is None:
            return None
        try:
            return _finite(float(f(x)))
        except (ValueError, OverflowError):
            return None

    return _broadcast(args, safe)


def _tidy(value):
    if isinstance(value, float):
        tidy = float(f'{value:.12g}')
        return int(tidy) if tidy.is_integer() and abs(tidy) < 1e15 else tidy
    if isinstance(value, list):
        return [_tidy(v) for v in value]
    return value


def evaluate(node, state: dict):
    def run(n):
        kind = n[0]
        if kind in ('num', 'bool'):
            return n[1]
        if kind == 'var':
            if isinstance(state, dict) and n[1] in state:
                return _from_state(state[n[1]])
            return CONSTANTS.get(n[1])
        if kind == 'un':
            a = run(n[2])
            if n[1] == '!':
                return not _truthy(a)
            return _broadcast([a], lambda x: None if x is None else (-x if n[1] == '-' else x))
        if kind == 'bin':
            op = n[1]
            if op == '&&':
                return _truthy(run(n[2])) and _truthy(run(n[3]))
            if op == '||':
                return _truthy(run(n[2])) or _truthy(run(n[3]))
            return _broadcast([run(n[2]), run(n[3])], lambda a, b: _arith(op, a, b))
        if kind == 'if':
            return run(n[2]) if _truthy(run(n[1])) else run(n[3])
        return _call(n[1], [run(a) for a in n[2]])

    return _tidy(run(node))


def safe_evaluate(source: Any, state: dict):
    try:
        return evaluate(compile_expr(source), state)
    except (ExprError, RecursionError):
        return None


truthy = _truthy
