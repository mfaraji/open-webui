# ADR 0008: Versioning and graceful degradation

**Status:** accepted

## Context

Models make mistakes, and catalogs evolve. A single bad prop must not blank an answer.

## Decision

- The required `"v": 1` is the major version. Changes within v1 are additive only.
- Unknown props are dropped.
- Unknown, disabled or incomplete nodes degrade to a stack of their valid children or to a text
  node.
- Only an unparsable block, a wrong or missing `v`, or an unusable root shows the error card.
- Rendering errors fall back to the deterministic text projection.
- When the admin disables the feature, every view renders as that text.

## Consequences

- Partially valid views still show most of their content.
- The same projection serves fallback, copy, accessibility and history compaction.
