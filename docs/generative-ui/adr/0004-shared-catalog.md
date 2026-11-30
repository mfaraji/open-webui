# ADR 0004: One shared catalog as the single source of truth

**Status:** accepted

## Context

Four consumers need the same component and action definitions:

- the TypeScript validator and renderer;
- the Python validator, used for history compaction and the presentation model;
- the model instructions;
- the admin component list.

Copies would drift.

## Decision

`backend/open_webui/genui/catalog_v1.json` is canonical. The frontend imports it through a
relative path (`protocol/catalog.ts`); the backend loads it from disk (`genui/catalog.py`).

## Consequences

- The instructions can never advertise a component the renderer lacks. A Vitest test asserts
  that every catalogued component has a renderer.
- The Docker frontend build stage copies the whole repo (`COPY . .`), so the import works there.
- Vite's dev server refuses files outside its allowlist, so `vite.config.ts` gains
  `server.fs.allow: ['backend/open_webui/genui']`. This is a dev-only, 2-line core touch.
