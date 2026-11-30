"""Builds the compact model instructions for Generative UI from the catalog and admin settings."""

from __future__ import annotations

import hashlib
import json
from functools import lru_cache

from open_webui.genui.catalog import get_catalog
from open_webui.genui.settings import GenUISettings

_CATEGORY_TITLES = {'layout': 'Layout', 'data': 'Data', 'content': 'Content', 'input': 'Input'}

EXAMPLE = {
    'v': 1,
    'title': 'Berlin today',
    'state': {'view': 0},
    'actions': {'week': {'type': 'prompt', 'text': 'Show the 7-day forecast for Berlin'}},
    'root': {
        'type': 'card',
        'title': 'Berlin',
        'subtitle': 'Partly cloudy',
        'icon': 'cloud-sun',
        'children': [
            {
                'type': 'grid',
                'cols': {'base': 2, 'md': 3},
                'children': [
                    {'type': 'metric', 'label': 'Now', 'value': 18, 'unit': '°C', 'delta': '+3 vs yesterday', 'trend': 'up'},
                    {'type': 'metric', 'label': 'Wind', 'value': 12, 'unit': 'km/h'},
                    {'type': 'metric', 'label': 'Rain', 'value': 20, 'format': 'percent'},
                ],
            },
            {
                'type': 'chart',
                'kind': 'line',
                'title': 'Hourly temperature',
                'labels': ['09', '12', '15', '18'],
                'series': [{'name': '°C', 'data': [12, 17, 19, 15]}],
            },
            {'type': 'button', 'label': '7-day forecast', 'on': {'click': 'week'}},
        ],
    },
}


# Enums explained once in the instructions instead of on every component.
_SHARED_ENUMS = {'gap', 'align', 'justify'}


def _prop_sig(name: str, prop: dict) -> str:
    sig = name
    kind = prop['type']
    if kind == 'enum' and len(prop.get('values', [])) <= 6 and name not in _SHARED_ENUMS:
        sig += ':' + '|'.join(prop['values'])
    elif kind == 'list' and prop.get('fields'):
        sig += '[{' + ','.join(_prop_sig(k, v) for k, v in prop['fields'].items()) + '}]'
    elif kind == 'events':
        sig = 'on:{' + '|'.join(prop.get('values', [])) + ':action}'
    elif kind == 'key':
        sig += ':stateKey'
    if prop.get('required'):
        sig += '*'
    return sig


def component_lines(settings: GenUISettings) -> list[str]:
    catalog = get_catalog()
    allowed = settings.components
    lines: list[str] = []
    for category, title in _CATEGORY_TITLES.items():
        items = []
        for name, definition in catalog['components'].items():
            if definition['category'] != category or (allowed is not None and name not in allowed):
                continue
            if name == 'form' and not settings.actions.forms:
                continue
            props = ','.join(_prop_sig(k, v) for k, v in definition['props'].items())
            kids = ',children' if definition['children'] else ''
            items.append(f'{name}({props}{kids})')
        if items:
            lines.append(f'{title}: ' + ' '.join(items))
    return lines


def action_lines(settings: GenUISettings) -> list[str]:
    catalog = get_catalog()
    enabled = {
        'prompt': settings.actions.prompt != 'off',
        'link': settings.actions.link != 'off',
        'copy': settings.actions.copy_,
    }
    lines = []
    for name, definition in catalog['actions'].items():
        if not enabled.get(name, True):
            continue
        props = {k: v for k, v in definition['props'].items() if k != 'confirm'}
        desc = definition['desc'].split(';')[0]
        if name == 'prompt':
            if settings.actions.prompt == 'fill_or_send':
                desc = 'put text in the chat composer; with send:true the user confirms and it is sent'
            else:
                props.pop('send', None)
                desc = 'put text in the chat composer for the user to send'
        lines.append(f'- {name}({",".join(_prop_sig(k, v) for k, v in props.items())}): {desc}')
    return lines


def _settings_key(settings: GenUISettings) -> str:
    return hashlib.sha256(json.dumps(settings.dump(), sort_keys=True, default=str).encode()).hexdigest()


def build_instructions(settings: GenUISettings) -> str:
    return _build_cached(_settings_key(settings), settings.model_dump_json(by_alias=True))


@lru_cache(maxsize=16)
def _build_cached(_key: str, settings_json: str) -> str:
    settings = GenUISettings.model_validate_json(settings_json)
    catalog = get_catalog()
    limits = settings.effective_limits()
    tones = '|'.join(catalog['tones'])
    formats = '|'.join(catalog['formats'])
    icons = ' '.join(catalog['icons'])

    if settings.mode == 'on_request':
        when = (
            'Use it ONLY when the user explicitly asks for a visual, chart, table, dashboard or interactive view. '
            'Otherwise answer in normal Markdown.'
        )
    else:
        when = (
            'Use it when it clearly helps: several numbers or series, comparisons, schedules/events, progress, '
            'choices the user can act on. Prefer plain Markdown for short or conversational answers, single facts, '
            'opinions, explanations, code, or when the user asks for text.'
        )

    parts = [
        '## Interactive UI (genui)',
        'You can show an interactive view inside your answer by writing a fenced code block with the language '
        '`genui` containing ONE JSON object. The chat renders it as native, themed UI. ' + when,
        'Rules:',
        '- Write a short lead sentence in normal prose before the block; keep the key facts readable in prose too.',
        '- Usually at most one block per answer. Never invent component types, props or data; use only real data '
        '(from tools, the conversation or your knowledge) and say when values are estimates.',
        f'- Envelope: {{"v":1,"title":str,"state":{{key:value}},"data":{{...}},"actions":{{name:action}},"root":node}}. '
        'Valid JSON only: no comments, no trailing commas.',
        '- Node: {"type":..., props..., "children":[nodes]}. Every node may also have id, '
        'when:{"$state":key,"eq"|"neq"|"in"|"not":...} (show conditionally), a11y:{label,description}, '
        'hide:narrow|wide, span (grid column span).',
        '- Compose from generic primitives (a weather answer = card + grid of metrics + chart + tabs; a comparison = '
        'table; a plan = timeline). Keep it compact: '
        f'≤{limits["maxNodes"]} nodes, depth ≤{limits["maxDepth"]}, ≤{limits["maxRows"]} table rows, '
        f'≤{limits["maxPoints"]} chart points.',
        f'- tone: {tones}. format: {formats}. gap: none|xs|sm|md|lg. align/justify: start|center|end'
        f'|stretch|baseline|between|around. icon: {icons}.',
        '- Text props accept text or numbers and {{key}} templates filled from state. Data props (value, labels, '
        'data, rows, items, options…) also accept bindings: {"$state":key}, {"$data":"/json/pointer"} into "data", '
        'or {"$tool":"<tool name>","path":"/json/pointer"} into a JSON result returned by a tool earlier in THIS '
        'response. Prefer $tool for large tool data instead of copying numbers.',
        '- Inputs (checkbox, slider, select, date, input, segmented, tabs) store their value in state via bind:key; '
        'other nodes react via $state bindings, when, and {{key}} templates.',
        'Components (* = required):',
        *component_lines(settings),
    ]
    actions = action_lines(settings)
    if actions:
        parts += [
            'Actions: declare once in "actions", reference by name via on:{event:name}. Never create actions for things '
            'you cannot do; work needing a tool goes through a prompt action the user sends. Any action accepts '
            'confirm:"question" for sensitive or irreversible steps.',
            *actions,
        ]
    else:
        parts.append('Interactive actions are disabled; do not declare "actions".')
    if settings.app_servers:
        parts.append(
            'Tools from these MCP servers already display their own app UI; do not build a genui view for their '
            'results: ' + ', '.join(settings.app_servers) + '.'
        )
    example = json.loads(json.dumps(EXAMPLE))
    if settings.actions.prompt == 'off':
        example.pop('actions')
        example['root']['children'] = [c for c in example['root']['children'] if c['type'] != 'button']
    parts += [
        '- Accessibility: give images alt text, charts a title, icons a label when they carry meaning.',
        'Example:',
        '```genui\n' + json.dumps(example, ensure_ascii=False, separators=(',', ':')) + '\n```',
    ]
    return '\n'.join(parts)
