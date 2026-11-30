"""Admin settings for Generative UI, stored under one Config key ('genui.settings')."""

from __future__ import annotations

import os
import time
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from open_webui.genui.catalog import get_catalog

CONFIG_KEY = 'genui.settings'
CACHE_TTL = 10.0


def _app_servers_default() -> list[str]:
    return [s.strip() for s in os.environ.get('MCP_APP_TRUSTED_SERVERS', '').split(',') if s.strip()]


class ActionSettings(BaseModel):
    prompt: Literal['off', 'fill', 'fill_or_send'] = 'fill'
    link: Literal['off', 'allowlist', 'confirm', 'allow'] = 'confirm'
    copy_: bool = Field(True, alias='copy')
    forms: bool = True
    # Tool requests compose a chat message; the model then calls the tool through the normal
    # tool loop, so the user's permissions and approval mode still apply.
    tools: bool = True

    model_config = {'populate_by_name': True}


class ResourceSettings(BaseModel):
    images: Literal['off', 'allowlist', 'https'] = 'https'
    domains: list[str] = []

    @field_validator('domains', mode='before')
    @classmethod
    def _domains(cls, value):
        if isinstance(value, str):
            value = value.replace('\n', ',').split(',')
        if not isinstance(value, list):
            return []
        out = []
        for item in value:
            if not isinstance(item, str):
                continue
            domain = item.strip().lower().removeprefix('https://').removeprefix('http://').split('/')[0]
            if domain and domain not in out:
                out.append(domain)
        return out[:200]


class PresentationSettings(BaseModel):
    enabled: bool = False
    model_id: str = ''
    mode: Literal['repair', 'delegate'] = 'repair'
    delegate_models: list[str] = []
    timeout: float = Field(20, ge=2, le=120)


class GenUISettings(BaseModel):
    enabled: bool = True
    mode: Literal['auto', 'on_request'] = 'auto'
    components: list[str] | None = None
    limits: dict[str, int] = {}
    actions: ActionSettings = ActionSettings()
    resources: ResourceSettings = ResourceSettings()
    compact_history: bool = True
    app_servers: list[str] = Field(default_factory=_app_servers_default)
    presentation: PresentationSettings = PresentationSettings()
    default_models: list[str] = []

    @field_validator('components', mode='before')
    @classmethod
    def _components(cls, value):
        if value is None:
            return None
        if not isinstance(value, list):
            return None
        known = get_catalog()['components']
        return [name for name in dict.fromkeys(value) if isinstance(name, str) and name in known]

    @field_validator('limits', mode='before')
    @classmethod
    def _limits(cls, value):
        if not isinstance(value, dict):
            return {}
        ceilings = get_catalog()['limits']
        out = {}
        for key, raw in value.items():
            if key not in ceilings or isinstance(raw, bool):
                continue
            try:
                number = int(raw)
            except (TypeError, ValueError):
                continue
            # Admins may tighten limits; never exceed the protocol ceilings.
            if number > 0:
                out[key] = min(number, ceilings[key])
        return out

    @field_validator('app_servers', 'default_models', mode='before')
    @classmethod
    def _id_list(cls, value):
        if isinstance(value, str):
            value = value.split(',')
        if not isinstance(value, list):
            return []
        return [item.strip() for item in dict.fromkeys(value) if isinstance(item, str) and item.strip()]

    def effective_limits(self) -> dict[str, int]:
        return {**get_catalog()['limits'], **self.limits}

    def dump(self) -> dict:
        return self.model_dump(by_alias=True)


def client_policy(settings: GenUISettings) -> dict:
    """The GenUIPolicy served to browsers (src/lib/genui/protocol/types.ts)."""
    return {
        'enabled': settings.enabled,
        'components': settings.components,
        'limits': settings.effective_limits(),
        'actions': {
            'prompt': settings.actions.prompt,
            'link': settings.actions.link,
            'copy': settings.actions.copy_,
            'forms': settings.actions.forms,
            'tools': settings.actions.tools,
        },
        'resources': {'images': settings.resources.images, 'domains': list(settings.resources.domains)},
    }


_cache: tuple[float, GenUISettings] | None = None


def parse_settings(raw) -> GenUISettings:
    try:
        return GenUISettings.model_validate(raw if isinstance(raw, dict) else {})
    except Exception:
        return GenUISettings()


async def get_settings(force: bool = False) -> GenUISettings:
    global _cache
    now = time.monotonic()
    if _cache and not force and now - _cache[0] < CACHE_TTL:
        return _cache[1]
    from open_webui.models.config import Config

    settings = parse_settings(await Config.get(CONFIG_KEY, None))
    _cache = (now, settings)
    return settings


async def save_settings(settings: GenUISettings) -> GenUISettings:
    global _cache
    from open_webui.models.config import Config

    await Config.upsert({CONFIG_KEY: settings.dump()})
    _cache = (time.monotonic(), settings)
    return settings
