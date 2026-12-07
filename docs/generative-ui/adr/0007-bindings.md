# ADR 0007: Bindings to spec data and same-message tool results

**Status:** accepted

## Context

Copying large tool results into the spec costs output tokens and latency, and the model can
mistype numbers.

## Decision

- `{"$data": "/ptr"}` reads the envelope's `data`.
- `{"$tool": "name", "path": "/ptr"}` reads a JSON tool result stored in the same assistant
  message (`function_call_output` items, via the `genui-message` context).
- `{"$state": key}` reads local state.
- Every resolved value is sanitised again against the target prop with bindings disallowed
  (`sanitizeBound`).

## Consequences

- Large series cost a few tokens instead of hundreds.
- Text-only tool results cannot be addressed and must be written inline.
- Bindings work after reload because the outputs are persisted.
- Tool data cannot inject URLs, nodes, enum values or further bindings.
