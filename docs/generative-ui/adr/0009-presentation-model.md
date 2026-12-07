# ADR 0009: Optional presentation model, off by default

**Status:** accepted

## Context

Some models cannot reliably produce valid views. The default design avoids extra LLM calls.

## Decision

The filter `outlet` can call an admin-selected presentation model at most once per response:

- **`repair`:** fix the first invalid block.
- **`delegate`:** for listed models, which then receive no instructions, ask for one view built
  only from facts in the answer, or `NONE`.

The result is validated, then written to both the `output` items and `content`, so it persists
and renders. The call is bounded by a timeout, and failures leave the reply unchanged.

## Consequences

- When enabled, it costs one extra call per affected response.
- It sees the user question and the answer, truncated.
- The view appears after the reply finishes, because the outlet runs after streaming.
