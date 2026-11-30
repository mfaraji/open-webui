# ADR 0012: Evaluation with recorded tool rounds, production validators and a browser pass

**Status:** accepted

## Context

Instruction changes affect every model differently, and "does it look right" does not scale.
The brief asks for measurable validity, rendering, factual consistency, appropriateness,
interaction reliability, tokens, latency, memory, accessibility, mobile quality and
cross-model compatibility, with automated regression tests.

## Decision

- **Scenarios** are JSON fixtures (`tests/genui-eval/scenarios`): user turn, an optional tool
  with a canned plain-text or JSON result, and machine-checkable expectations (view required or
  forbidden, fitting components, required facts, approved derived numbers, interaction and
  calculation checks).
- **The tool round is real.** The model is offered the tool and must call it; the harness
  answers with the fixture. Providers such as Gemini reject synthetic tool calls without their
  signatures, and the real round is what production does.
- **Scoring reuses production code** (validator, projection, expression engine), so "valid"
  means the app would render it. A fabrication detector checks every number in a view against
  the sources and scenario-approved derived values.
- **A browser pass** renders each response through the real chat Markdown pipeline in Chromium
  (desktop and mobile), runs axe, measures heap, DOM size and render time, checks for raw
  protocol leaks and overflow, and exercises every control.
- **A baseline run without instructions** measures their token and latency overhead.
- **Reference conversations** (one vetted response per scenario) are committed and re-scored
  and re-rendered offline in CI-style tests; live model runs are on demand because they cost
  money and are non-deterministic.

## Consequences

- Results are reproducible for the offline parts; live results vary with model sampling, so
  runs use repetitions and report rates, not single outcomes.
- Heuristic metrics (grounding, appropriateness) can misjudge legitimate derived values; the
  per-failure reasons in the report make that visible, and scenarios list approved derivations.
