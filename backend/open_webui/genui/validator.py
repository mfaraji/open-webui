"""Python port of src/lib/genui/protocol/{parse,validate}.ts.

Used to repair/validate presentation-model output, to compact history and in tests. The browser
validates again before rendering; this module never trusts its input either.
"""

from __future__ import annotations

import json
import math
import re
from typing import Any
from urllib.parse import urlsplit

from open_webui.genui.catalog import get_catalog
from open_webui.genui.expr import ExprError, compile_expr

FORBIDDEN_KEYS = {'__proto__', 'constructor', 'prototype'}
KEY_RE = re.compile(r'^[A-Za-z_][A-Za-z0-9_]{0,39}$')
ID_RE = re.compile(r'^[A-Za-z0-9_-]{1,64}$')
TOOL_RE = re.compile(r'^[A-Za-z0-9_.:-]{1,128}$')
MAX_ARGS_BYTES = 4096
ENUM_ALIASES = {'left': 'start', 'right': 'end', 'middle': 'center', 'centre': 'center'}
POINTER_RE = re.compile(r'^(/([^/~]|~[01])*)*$')
DATE_RE = re.compile(
    r'^(\d{4}-\d{2}(-\d{2}([T ]\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:?\d{2})?)?)?|\d{2}:\d{2}(:\d{2})?)$'
)
DATA_IMAGE_RE = re.compile(r'^data:image/(png|jpeg|gif|webp);base64,[A-Za-z0-9+/=]+$')
MAX_SHORT_STRING = 200
MAX_OPTIONS = 50
MAX_CELLS = 50
MAX_JSON_DEPTH = 64

BINDABLE = {'text', 'markdown', 'number', 'boolean', 'strings', 'values', 'rows', 'list', 'options', 'json'}
# Prop types a calculated ($expr) value may fill.
EXPR_TYPES = {'text', 'number', 'boolean', 'strings', 'values'}

# ```genui ... ``` or ~~~genui ... ~~~ (an unclosed fence runs to the end of the text).
FENCE_RE = re.compile(
    r'(?m)^ {0,3}(?P<fence>`{3,}|~{3,})[ \t]*genui\b[^\n]*\n(?P<body>[\s\S]*?)(?:^ {0,3}(?P=fence)[`~]*[ \t]*$|\Z)',
    re.IGNORECASE,
)


class GenUIParseError(ValueError):
    pass


class _Invalid:
    pass


INVALID = _Invalid()


def default_policy() -> dict:
    catalog = get_catalog()
    return {
        'enabled': True,
        'components': None,
        'limits': dict(catalog['limits']),
        'actions': {'prompt': 'fill', 'link': 'confirm', 'copy': True, 'forms': True},
        'resources': {'images': 'https', 'domains': []},
    }


def extract_blocks(markdown: str) -> list[tuple[int, int, str]]:
    """Return (start, end, json_text) for each genui fence in Markdown text."""
    if not isinstance(markdown, str) or 'genui' not in markdown.lower():
        return []
    return [(m.start(), m.end(), m.group('body')) for m in FENCE_RE.finditer(markdown)]


def _rebuild(value: Any, depth: int) -> Any:
    if depth > MAX_JSON_DEPTH:
        raise GenUIParseError('UI block is nested too deeply')
    if value is None or isinstance(value, (str, bool)):
        return value
    if isinstance(value, (int, float)):
        if isinstance(value, float) and not math.isfinite(value):
            raise GenUIParseError('Non-finite number')
        return value
    if isinstance(value, list):
        return [_rebuild(item, depth + 1) for item in value]
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            if key in FORBIDDEN_KEYS:
                raise GenUIParseError(f'Forbidden key "{key}"')
            out[key] = _rebuild(item, depth + 1)
        return out
    raise GenUIParseError('Unsupported JSON value')


def parse_spec_text(text: str, max_bytes: int) -> Any:
    trimmed = (text or '').strip()
    if not trimmed:
        raise GenUIParseError('Empty UI block')
    if len(trimmed.encode('utf-8')) > max_bytes:
        raise GenUIParseError(f'UI block exceeds {max_bytes} bytes')
    def load(text):
        return json.loads(text, parse_constant=lambda c: (_ for _ in ()).throw(GenUIParseError(c)))

    try:
        parsed = load(trimmed)
    except GenUIParseError:
        raise GenUIParseError('Non-finite number')
    except (ValueError, RecursionError) as e:
        repaired = repair_closers(trimmed)
        try:
            parsed = load(repaired) if repaired else None
        except (ValueError, RecursionError, GenUIParseError):
            parsed = None
        if parsed is None:
            raise GenUIParseError(f'Invalid JSON: {e}')
    return _rebuild(parsed, 0)


def repair_closers(text: str) -> str | None:
    """Rebuild the trailing run of closing brackets from the bracket stack.

    Long generated specs sometimes end with one bracket too many, too few or misordered
    (`]}]}` vs `}]}}`). Mirrors repairClosers in protocol/parse.ts; the result is validated
    like any other input, so a wrong guess can only fail validation, never widen it.
    """
    core = text.rstrip()
    # Only when the model finished the block: a truncated body is never "completed".
    if not core.endswith(('}', ']')):
        return None
    while core and core[-1] in ']} \n\r\t':
        core = core[:-1]
    stack: list[str] = []
    in_string = escaped = False
    for ch in core:
        if in_string:
            if escaped:
                escaped = False
            elif ch == '\\':
                escaped = True
            elif ch == '"':
                in_string = False
        elif ch == '"':
            in_string = True
        elif ch in '{[':
            stack.append('}' if ch == '{' else ']')
        elif ch in '}]':
            if not stack or stack.pop() != ch:
                return None
    if in_string or not stack:
        return None
    repaired = core + ''.join(reversed(stack))
    return repaired if repaired != text.strip() else None


def is_binding(value: Any) -> bool:
    return isinstance(value, dict) and ('$state' in value or '$data' in value or '$tool' in value or '$expr' in value)


def safe_https_url(value: Any) -> str | None:
    if not isinstance(value, str) or len(value) > 2048 or any(ch.isspace() for ch in value):
        return None
    try:
        parts = urlsplit(value)
    except ValueError:
        return None
    if parts.scheme.lower() != 'https' or not parts.hostname or parts.username or parts.password:
        return None
    return value


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _to_number(value: Any):
    if isinstance(value, str) and value.strip():
        try:
            value = float(value)
        except ValueError:
            return None
        return int(value) if value.is_integer() else value
    return value if _is_number(value) else None


class _Validator:
    def __init__(self, policy: dict, allow_bindings: bool = True):
        self.policy = policy
        self.limits = policy['limits']
        self.allow_bindings = allow_bindings
        self.catalog = get_catalog()
        self.issues: list[dict] = []
        self.nodes = 0
        self.degraded = 0
        self.action_names: set[str] = set()
        self.reserved = {'type', 'children', *self.catalog['common'].keys()}

    def error(self, path, message):
        self.issues.append({'path': path, 'message': message, 'severity': 'error'})
        return INVALID

    def warn(self, path, message):
        self.issues.append({'path': path, 'message': message, 'severity': 'warning'})

    # -- props -------------------------------------------------------------------------------
    def expr(self, source, path: str):
        try:
            compile_expr(source)
        except ExprError as e:
            return self.error(path, f'Invalid $expr: {e}')
        return source

    def binding(self, value: dict, path: str):
        keys = list(value)
        if '$expr' in value:
            if len(keys) != 1:
                return self.error(path, 'An $expr binding takes no other fields')
            source = self.expr(value['$expr'], path)
            return INVALID if source is INVALID else {'$expr': source}
        if '$state' in value:
            if len(keys) != 1 or not isinstance(value['$state'], str) or not KEY_RE.match(value['$state']):
                return self.error(path, 'Invalid $state binding')
            return {'$state': value['$state']}
        if '$data' in value:
            if len(keys) != 1 or not isinstance(value['$data'], str) or not POINTER_RE.match(value['$data']):
                return self.error(path, 'Invalid $data binding (use a JSON pointer like "/hourly/temp")')
            return {'$data': value['$data']}
        if not isinstance(value.get('$tool'), str) or not TOOL_RE.match(value['$tool']):
            return self.error(path, 'Invalid $tool binding')
        out = {'$tool': value['$tool']}
        for key in keys:
            if key == '$tool':
                continue
            if key == 'path' and isinstance(value[key], str) and POINTER_RE.match(value[key]):
                out['path'] = value[key]
            elif key == 'call' and isinstance(value[key], int) and not isinstance(value[key], bool):
                out['call'] = value[key]
            else:
                return self.error(path, f'Invalid $tool binding field "{key}"')
        return out

    def text(self, value, path, maximum):
        if _is_number(value):
            return value
        if isinstance(value, bool):
            return 'true' if value else 'false'
        if not isinstance(value, str):
            return self.error(path, 'Expected text')
        if len(value) > maximum:
            self.warn(path, f'Text truncated to {maximum} characters')
            return value[:maximum]
        return value

    def number(self, value, prop, path):
        number = _to_number(value)
        if number is None:
            return self.error(path, 'Expected a number')
        if prop.get('min') is not None and number < prop['min']:
            number = prop['min']
        if prop.get('max') is not None and number > prop['max']:
            number = prop['max']
        return number

    def one_of(self, value, allowed, path):
        if isinstance(value, str) and value in allowed:
            return value
        # Physical alignment words models often use for the logical (RTL-safe) values.
        alias = ENUM_ALIASES.get(value) if isinstance(value, str) else None
        if alias and alias in allowed:
            return alias
        return self.error(path, f'Expected one of: {", ".join(list(allowed)[:12])}')

    def prop(self, value, prop: dict, path: str):
        kind = prop['type']
        if is_binding(value):
            if '$expr' in value and kind not in EXPR_TYPES:
                return self.error(path, '$expr can only fill text, number, boolean, labels or data values')
            if self.allow_bindings and kind in BINDABLE and 'children' not in (prop.get('fields') or {}):
                return self.binding(value, path)
            return self.error(path, 'Binding not allowed here')
        limits = self.limits
        if kind == 'text':
            return self.text(value, path, limits['maxString'])
        if kind == 'markdown':
            return self.text(value, path, limits['maxMarkdown'])
        if kind == 'string':
            return value[:MAX_SHORT_STRING] if isinstance(value, str) else self.error(path, 'Expected a string')
        if kind == 'number':
            return self.number(value, prop, path)
        if kind == 'boolean':
            if isinstance(value, bool):
                return value
            if value in ('true', 'false'):
                return value == 'true'
            return self.error(path, 'Expected true or false')
        if kind == 'enum':
            return self.one_of(value, prop.get('values') or [], path)
        if kind == 'tone':
            return self.one_of(value, self.catalog['tones'], path)
        if kind == 'format':
            return self.one_of(value, self.catalog['formats'], path)
        if kind == 'icon':
            return self.one_of(value, self.catalog['icons'], path)
        if kind == 'url':
            url = safe_https_url(value)
            return url if url else self.error(path, 'Expected an https URL')
        if kind == 'image':
            if isinstance(value, str) and DATA_IMAGE_RE.match(value) and len(value) <= limits['maxBytes']:
                return value
            url = safe_https_url(value)
            return url if url else self.error(path, 'Expected an https image URL')
        if kind == 'key':
            return value if isinstance(value, str) and KEY_RE.match(value) else self.error(path, 'Invalid state key')
        if kind == 'id':
            return value if isinstance(value, str) and ID_RE.match(value) else self.error(path, 'Invalid id')
        if kind == 'date':
            if isinstance(value, str) and DATE_RE.match(value):
                return value
            return self.error(path, 'Expected an ISO date (YYYY-MM-DD)')
        if kind == 'cols':
            return self.cols(value, path)
        if kind == 'nodes':
            return self.node_list(value, path, 0) if isinstance(value, list) else self.error(path, 'Expected nodes')
        if kind == 'list':
            return self.list(value, prop, path)
        if kind == 'strings':
            return self.strings(value, path)
        if kind == 'values':
            return self.values(value, path)
        if kind == 'rows':
            return self.rows(value, path)
        if kind == 'options':
            return self.options(value, path)
        if kind == 'events':
            return self.events(value, prop, path)
        if kind == 'json':
            return value
        if kind == 'tool':
            return value if isinstance(value, str) and TOOL_RE.match(value) else self.error(path, 'Invalid tool name')
        if kind == 'args':
            return self.args(value, path)
        return self.error(path, f'Unsupported prop type {kind}')

    def args(self, value, path):
        if not isinstance(value, dict):
            return self.error(path, 'Expected an object of tool arguments')
        text = json.dumps(value, ensure_ascii=False, separators=(',', ':'))
        if len(text) > MAX_ARGS_BYTES:
            return self.error(path, 'Tool arguments are too large')

        def depth(item):
            if isinstance(item, dict):
                return 1 + max([depth(v) for v in item.values()] or [0])
            if isinstance(item, list):
                return 1 + max([depth(v) for v in item] or [0])
            return 0

        if depth(value) > 3:
            return self.error(path, 'Tool arguments are nested too deeply')
        return json.loads(text)

    def cols(self, value, path):
        def valid(n):
            return isinstance(n, int) and not isinstance(n, bool) and 1 <= n <= 6

        if valid(value):
            return value
        if isinstance(value, dict):
            out = {}
            for key, n in value.items():
                if key not in ('base', 'sm', 'md', 'lg') or not valid(n):
                    return self.error(path, 'Invalid cols')
                out[key] = n
            return out
        return self.error(path, 'Expected cols 1-6 or {base,sm,md,lg}')

    def list(self, value, prop, path):
        if not isinstance(value, list):
            return self.error(path, 'Expected an array')
        maximum = min(prop.get('maxItems') or self.limits['maxListItems'], self.limits['maxListItems'])
        if len(value) > maximum:
            self.warn(path, f'Only the first {maximum} items are shown')
        items = []
        for index, item in enumerate(value[:maximum]):
            item_path = f'{path}[{index}]'
            if not isinstance(item, dict):
                self.error(item_path, 'Expected an object')
                continue
            out = self.fields(item, prop.get('fields') or {}, item_path)
            if out is not INVALID:
                items.append(out)
        return items

    def fields(self, value: dict, fields: dict, path: str):
        out = {}
        for key, raw in value.items():
            prop = fields.get(key)
            if prop is None:
                self.warn(f'{path}.{key}', 'Unknown field ignored')
                continue
            result = self.prop(raw, prop, f'{path}.{key}')
            if result is not INVALID:
                out[key] = result
        for key, prop in fields.items():
            if prop.get('required') and key not in out:
                self.error(f'{path}.{key}', 'Required field missing')
                return INVALID
        return out

    def strings(self, value, path):
        if not isinstance(value, list):
            return self.error(path, 'Expected an array of labels')
        if len(value) > self.limits['maxPoints']:
            self.warn(path, 'Labels truncated')
        return [
            item[:MAX_SHORT_STRING] if isinstance(item, str) else '' if item is None else _js_string(item)
            for item in value[: self.limits['maxPoints']]
        ]

    def values(self, value, path):
        if not isinstance(value, list):
            return self.error(path, 'Expected an array of numbers')
        if len(value) > self.limits['maxPoints']:
            self.warn(path, 'Data points truncated')
        return [
            [_to_number(item[0]), _to_number(item[1])] if isinstance(item, list) and len(item) == 2 else _to_number(item)
            for item in value[: self.limits['maxPoints']]
        ]

    def cell(self, value):
        if value is None or isinstance(value, bool):
            return value
        if isinstance(value, (int, float)):
            return value if math.isfinite(value) else None
        if isinstance(value, str):
            return value[: self.limits['maxString']]
        return json.dumps(value, ensure_ascii=False, separators=(',', ':'))[:MAX_SHORT_STRING]

    def rows(self, value, path):
        if not isinstance(value, list):
            return self.error(path, 'Expected an array of rows')
        if len(value) > self.limits['maxRows']:
            self.warn(path, f'Only the first {self.limits["maxRows"]} rows are kept')
        out = []
        for row in value[: self.limits['maxRows']]:
            cells = row if isinstance(row, list) else list(row.values()) if isinstance(row, dict) else [row]
            out.append([self.cell(cell) for cell in cells[:MAX_CELLS]])
        return out

    def options(self, value, path):
        if not isinstance(value, list):
            return self.error(path, 'Expected an array of options')
        out = []
        for option in value[:MAX_OPTIONS]:
            if isinstance(option, str) or _is_number(option):
                out.append({'label': _js_string(option), 'value': _js_string(option)})
            elif isinstance(option, dict) and option.get('value') is not None:
                option_value = _js_string(option['value'])[:MAX_SHORT_STRING]
                label = option['label'][:MAX_SHORT_STRING] if isinstance(option.get('label'), str) else option_value
                out.append({'label': label, 'value': option_value})
        return out if out else self.error(path, 'No valid options')

    def events(self, value, prop, path):
        if not isinstance(value, dict):
            return self.error(path, 'Expected {"event": "actionName"}')
        out = {}
        for event, action in value.items():
            if event not in (prop.get('values') or []):
                self.warn(f'{path}.{event}', 'Unsupported event ignored')
            elif not isinstance(action, str) or action not in self.action_names:
                self.warn(f'{path}.{event}', f'Unknown or disallowed action "{action}"')
            else:
                out[event] = action
        return out

    def when(self, value, path):
        if isinstance(value, dict) and '$expr' in value:
            source = self.expr(value['$expr'], path)
            if source is INVALID:
                return None
            return {'$expr': source, 'not': True} if value.get('not') is True else {'$expr': source}
        if not isinstance(value, dict) or not isinstance(value.get('$state'), str) or not KEY_RE.match(value['$state']):
            self.warn(path, 'Invalid when condition ignored')
            return None
        out = {'$state': value['$state']}
        if 'eq' in value:
            out['eq'] = value['eq']
        if 'neq' in value:
            out['neq'] = value['neq']
        if isinstance(value.get('in'), list):
            out['in'] = value['in'][:MAX_OPTIONS]
        if value.get('not') is True:
            out['not'] = True
        return out

    @staticmethod
    def a11y(value):
        if not isinstance(value, dict):
            return None
        out = {}
        if isinstance(value.get('label'), str):
            out['label'] = value['label'][:MAX_SHORT_STRING]
        if isinstance(value.get('description'), str):
            out['description'] = value['description'][:500]
        if value.get('live') in ('polite', 'off'):
            out['live'] = value['live']
        return out

    # -- nodes -------------------------------------------------------------------------------
    def node_list(self, value: list, path: str, depth: int) -> list:
        out = []
        for index, child in enumerate(value):
            node = self.node(child, f'{path}[{index}]', depth)
            if node:
                out.append(node)
        return out

    def degrade(self, value: dict, path: str, depth: int):
        self.degraded += 1
        children = (
            self.node_list(value['children'], f'{path}.children', depth + 1)
            if isinstance(value.get('children'), list)
            else []
        )
        if children:
            return {'type': 'stack', 'children': children}
        for key in ('text', 'value', 'label', 'title'):
            text = value.get(key)
            if isinstance(text, str) or _is_number(text):
                return {'type': 'text', 'value': _js_string(text)[: self.limits['maxString']]}
        return None

    def component_allowed(self, type_: str) -> bool:
        if type_ not in self.catalog['components']:
            return False
        allowed = self.policy.get('components')
        if allowed is not None and type_ not in allowed:
            return False
        return type_ not in ('form', 'questions') or self.policy['actions'].get('forms', True)

    def node(self, value, path: str, depth: int):
        if not isinstance(value, dict) or not isinstance(value.get('type'), str):
            self.error(path, 'Expected a node with a "type"')
            self.degraded += 1
            return None
        if depth >= self.limits['maxDepth']:
            self.error(path, f'Nesting deeper than {self.limits["maxDepth"]} levels')
            self.degraded += 1
            return None
        self.nodes += 1
        if self.nodes > self.limits['maxNodes']:
            if self.nodes == self.limits['maxNodes'] + 1:
                self.error(path, f'More than {self.limits["maxNodes"]} nodes')
            self.degraded += 1
            return None
        type_ = value['type'].strip()
        definition = self.catalog['components'].get(type_)
        if not self.component_allowed(type_):
            self.warn(path, f'Component "{type_}" is disabled' if definition else f'Unknown component "{type_}"')
            return self.degrade(value, path, depth)

        node: dict = {'type': type_}
        if 'id' in value:
            if isinstance(value['id'], str) and ID_RE.match(value['id']):
                node['id'] = value['id']
            else:
                self.warn(f'{path}.id', 'Invalid id ignored')
        if 'when' in value:
            when = self.when(value['when'], f'{path}.when')
            if when:
                node['when'] = when
        if 'a11y' in value:
            a11y = self.a11y(value['a11y'])
            if a11y:
                node['a11y'] = a11y
        if value.get('hide') in ('narrow', 'wide'):
            node['hide'] = value['hide']
        span = value.get('span')
        if isinstance(span, int) and not isinstance(span, bool) and 1 <= span <= 6:
            node['span'] = span
        if definition['children']:
            node['children'] = (
                self.node_list(value['children'], f'{path}.children', depth + 1)
                if isinstance(value.get('children'), list)
                else []
            )
        elif 'children' in value:
            self.warn(f'{path}.children', f'"{type_}" does not take children')

        missing = False
        for key, raw in value.items():
            if key in self.reserved:
                continue
            prop = definition['props'].get(key)
            if prop is None:
                self.warn(f'{path}.{key}', f'Unknown prop "{key}" ignored')
                continue
            if prop['type'] == 'list' and 'children' in (prop.get('fields') or {}):
                result = self.panels(raw, prop, f'{path}.{key}', depth + 1)
            else:
                result = self.prop(raw, prop, f'{path}.{key}')
            if result is not INVALID:
                node[key] = result
        for key, prop in definition['props'].items():
            if prop.get('required') and key not in node:
                if prop['type'] == 'events':
                    continue
                self.error(f'{path}.{key}', f'Required prop "{key}" missing or invalid')
                missing = True
        return self.degrade(value, path, depth) if missing else node

    def panels(self, value, prop, path, depth):
        if not isinstance(value, list):
            return self.error(path, 'Expected an array')
        maximum = prop.get('maxItems') or self.limits['maxListItems']
        fields = {k: v for k, v in (prop.get('fields') or {}).items() if k != 'children'}
        panels = []
        for index, item in enumerate(value[:maximum]):
            item_path = f'{path}[{index}]'
            if not isinstance(item, dict):
                self.error(item_path, 'Expected an object')
                continue
            rest = {k: v for k, v in item.items() if k != 'children'}
            out = self.fields(rest, fields, item_path)
            if out is INVALID:
                continue
            children = item.get('children')
            out['children'] = (
                self.node_list(children, f'{item_path}.children', depth + 1) if isinstance(children, list) else []
            )
            panels.append(out)
        return panels if panels else self.error(path, 'No valid panels')

    def action(self, value, path):
        if not isinstance(value, dict) or value.get('type') not in self.catalog['actions']:
            self.warn(path, 'Unknown action type')
            return None
        actions = self.policy['actions']
        type_ = value['type']
        if (
            (type_ == 'prompt' and actions.get('prompt') == 'off')
            or (type_ == 'link' and actions.get('link') == 'off')
            or (type_ == 'copy' and not actions.get('copy', True))
            or (type_ == 'tool' and (not actions.get('tools', True) or actions.get('prompt') == 'off'))
        ):
            self.warn(path, f'Action type "{type_}" is disabled')
            return None
        props = {k: v for k, v in value.items() if k != 'type'}
        out = self.fields(props, self.catalog['actions'][type_]['props'], path)
        if out is INVALID:
            return None
        # A tool request whose arguments were dropped would ask for something else entirely.
        if type_ == 'tool' and 'args' in props and 'args' not in out:
            return None
        return {'type': type_, **out}

    def spec(self, raw):
        if not isinstance(raw, dict):
            self.error('', 'UI block must be a JSON object')
            return None
        if 'v' not in raw:
            self.error('v', 'Missing protocol version "v"')
            return None
        if raw['v'] != self.catalog['version'] or isinstance(raw['v'], bool):
            self.error('v', f'Unsupported protocol version {json.dumps(raw["v"])}')
            return None

        state = {}
        if isinstance(raw.get('state'), dict):
            for key, value in list(raw['state'].items())[: self.limits['maxStateKeys']]:
                if KEY_RE.match(key):
                    state[key] = value
                else:
                    self.warn(f'state.{key}', 'Invalid state key ignored')
        data = raw['data'] if isinstance(raw.get('data'), dict) else {}

        actions = {}
        if isinstance(raw.get('actions'), dict):
            for name, value in list(raw['actions'].items())[: self.limits['maxActions']]:
                if not KEY_RE.match(name):
                    self.warn(f'actions.{name}', 'Invalid action name ignored')
                    continue
                action = self.action(value, f'actions.{name}')
                if action:
                    actions[name] = action
                    self.action_names.add(name)

        root_value = raw.get('root')
        if root_value is None and isinstance(raw.get('type'), str):
            root_value = {k: v for k, v in raw.items() if k not in ('v', 'title', 'brief', 'state', 'data', 'actions')}
        root = self.node(root_value, 'root', 0)
        if not root:
            self.error('root', 'No renderable root node')
            return None
        spec = {'v': self.catalog['version'], 'state': state, 'data': data, 'actions': actions, 'root': root}
        if isinstance(raw.get('title'), str):
            spec['title'] = raw['title'][:MAX_SHORT_STRING]
        brief = self.brief(raw.get('brief'))
        if brief:
            spec['brief'] = brief
        return spec

    def brief(self, value):
        """The optional briefing summary: plain values only, since the host renders it outside the view."""
        if value is None:
            return None
        if not isinstance(value, dict):
            self.warn('brief', 'Expected an object; brief ignored')
            return None
        plain = _Validator(self.policy, allow_bindings=False)
        brief = plain.fields(value, self.catalog['brief']['props'], 'brief')
        self.issues.extend({**issue, 'severity': 'warning'} for issue in plain.issues)
        items = [] if brief is INVALID else brief.get('items') or []
        if not items:
            return None
        return {**brief, 'items': items}


def _js_string(value: Any) -> str:
    """String() semantics for JSON scalars, so both validators normalise identically."""
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def validate_spec(raw: Any, policy: dict | None = None) -> tuple[dict | None, list[dict]]:
    """Validate and normalise a parsed spec. Returns (spec or None, issues)."""
    validator = _Validator(policy or default_policy())
    spec = validator.spec(raw)
    return spec, validator.issues


def validate_text(text: str, policy: dict | None = None) -> tuple[dict | None, list[dict]]:
    """Parse + validate the JSON body of one genui block; parse errors become issues."""
    policy = policy or default_policy()
    try:
        raw = parse_spec_text(text, policy['limits']['maxBytes'])
    except GenUIParseError as e:
        return None, [{'path': '', 'message': str(e), 'severity': 'error'}]
    return validate_spec(raw, policy)


def sanitize_bound(value: Any, prop: dict, policy: dict | None = None) -> Any:
    validator = _Validator(policy or default_policy(), allow_bindings=False)
    result = validator.prop(value, prop, '')
    return None if result is INVALID else result
