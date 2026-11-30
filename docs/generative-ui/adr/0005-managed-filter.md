# ADR 0005: A managed shim filter for injection and compaction, on by default per model

**Status:** accepted

## Context

The instructions must reach the model, and earlier views should be compacted. The requirements
are: on by default for chosen models, a per-chat composer toggle, and no middleware changes.

## Decision

- An installer creates the DB filter function `generative_ui`. Its content is only
  `from open_webui.genui.hooks import GenUIFilter as Filter`.
- `toggle = True` makes it appear in the composer.
- Per-model defaults come from `meta.filterIds` and `meta.defaultFilterIds`, written by
  `installer.sync_model_defaults`.
- Settings live in the config key `genui.settings`, not in valves.

## Consequences

- Behaviour ships with the code. The shim is rewritten whenever settings are saved.
- `inlet` runs after the history is converted (`middleware.py:2197` before :2337), so it can
  rewrite earlier assistant turns.
- Base models without a DB record cannot be updated and are reported as skipped.
