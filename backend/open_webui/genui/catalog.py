"""Loads the protocol catalog shared with the frontend (src/lib/genui/protocol/catalog.ts)."""

import json
from functools import lru_cache
from pathlib import Path

CATALOG_PATH = Path(__file__).with_name('catalog_v1.json')
FILTER_ID = 'generative_ui'


@lru_cache(maxsize=1)
def get_catalog() -> dict:
    with CATALOG_PATH.open(encoding='utf-8') as f:
        return json.load(f)


def component_names() -> list[str]:
    return list(get_catalog()['components'])


def action_names() -> list[str]:
    return list(get_catalog()['actions'])
