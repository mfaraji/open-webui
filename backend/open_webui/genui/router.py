"""Generative UI API: client policy for browsers, admin settings and instruction preview."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Request

from open_webui.genui import installer
from open_webui.genui.prompt import build_instructions
from open_webui.genui.settings import GenUISettings, client_policy, get_settings, save_settings
from open_webui.utils.auth import get_admin_user, get_verified_user

log = logging.getLogger(__name__)
router = APIRouter()


async def _settings_response(settings: GenUISettings, status: dict | None = None) -> dict:
    status = dict(status or {})
    if 'filter_installed' not in status:
        status.update(await installer.filter_status())
    if 'models_attached' not in status:
        status['models_attached'] = await installer.models_attached()
    status.setdefault('skipped_models', [])
    return {'settings': settings.dump(), 'status': status}


@router.get('/config')
async def get_client_config(user=Depends(get_verified_user)):
    """The renderer policy every signed-in browser needs (no secrets)."""
    return client_policy(await get_settings())


@router.get('/settings')
async def get_admin_settings(user=Depends(get_admin_user)):
    return await _settings_response(await get_settings(force=True))


@router.post('/settings')
async def update_admin_settings(request: Request, form_data: dict, user=Depends(get_admin_user)):
    try:
        settings = GenUISettings.model_validate(form_data.get('settings', form_data))
    except Exception as e:
        raise HTTPException(status_code=400, detail=f'Invalid Generative UI settings: {e}')
    await save_settings(settings)
    status: dict = {}
    try:
        status.update(await installer.ensure_filter(request, user.id, active=settings.enabled))
        status.update(await installer.sync_model_defaults(settings, user.id))
    except Exception as e:
        log.exception('Generative UI: applying settings failed')
        status['error'] = str(e)
    return await _settings_response(settings, status)


@router.get('/instructions')
async def preview_instructions(user=Depends(get_admin_user)):
    text = build_instructions(await get_settings(force=True))
    return {'text': text, 'approx_tokens': len(text) // 4}
