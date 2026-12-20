"""Python port of src/lib/genui/protocol/projection.ts: deterministic text view of a spec.

Used for history compaction (earlier UI blocks are replayed to the model as this short text)
and as the text a presentation model sees. $tool bindings cannot be resolved server-side
(the data lives in the message's tool outputs) and render as an ellipsis.
"""

from __future__ import annotations

import json
import re
from typing import Any

from open_webui.genui.catalog import get_catalog
from open_webui.genui.expr import safe_evaluate, truthy
from open_webui.genui.validator import FORBIDDEN_KEYS, is_binding

MAX_PROJECTION = 4000
MAX_TABLE_ROWS = 20
MAX_CHART_POINTS = 24
UNRESOLVED = '…'
_TEMPLATE_RE = re.compile(r'\{\{\s*([A-Za-z_][A-Za-z0-9_]{0,39})\s*\}\}')


def resolve_pointer(root: Any, pointer: str | None) -> Any:
    if not pointer:
        return root
    current = root
    for raw in pointer.split('/')[1:]:
        token = raw.replace('~1', '/').replace('~0', '~')
        if token in FORBIDDEN_KEYS:
            return None
        if isinstance(current, list):
            try:
                index = len(current) - 1 if token == '-' else int(token)
                current = current[index]
            except (ValueError, IndexError):
                return None
        elif isinstance(current, dict) and token in current:
            current = current[token]
        else:
            return None
    return current


def _state_text(value: Any) -> str:
    if value is None:
        return ''
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, separators=(',', ':'))
    return _str(value)


def interpolate(text: str, state: dict) -> str:
    if '{{' not in text:
        return text
    return _TEMPLATE_RE.sub(lambda m: _state_text(state.get(m.group(1))), text)


def _str(value: Any) -> str:
    if value is None:
        return ''
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


class _Resolver:
    def __init__(self, spec: dict):
        self.state = spec.get('state') or {}
        self.data = spec.get('data') or {}

    def value(self, value: Any, prop: dict) -> Any:
        if is_binding(value):
            if '$expr' in value:
                resolved = safe_evaluate(value['$expr'], {**self.data, **self.state})
            elif '$state' in value:
                resolved = self.state.get(value['$state'])
            elif '$data' in value:
                resolved = resolve_pointer(self.data, value['$data'])
            else:
                return UNRESOLVED
        elif prop.get('type') == 'list' and isinstance(value, list) and prop.get('fields'):
            resolved = [self.fields(item, prop['fields']) for item in value if isinstance(item, dict)]
        else:
            resolved = value
        if prop.get('type') == 'text' and isinstance(resolved, str):
            return interpolate(resolved, self.state)
        return resolved

    def fields(self, item: dict, fields: dict) -> dict:
        return {
            key: self.value(value, fields[key]) if key in fields and fields[key]['type'] != 'nodes' else value
            for key, value in item.items()
        }

    def props(self, node: dict) -> dict:
        definition = get_catalog()['components'].get(node.get('type'), {})
        props = definition.get('props', {})
        return {key: self.value(value, props[key]) for key, value in node.items() if key in props}


def _evaluate_when(when: Any, state: dict) -> bool:
    if isinstance(when, dict) and isinstance(when.get('$expr'), str):
        result = truthy(safe_evaluate(when['$expr'], state))
        return not result if when.get('not') else result
    if not isinstance(when, dict) or not isinstance(when.get('$state'), str):
        return True
    value = state.get(when['$state'])
    if 'eq' in when:
        result = value == when['eq']
    elif 'neq' in when:
        result = value != when['neq']
    elif isinstance(when.get('in'), list):
        result = value in when['in']
    else:
        result = bool(value)
    return not result if when.get('not') else result


def _number_text(value: Any) -> str:
    if isinstance(value, bool) or value is None:
        return _str(value) if value is not None else '—'
    if isinstance(value, (int, float)):
        if isinstance(value, float) and not value.is_integer():
            return f'{value:.2f}'.rstrip('0').rstrip('.')
        return f'{int(value):,}' if abs(value) >= 10000 else _str(value)
    return _str(value) if value != '' else '—'


def _cell(value: Any) -> str:
    if value is True:
        return '✓'
    if value is False:
        return '✗'
    return _str(value)


def _escape_cell(text: str) -> str:
    return text.replace('|', '\\|').replace('\n', ' ')


def project_spec(spec: dict, locale: str = 'en', max_length: int = MAX_PROJECTION) -> str:
    """Plain-text/Markdown projection of a validated spec."""
    resolver = _Resolver(spec)
    lines: list[str] = []
    if spec.get('title'):
        lines.append(f'**{spec["title"]}**')

    def walk(node: dict, depth: int) -> None:
        if not isinstance(node, dict) or not _evaluate_when(node.get('when'), resolver.state):
            return
        p = resolver.props(node)
        indent = '  ' * max(0, depth - 1)
        kind = node.get('type')
        if kind in ('card', 'collapsible'):
            if p.get('title'):
                subtitle = f' — {_str(p["subtitle"])}' if p.get('subtitle') else ''
                lines.append(f'{indent}**{_str(p["title"])}**{subtitle}')
        elif kind == 'heading':
            lines.append(f'{"#" * min(6, int(p.get("level") or 3) + 1)} {_str(p.get("text"))}')
        elif kind == 'text':
            lines.append(f'{indent}{_str(p.get("value"))}')
        elif kind == 'markdown':
            lines.append(_str(p.get('text')))
        elif kind == 'metric':
            unit = f' {_str(p["unit"])}' if p.get('unit') and p.get('format') not in ('currency', 'percent', 'duration') else ''
            delta = f' ({_str(p["delta"])})' if p.get('delta') else ''
            lines.append(f'{indent}- {_str(p.get("label"))}: {_number_text(p.get("value"))}{unit}{delta}')
        elif kind in ('progress', 'gauge'):
            unit = f' {_str(p["unit"])}' if p.get('unit') else ''
            maximum = p.get('max') if p.get('max') is not None else 100
            lines.append(
                f'{indent}- {_str(p.get("label")) or "Value"}: {_number_text(p.get("value"))}{unit} / {_number_text(maximum)}'
            )
        elif kind == 'badge':
            lines.append(f'{indent}[{_str(p.get("text"))}]')
        elif kind == 'link':
            lines.append(f'{indent}[{_str(p.get("text"))}]({_str(p.get("url"))})')
        elif kind == 'image':
            lines.append(f'{indent}[Image: {_str(p["alt"])}]' if p.get('alt') else f'{indent}[Image]')
        elif kind == 'code':
            lines.append(f'```{_str(p.get("lang"))}\n{_str(p.get("code"))}\n```')
        elif kind == 'diagram':
            lines.append(f'[{_str(p.get("syntax"))} diagram]')
        elif kind == 'kv':
            for item in p.get('items') or []:
                lines.append(f'{indent}- {_str(item.get("label"))}: {_str(item.get("value"))}')
        elif kind == 'timeline':
            for item in p.get('items') or []:
                time = f'{_str(item["time"])} — ' if item.get('time') else ''
                description = f': {_str(item["description"])}' if item.get('description') else ''
                lines.append(f'{indent}- {time}{_str(item.get("title"))}{description}')
        elif kind == 'causes':
            for index, item in enumerate(p.get('items') or [], start=1):
                lines.append(f'{indent}{index}. **{_str(item.get("title"))}** — {_str(item.get("detail"))}')
                if item.get('sign'):
                    lines.append(f'{indent}   {_str(item["sign"])}')
        elif kind == 'questions':
            for item in p.get('items') or []:
                options = [_str(option.get('label')) for option in item.get('options') or []]
                choices = f' ({" / ".join(options)})' if options else ''
                lines.append(f'{indent}- {_str(item.get("label"))}{choices}')
        elif kind == 'calendar':
            for event in p.get('events') or []:
                time = f' {_str(event["time"])}' if event.get('time') else ''
                lines.append(f'{indent}- {_str(event.get("date"))}{time}: {_str(event.get("title"))}')
        elif kind == 'table':
            columns = p.get('columns') if isinstance(p.get('columns'), list) else []
            rows = p.get('rows') if isinstance(p.get('rows'), list) else []
            if p.get('caption'):
                lines.append(f'{indent}{_str(p["caption"])}')
            if columns:
                lines.append('| ' + ' | '.join(_escape_cell(_str(c.get('label'))) for c in columns) + ' |')
                lines.append('| ' + ' | '.join('---' for _ in columns) + ' |')
                for row in rows[:MAX_TABLE_ROWS]:
                    row = row if isinstance(row, list) else []
                    cells = [_escape_cell(_cell(row[i] if i < len(row) else None)) for i in range(len(columns))]
                    lines.append('| ' + ' | '.join(cells) + ' |')
                if len(rows) > MAX_TABLE_ROWS:
                    lines.append(f'({len(rows) - MAX_TABLE_ROWS} more rows)')
            elif rows == UNRESOLVED:
                lines.append(f'{indent}{UNRESOLVED}')
        elif kind == 'chart':
            labels = p.get('labels') if isinstance(p.get('labels'), list) else []
            if p.get('title'):
                lines.append(f'{indent}{_str(p["title"])}')
            unit = f' {_str(p["unit"])}' if p.get('unit') else ''
            for series in p.get('series') or []:
                data = series.get('data')
                name = f'{_str(series["name"])}: ' if series.get('name') else ''
                if not isinstance(data, list):
                    lines.append(f'{indent}- {name}{UNRESOLVED}')
                    continue
                points = []
                for index, value in enumerate(data[:MAX_CHART_POINTS]):
                    if isinstance(value, list):
                        points.append('(' + ', '.join(_str(v) for v in value) + ')')
                    else:
                        label = f'{labels[index]}: ' if index < len(labels) else ''
                        points.append(f'{label}{_number_text(value)}')
                more = ', …' if len(data) > MAX_CHART_POINTS else ''
                lines.append(f'{indent}- {name}{", ".join(points)}{more}{unit}')
        elif kind == 'tabs':
            for tab in p.get('tabs') or []:
                lines.append(f'{indent}**{_str(tab.get("label"))}**')
                for child in tab.get('children') or []:
                    walk(child, depth + 1)
            return
        for child in node.get('children') or []:
            walk(child, depth + 1)

    walk(spec.get('root') or {}, 0)
    text = '\n'.join(line for line in lines if line.strip())
    return text if len(text) <= max_length else text[:max_length] + '…'
