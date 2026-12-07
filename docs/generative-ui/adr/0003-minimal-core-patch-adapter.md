# ADR 0003: Minimal core patch around a self-contained module with a host adapter

**Status:** accepted

## Context

The fork must stay mergeable with upstream (`UPSTREAM.md`). Approach A (extensions only) cannot
place UI inline or render while streaming. Approach C (a separate package) is heavier than this
project needs today.

## Decision

- Approach B, structured as C.
- Upstream files receive only small hunks: the fence dispatch, the message context, admin tab
  registration, the router mount, fence stripping in background tasks, and the Vite allowlist.
- All logic lives in `src/lib/genui` and `backend/open_webui/genui`.
- Inside `src/lib/genui`, only `adapter/` and `admin/` import application code. Everything else
  talks to the host through the `GenUIHost` interface (`runtime.ts`).

## Consequences

- An upstream merge touches about 30 lines across 8 files (README, "Maintenance").
- The renderer can be extracted into a workspace package by moving `src/lib/genui` and writing a
  new adapter.
