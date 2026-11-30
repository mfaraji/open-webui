# ADR 0010: Local interactivity through a bounded calculation language (`$expr`)

**Status:** accepted

## Context

Calculators, unit conversion, totals and what-if sliders need values that change as the user
moves a control. Without computation the model must either pre-render every combination
(impossible for continuous inputs) or send a message per change, which costs a model call,
seconds of latency and tokens for each slider step. Arbitrary JavaScript would solve it, but
the protocol's core promise is that model output never executes as code.

## Decision

- Add one binding, `{"$expr": "formula"}`, and `when: {"$expr": ...}`.
- The language is closed: numbers, booleans, state-key identifiers, `+ - * / % ^`, comparison,
  `&& || !`, a ternary and a fixed function table (min, max, abs, round, floor, ceil, sqrt, pow,
  exp, log, log10, clamp, if, sum, avg, count, at, range). Lists broadcast element-wise, so a
  single formula can produce a chart series (`range()` plus arithmetic) without lambdas.
- No strings, member access, indexing syntax, assignment, loops or user functions. Choices a
  formula depends on use numeric option values.
- A hand-written recursive-descent parser (TypeScript renderer, Python mirror for validation,
  history projection and evaluation scoring) with hard bounds: 500 characters, 200 syntax nodes,
  lists ≤2,000. Errors and non-finite results yield `null`; a bad formula never breaks a view.
- Shared test vectors keep the two implementations identical.

## Alternatives considered

- **Pre-computed tables chosen with `when`.** Works for a few discrete choices; useless for
  sliders and free inputs, and multiplies output tokens.
- **A general expression library (e.g. expr-eval, jexl, mathjs).** More features, but a larger
  attack surface (member access, strings, custom functions), a new dependency, and no matching
  Python implementation for validation.
- **JSON-AST formulas** (`["*", {"$state":"a"}, 2]`). Equally safe but verbose and error-prone
  for models; infix text is what models write reliably.

## Consequences

- Calculators and conversions are instant and free after the first answer.
- Financial formulas are composed from arithmetic (e.g. annuity payment), which models know; no
  domain functions (`pmt`) were added, keeping the catalog domain-independent.
- Both implementations must change together; the shared vector file is the contract.
