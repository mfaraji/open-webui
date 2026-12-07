"""Installs the managed 'generative_ui' filter function and attaches it to selected models.

The function is a thin shim importing open_webui.genui.hooks, so its behaviour ships with the
code and its settings live in Admin Settings > Generative UI, not in function valves.
"""

from __future__ import annotations

import logging

from open_webui.genui.catalog import FILTER_ID
from open_webui.genui.settings import GenUISettings

log = logging.getLogger(__name__)

FILTER_NAME = 'Generative UI'
FILTER_DESCRIPTION = 'Lets the model answer with interactive views. Managed in Admin Settings > Generative UI.'
FILTER_CONTENT = '''"""
title: Generative UI
description: Lets the model answer with interactive views (```genui blocks). Managed in Admin Settings > Generative UI; edits here are overwritten when those settings are saved.
version: 1.0.0
"""

from open_webui.genui.hooks import GenUIFilter as Filter
'''


async def ensure_filter(request, user_id: str, active: bool = True) -> dict:
    """Create or refresh the shim filter function and set its active state."""
    from open_webui.models.functions import FunctionForm, FunctionMeta, Functions
    from open_webui.utils.plugin import load_function_module_by_id, replace_imports, set_function_module_in_cache

    existing = await Functions.get_function_by_id(FILTER_ID)
    if existing is None and not active:
        return {'filter_installed': False, 'filter_active': False}

    content = replace_imports(FILTER_CONTENT)
    if existing is None or existing.content != content:
        module, function_type, frontmatter, source_module = await load_function_module_by_id(FILTER_ID, content=content)
        meta = FunctionMeta(
            description=FILTER_DESCRIPTION, manifest=frontmatter, toggle=bool(getattr(module, 'toggle', False))
        )
        form = FunctionForm(id=FILTER_ID, name=FILTER_NAME, content=content, meta=meta)
        if existing is None:
            existing = await Functions.insert_new_function(user_id, function_type, form, module=module)
        else:
            existing = await Functions.update_function_by_id(
                FILTER_ID,
                {**form.model_dump(exclude={'id'}), 'type': function_type},
                user_id=user_id,
                module=module,
            )
        if request is not None:
            set_function_module_in_cache(request, FILTER_ID, content, module, source_module)

    if existing is not None and existing.is_active != active:
        existing = await Functions.update_function_by_id(FILTER_ID, {'is_active': active})
    return {
        'filter_installed': existing is not None,
        'filter_active': bool(existing and existing.is_active),
    }


async def filter_status() -> dict:
    from open_webui.models.functions import Functions

    existing = await Functions.get_function_by_id(FILTER_ID)
    return {'filter_installed': existing is not None, 'filter_active': bool(existing and existing.is_active)}


def _with_filter(ids, attach: bool) -> list[str]:
    ids = [i for i in (ids or []) if isinstance(i, str) and i != FILTER_ID]
    return [*ids, FILTER_ID] if attach else ids


async def sync_model_defaults(settings: GenUISettings, user_id: str) -> dict:
    """Attach the filter (enabled by default in the composer) to settings.default_models only.

    Only existing model records are updated: a base model without a record must first be saved
    once in Admin > Models (creating one here could change its visibility). Those are reported
    as skipped.
    """
    from open_webui.models.models import ModelForm, Models

    wanted = set(settings.default_models)
    attached, skipped = [], []
    for model in await Models.get_all_models():
        meta = model.meta.model_dump()
        filter_ids = meta.get('filterIds') or []
        default_ids = meta.get('defaultFilterIds') or []
        attach = model.id in wanted
        has = FILTER_ID in filter_ids and FILTER_ID in default_ids
        if attach:
            attached.append(model.id)
        if attach == has and (attach or FILTER_ID not in filter_ids + default_ids):
            continue
        meta['filterIds'] = _with_filter(filter_ids, attach)
        meta['defaultFilterIds'] = _with_filter(default_ids, attach)
        try:
            form = ModelForm(
                id=model.id,
                base_model_id=model.base_model_id,
                name=model.name,
                meta=meta,
                params=model.params.model_dump(),
                commit_message='Generative UI: update default filters',
            )
            await Models.update_model_by_id(model.id, form, user_id=user_id)
        except Exception:
            log.exception('Generative UI: could not update model %s', model.id)
            if attach:
                attached.remove(model.id)
                skipped.append(model.id)
    skipped += sorted(wanted - {m for m in attached} - set(skipped))
    return {'models_attached': sorted(attached), 'skipped_models': sorted(set(skipped))}


async def models_attached() -> list[str]:
    from open_webui.models.models import Models

    return sorted(
        model.id
        for model in await Models.get_all_models()
        if FILTER_ID in ((model.meta.model_dump().get('filterIds')) or [])
    )
