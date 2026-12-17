"""Generative UI backend: catalog, validator, projection, instructions, inlet/outlet helpers.

Runs inside the app image and also standalone (the genui pure modules need only pydantic):
missing app modules are stubbed the way test_mcp_app_auto_approve.py does.
"""

import asyncio
import importlib
import json
import sys
import types
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

try:  # the real package __init__ needs typer/uvicorn; stub it outside the app image
    importlib.import_module('open_webui')
except Exception:
    package = types.ModuleType('open_webui')
    package.__path__ = [str(BACKEND / 'open_webui')]
    sys.modules['open_webui'] = package

try:
    from open_webui.utils.misc import add_or_update_system_message  # noqa: F401
except BaseException:  # env.py exits without WEBUI_SECRET_KEY; the stub is enough here
    utils = types.ModuleType('open_webui.utils')
    utils.__path__ = [str(BACKEND / 'open_webui' / 'utils')]
    misc = types.ModuleType('open_webui.utils.misc')

    def add_or_update_system_message(content, messages, append=False):
        if messages and messages[0].get('role') == 'system':
            messages[0]['content'] = f'{messages[0]["content"]}\n{content}' if append else content
        else:
            messages.insert(0, {'role': 'system', 'content': content})
        return messages

    misc.add_or_update_system_message = add_or_update_system_message
    sys.modules.setdefault('open_webui.utils', utils)
    sys.modules['open_webui.utils.misc'] = misc

from open_webui.genui import hooks  # noqa: E402
from open_webui.genui.catalog import get_catalog  # noqa: E402
from open_webui.genui.projection import project_spec  # noqa: E402
from open_webui.genui.prompt import EXAMPLE, build_instructions  # noqa: E402
from open_webui.genui.settings import GenUISettings, client_policy  # noqa: E402
from open_webui.genui.validator import (  # noqa: E402
    GenUIParseError,
    default_policy,
    extract_blocks,
    parse_spec_text,
    sanitize_bound,
    validate_spec,
    validate_text,
)

WEATHER = {
    'v': 1,
    'title': 'Tehran weather',
    'state': {'view': 'hourly', 'city': 'Tehran'},
    'data': {'hours': ['09', '12', '15'], 'temps': [12, 17, 19]},
    'actions': {
        'week': {'type': 'prompt', 'text': 'Show the 7-day forecast for {{city}}'},
        'open': {'type': 'link', 'url': 'https://example.com/forecast'},
        'show_week': {'type': 'setState', 'key': 'view', 'value': 'week'},
    },
    'root': {
        'type': 'card',
        'title': '{{city}}',
        'icon': 'cloud-sun',
        'children': [
            {
                'type': 'grid',
                'cols': {'base': 1, 'md': 3},
                'children': [
                    {'type': 'metric', 'label': 'Now', 'value': 18, 'unit': '°C', 'trend': 'up', 'delta': '+3'},
                    {'type': 'metric', 'label': 'Humidity', 'value': 40, 'format': 'percent'},
                ],
            },
            {
                'type': 'chart',
                'kind': 'line',
                'labels': {'$data': '/hours'},
                'series': [{'name': 'Temp', 'data': {'$data': '/temps'}}],
                'when': {'$state': 'view', 'eq': 'hourly'},
            },
            {
                'type': 'table',
                'columns': [{'label': 'Day'}, {'label': 'Rain'}],
                'rows': [['Mon', True], ['Tue', False]],
            },
            {'type': 'button', 'label': 'Week', 'on': {'click': 'week'}},
        ],
    },
}


def errors(issues):
    return [i for i in issues if i['severity'] == 'error']


# -- catalog -----------------------------------------------------------------------------------


def test_catalog_loads_and_is_consistent():
    catalog = get_catalog()
    assert catalog['version'] == 1 and catalog['fence'] == 'genui'
    assert {'card', 'chart', 'table', 'form', 'segmented', 'carousel', 'calendar', 'gauge'} <= set(catalog['components'])
    for name, definition in catalog['components'].items():
        assert definition['category'] in ('layout', 'data', 'content', 'input'), name
        for prop in definition['props'].values():
            assert 'type' in prop
    assert set(catalog['actions']) == {'prompt', 'tool', 'setState', 'reset', 'link', 'copy'}


# -- validator ---------------------------------------------------------------------------------


def test_valid_dashboard():
    spec, issues = validate_spec(WEATHER)
    assert spec is not None, issues
    assert not errors(issues), issues
    assert spec['root']['children'][1]['labels'] == {'$data': '/hours'}
    assert spec['root']['children'][3]['on'] == {'click': 'week'}
    assert set(spec['actions']) == {'week', 'open', 'show_week'}


def test_prompt_example_is_valid():
    spec, issues = validate_spec(EXAMPLE)
    assert spec is not None and not errors(issues), issues


def test_unknown_component_degrades_to_children_or_text():
    spec, issues = validate_spec(
        {
            'v': 1,
            'root': {
                'type': 'stack',
                'children': [
                    {'type': 'weather_widget', 'children': [{'type': 'text', 'value': 'kept'}]},
                    {'type': 'mystery', 'label': 'as text'},
                    {'type': 'mystery2'},
                ],
            },
        }
    )
    children = spec['root']['children']
    assert children[0] == {'type': 'stack', 'children': [{'type': 'text', 'value': 'kept'}]}
    assert children[1] == {'type': 'text', 'value': 'as text'}
    assert len(children) == 2
    assert any('Unknown component' in i['message'] for i in issues)


def test_missing_required_prop_degrades():
    spec, issues = validate_spec({'v': 1, 'root': {'type': 'metric', 'label': 'only label'}})
    assert spec['root'] == {'type': 'text', 'value': 'only label'}
    assert any('Required prop "value"' in i['message'] for i in issues)


def test_version_checks():
    assert validate_spec({'root': {'type': 'text', 'value': 'x'}})[0] is None
    assert validate_spec({'v': 2, 'root': {'type': 'text', 'value': 'x'}})[0] is None
    assert validate_spec({'v': True, 'root': {'type': 'text', 'value': 'x'}})[0] is None
    assert validate_spec([1, 2])[0] is None


def test_lenient_envelope_root():
    spec, _ = validate_spec({'v': 1, 'type': 'text', 'value': 'inline root'})
    assert spec['root'] == {'type': 'text', 'value': 'inline root'}


def test_forbidden_keys_rejected_on_parse():
    for key in ('__proto__', 'constructor', 'prototype'):
        try:
            parse_spec_text(json.dumps({'v': 1, 'root': {'type': 'text', 'value': 'x', key: {}}}), 65536)
        except GenUIParseError as e:
            assert key in str(e)
        else:
            raise AssertionError(f'{key} accepted')


def test_parse_limits_and_invalid_json():
    try:
        parse_spec_text('{"v":1,' + '"x":"' + 'a' * 70000 + '"}', 65536)
        raise AssertionError('oversized accepted')
    except GenUIParseError as e:
        assert 'exceeds' in str(e)
    spec, issues = validate_text('{"v":1, "root": {', default_policy())
    assert spec is None and 'Invalid JSON' in issues[0]['message']
    spec, issues = validate_text('{"v":1,"root":{"type":"metric","label":"x","value":NaN}}', default_policy())
    assert spec is None


def test_depth_and_node_limits():
    deep = {'type': 'text', 'value': 'leaf'}
    for _ in range(20):
        deep = {'type': 'stack', 'children': [deep]}
    spec, issues = validate_spec({'v': 1, 'root': deep})
    assert any('Nesting deeper' in i['message'] for i in issues)

    many = {'v': 1, 'root': {'type': 'stack', 'children': [{'type': 'text', 'value': str(i)} for i in range(400)]}}
    spec, issues = validate_spec(many)
    assert len(spec['root']['children']) == get_catalog()['limits']['maxNodes'] - 1
    assert any('More than' in i['message'] for i in issues)


def test_urls_https_only():
    def link(url):
        return validate_spec({'v': 1, 'root': {'type': 'link', 'text': 'x', 'url': url}})[0]['root']

    assert link('https://example.com/a')['type'] == 'link'
    for bad in (
        'javascript:alert(1)',
        'http://example.com',
        'data:text/html,<script>alert(1)</script>',
        'https://user:pw@example.com',
        '//example.com',
        'https://exa mple.com',
    ):
        assert link(bad) == {'type': 'text', 'value': 'x'}, bad

    image = {'type': 'image', 'src': 'data:image/svg+xml;base64,PHN2Zz4=', 'alt': 'x'}
    assert validate_spec({'v': 1, 'root': image})[0] is None  # svg data URI rejected; nothing left to show
    image['src'] = 'data:image/png;base64,iVBORw0KGgo='
    assert validate_spec({'v': 1, 'root': image})[0]['root']['type'] == 'image'


def test_bindings_validated():
    ok = validate_spec(
        {'v': 1, 'root': {'type': 'metric', 'label': 'x', 'value': {'$tool': 'get_weather', 'path': '/now/temp'}}}
    )[0]
    assert ok['root']['value'] == {'$tool': 'get_weather', 'path': '/now/temp'}
    bad, issues = validate_spec({'v': 1, 'root': {'type': 'metric', 'label': 'x', 'value': {'$state': 'bad key'}}})
    assert bad['root']['type'] == 'text'
    # URLs are never bindable (a binding could smuggle an unchecked URL)
    spec, _ = validate_spec({'v': 1, 'root': {'type': 'link', 'text': 't', 'url': {'$state': 'u'}}})
    assert spec['root']['type'] == 'text'
    # Bound values are sanitised again and may not carry further bindings
    assert sanitize_bound({'$state': 'x'}, {'type': 'text'}) is None
    assert sanitize_bound([1, '2', 'x'], {'type': 'values'}) == [1, 2, None]


def test_events_require_registered_actions():
    spec, issues = validate_spec(
        {'v': 1, 'root': {'type': 'button', 'label': 'Go', 'on': {'click': 'missing', 'hover': 'x'}}}
    )
    assert spec['root']['on'] == {}
    assert any('Unknown or disallowed action' in i['message'] for i in issues)


def test_policy_disables_components_and_actions():
    policy = default_policy()
    policy['components'] = ['stack', 'text']
    policy['actions'] = {'prompt': 'off', 'link': 'off', 'copy': False, 'forms': False}
    spec, issues = validate_spec(WEATHER, policy)
    assert spec['actions'] == {'show_week': {'type': 'setState', 'key': 'view', 'value': 'week'}}
    types_ = json.dumps(spec['root'])
    assert '"chart"' not in types_ and '"card"' not in types_
    assert any('disabled' in i['message'] for i in issues)


def test_extract_blocks():
    text = 'Lead.\n\n```genui\n{"v":1}\n```\n\nMore\n~~~~genui\n{"v":1,"x":2}\n~~~~\n```python\nx\n```\n'
    blocks = extract_blocks(text)
    assert [b[2].strip() for b in blocks] == ['{"v":1}', '{"v":1,"x":2}']
    assert text[blocks[0][0] : blocks[0][1]].startswith('```genui')
    unclosed = extract_blocks('x\n```genui\n{"v":1')
    assert unclosed and unclosed[0][2] == '{"v":1'


# -- projection --------------------------------------------------------------------------------


def test_projection():
    spec, _ = validate_spec(WEATHER)
    text = project_spec(spec)
    assert '**Tehran weather**' in text
    assert '**Tehran**' in text  # {{city}} template
    assert '- Now: 18 °C (+3)' in text
    assert '09: 12, 12: 17, 15: 19' in text  # $data bindings resolved
    assert '| Day | Rain |' in text and '| Mon | ✓ |' in text
    spec['state']['view'] = 'week'
    assert '09: 12' not in project_spec(spec)  # when condition


def test_projection_expr_reads_data_keys():
    spec, _ = validate_spec(
        {
            'v': 1,
            'state': {'unit': 1},
            'data': {'c': [1, 2], 'f': [34, 36]},
            'root': {
                'type': 'chart',
                'kind': 'line',
                'labels': ['a', 'b'],
                'series': [{'name': 'T', 'data': {'$expr': 'unit == 1 ? f : c'}}],
            },
        }
    )
    assert '34' in project_spec(spec)


def test_projection_unresolved_tool_binding():
    spec, _ = validate_spec(
        {'v': 1, 'root': {'type': 'metric', 'label': 'Temp', 'value': {'$tool': 'weather', 'path': '/t'}}}
    )
    assert project_spec(spec) == '- Temp: …'


# -- settings & instructions -------------------------------------------------------------------


def test_settings_normalisation_and_policy():
    settings = GenUISettings.model_validate(
        {
            'components': ['card', 'nope', 'card', 'metric'],
            'limits': {'maxNodes': 10, 'maxRows': 99999, 'bogus': 3, 'maxDepth': 'x'},
            'actions': {'prompt': 'fill_or_send', 'copy': False},
            'resources': {'images': 'allowlist', 'domains': ' Example.com ,https://cdn.example.org/x'},
            'default_models': 'a, b,a',
        }
    )
    assert settings.components == ['card', 'metric']
    assert settings.limits == {'maxNodes': 10, 'maxRows': get_catalog()['limits']['maxRows']}
    policy = client_policy(settings)
    assert policy['limits']['maxNodes'] == 10 and policy['limits']['maxDepth'] == 12
    assert policy['actions'] == {'prompt': 'fill_or_send', 'link': 'confirm', 'copy': False, 'forms': True, 'tools': True}
    assert policy['resources'] == {'images': 'allowlist', 'domains': ['example.com', 'cdn.example.org']}
    assert settings.default_models == ['a', 'b']
    assert GenUISettings.model_validate(settings.dump()) == settings


def test_instructions_follow_settings():
    full = build_instructions(GenUISettings())
    assert '```genui' in full and 'chart(' in full and 'calendar(' in full
    # rough token budget for the full catalog (~2,150 o200k tokens; +160 for the news-briefing guidance; +90 for
    # the troubleshooting causes/questions guidance)
    assert len(full) / 4 < 2300, len(full)

    limited = build_instructions(
        GenUISettings(components=['card', 'text', 'metric'], mode='on_request', actions={'prompt': 'off'})
    )
    assert 'chart(' not in limited and 'metric(' in limited
    assert 'ONLY when the user explicitly asks' in limited
    assert '- prompt(' not in limited
    assert '"actions"' not in limited.split('Example:')[1]


def test_instructions_mention_app_servers():
    text = build_instructions(GenUISettings(app_servers=['google-workspace', 'telegram-mcp']))
    assert 'google-workspace, telegram-mcp' in text


# -- hooks -------------------------------------------------------------------------------------


def run(coro):
    return asyncio.run(coro)


def _patch_settings(monkeypatch, settings):
    async def fake(force=False):
        return settings

    monkeypatch.setattr(hooks, 'get_settings', fake)


def test_inlet_injects_instructions_and_compacts_history(monkeypatch):
    _patch_settings(monkeypatch, GenUISettings())
    block = '```genui\n' + json.dumps(WEATHER) + '\n```'
    body = {
        'model': 'gemini',
        'messages': [
            {'role': 'system', 'content': 'You are Dana.'},
            {'role': 'user', 'content': 'weather?'},
            {'role': 'assistant', 'content': f'Here it is.\n\n{block}\n\nEnjoy.'},
            {'role': 'assistant', 'content': [{'type': 'text', 'text': '```genui\n{broken\n```'}]},
            {'role': 'user', 'content': 'and tomorrow? ```genui not touched```'},
        ],
    }
    out = run(hooks.GenUIFilter().inlet(body, __model__={'id': 'gemini'}))
    system = out['messages'][0]['content']
    assert system.startswith('You are Dana.') and '## Interactive UI (genui)' in system
    compacted = out['messages'][2]['content']
    assert '```genui' not in compacted and compacted.startswith('Here it is.')
    assert '[Interactive view shown to the user: **Tehran weather**' in compacted and compacted.endswith('Enjoy.')
    assert out['messages'][3]['content'][0]['text'] == '[Interactive view]'
    assert out['messages'][4]['content'] == 'and tomorrow? ```genui not touched```'


def test_inlet_disabled_and_delegate(monkeypatch):
    _patch_settings(monkeypatch, GenUISettings(enabled=False))
    body = {'messages': [{'role': 'user', 'content': 'hi'}]}
    assert run(hooks.GenUIFilter().inlet(body)) == {'messages': [{'role': 'user', 'content': 'hi'}]}

    _patch_settings(
        monkeypatch,
        GenUISettings(presentation={'enabled': True, 'model_id': 'p', 'mode': 'delegate', 'delegate_models': ['weak']}),
    )
    body = {'messages': [{'role': 'user', 'content': 'hi'}]}
    out = run(hooks.GenUIFilter().inlet(body, __model__={'id': 'weak'}))
    assert out['messages'] == [{'role': 'user', 'content': 'hi'}]


def test_outlet_noop_by_default(monkeypatch):
    _patch_settings(monkeypatch, GenUISettings())
    body = {'messages': [{'id': 'm', 'role': 'assistant', 'content': '```genui\n{bad\n```'}], 'id': 'm'}
    assert run(hooks.GenUIFilter().outlet(body, __request__=object())) == body


def test_outlet_repair_updates_output_items(monkeypatch):
    _patch_settings(monkeypatch, GenUISettings(presentation={'enabled': True, 'model_id': 'p', 'mode': 'repair'}))
    calls = []

    async def fake_complete(self, settings, request, user, system, prompt):
        calls.append(prompt)
        return '```genui\n{"v":1,"root":{"type":"text","value":"fixed"}}\n```'

    monkeypatch.setattr(hooks.GenUIFilter, '_complete', fake_complete)
    text = 'Lead\n\n```genui\n{"v":1,"root":{"type":"text"}}\n```'
    message = {
        'id': 'm',
        'role': 'assistant',
        'content': text,
        'output': [{'type': 'message', 'role': 'assistant', 'content': [{'type': 'output_text', 'text': text}]}],
    }
    body = {'id': 'm', 'model': 'x', 'messages': [{'role': 'user', 'content': 'q'}, message]}
    run(hooks.GenUIFilter().outlet(body, __request__=object(), __user__={'id': 'u'}))
    assert len(calls) == 1 and 'Errors:' in calls[0]
    new_text = message['output'][0]['content'][0]['text']
    assert '"fixed"' in new_text and new_text.startswith('Lead')
    assert message['content'] == new_text


def test_outlet_delegate_appends_block(monkeypatch):
    _patch_settings(
        monkeypatch,
        GenUISettings(presentation={'enabled': True, 'model_id': 'p', 'mode': 'delegate', 'delegate_models': ['weak']}),
    )

    async def fake_complete(self, settings, request, user, system, prompt):
        return '{"v":1,"root":{"type":"metric","label":"Now","value":18}}'

    monkeypatch.setattr(hooks.GenUIFilter, '_complete', fake_complete)
    message = {
        'id': 'm',
        'role': 'assistant',
        'content': 'It is 18 degrees.',
        'output': [
            {'type': 'message', 'role': 'assistant', 'content': [{'type': 'output_text', 'text': 'It is 18 degrees.'}]}
        ],
    }
    body = {'id': 'm', 'model': 'weak', 'messages': [{'role': 'user', 'content': 'temp?'}, message]}
    run(hooks.GenUIFilter().outlet(body, __request__=object(), __user__={'id': 'u'}))
    assert len(message['output']) == 2
    assert message['content'].startswith('It is 18 degrees.') and '```genui' in message['content']

    # NONE reply leaves the message untouched
    async def none_complete(self, *args):
        return 'NONE'

    monkeypatch.setattr(hooks.GenUIFilter, '_complete', none_complete)
    plain = {'id': 'n', 'role': 'assistant', 'content': 'ok'}
    run(hooks.GenUIFilter().outlet({'id': 'n', 'model': 'weak', 'messages': [plain]}, __request__=object()))
    assert plain == {'id': 'n', 'role': 'assistant', 'content': 'ok'}


def test_block_from_reply():
    assert hooks.block_from_reply('NONE') is None
    assert hooks.block_from_reply('```genui\n{"v":1}\n```') == '{"v":1}'
    assert hooks.block_from_reply('```json\n{"v":1}\n```') == '{"v":1}'
    assert hooks.block_from_reply('{"v":1}') == '{"v":1}'
    assert hooks.block_from_reply('sorry') is None


def test_background_task_strip_regex_matches_middleware():
    """The middleware strips genui blocks before title/tag/follow-up generation."""
    import re

    source = (BACKEND / 'open_webui' / 'utils' / 'middleware.py').read_text()
    assert 'Generative UI: drop ```genui view specs' in source
    pattern = r'(?m)^ {0,3}(`{3,}|~{3,})[ \t]*genui\b[\s\S]*?(?:^ {0,3}\1[`~]*[ \t]*$|\Z)'
    text = 'Lead.\n```genui\n{"v":1}\n```\nTail ```python\nx\n```'
    assert re.sub(pattern, '', text, flags=re.I).strip() == 'Lead.\n\nTail ```python\nx\n```'


# -- calculations ($expr) and tool requests -------------------------------------------------

from open_webui.genui.expr import ExprError, compile_expr, evaluate, safe_evaluate  # noqa: E402

EXPR_CASES = json.loads((Path(__file__).parent / 'genui_expr_cases.json').read_text())


def test_expr_matches_shared_vectors():
    for source, expected in EXPR_CASES['valid']:
        assert evaluate(compile_expr(source), EXPR_CASES['state']) == expected, source


def test_expr_rejects_shared_invalid_vectors():
    for source in EXPR_CASES['invalid']:
        try:
            compile_expr(source)
        except ExprError:
            continue
        raise AssertionError(f'accepted {source!r}')


def test_expr_bounds():
    assert len(safe_evaluate('range(1000000)', {})) == 2000
    assert safe_evaluate('+'.join(['a'] * 150), {'a': 1}) is None
    assert safe_evaluate('__class__', {}) is None


def test_expr_in_specs_validates_and_projects():
    spec = {
        'v': 1,
        'state': {'amount': 100},
        'root': {
            'type': 'stack',
            'children': [
                {'type': 'metric', 'label': 'Total', 'value': {'$expr': 'amount * 1.2'}, 'when': {'$expr': 'amount > 50'}},
                {'type': 'metric', 'label': 'Bad', 'value': {'$expr': 'alert(1)'}},
                {'type': 'text', 'value': 'kept'},
            ],
        },
    }
    validated, issues = validate_spec(spec)
    assert validated
    assert any('Invalid $expr' in issue['message'] for issue in issues)
    text = project_spec(validated)
    assert 'Total: 120' in text and 'kept' in text


def test_tool_actions_validate_and_follow_policy():
    spec = {
        'v': 1,
        'actions': {
            'refresh': {'type': 'tool', 'tool': 'get_forecast', 'args': {'city': '{{city}}'}, 'text': 'Refresh'},
            'bad_name': {'type': 'tool', 'tool': 'rm -rf', 'text': 'x'},
            'big': {'type': 'tool', 'tool': 'ok', 'text': 'x', 'args': {'blob': 'x' * 5000}},
        },
        'root': {'type': 'button', 'label': 'Refresh', 'on': {'click': 'refresh'}},
    }
    validated, _ = validate_spec(spec)
    assert list(validated['actions']) == ['refresh']
    policy = default_policy()
    policy['actions'] = {**policy['actions'], 'tools': False}
    assert validate_spec(spec, policy)[0]['actions'] == {}
    assert client_policy(GenUISettings())['actions']['tools'] is True


def test_lenient_recovery_of_common_model_slips():
    good = {'v': 1, 'root': {'type': 'stack', 'children': [{'type': 'text', 'value': 'a'}]}}
    assert parse_spec_text('{"v":1,"root":{"type":"stack","children":[{"type":"text","value":"a"}]}]}', 65536) == good
    assert parse_spec_text('{"v":1,"root":{"type":"stack","children":[{"type":"text","value":"a"}]}', 65536) == good
    try:
        parse_spec_text('{"v":1,"root":{"type":"text","value":"unterminated', 65536)
    except GenUIParseError:
        pass
    else:
        raise AssertionError('unterminated string accepted')
    spec, issues = validate_spec(
        {'v': 1, 'root': {'type': ' table', 'columns': [{'label': 'A', 'align': 'right'}, {'label': 'B', 'align': 'left'}], 'rows': [[1, 2]]}}
    )
    assert not [i for i in issues if i['severity'] == 'error']
    assert spec['root']['type'] == 'table'
    assert [c['align'] for c in spec['root']['columns']] == ['end', 'start']


def test_brief_is_validated_and_kept():
    raw = {
        'v': 1,
        'title': 'Iran and the Middle East at a glance',
        'brief': {
            'updated': '16 Dec 2026',
            'items': [
                {'headline': 'UN peacekeepers killed', 'why': 'Raises the risk on the Golan front.', 'source': 'https://example.org/a'},
                {'headline': 'no why'},
                {'headline': 'bad source', 'why': 'w', 'source': 'http://example.org/a'},
            ]
            + [{'headline': f'h{i}', 'why': 'w'} for i in range(5)],
        },
        'root': {'type': 'text', 'value': 'details'},
    }
    spec, issues = validate_spec(raw)
    assert spec is not None
    items = spec['brief']['items']
    assert len(items) == 4  # first 5 considered; the one without "why" is dropped
    assert items[0]['source'] == 'https://example.org/a'
    assert 'source' not in items[2]  # http is not a safe source
    assert all(issue['severity'] == 'warning' for issue in issues)


def test_invalid_brief_never_breaks_the_view():
    spec, _ = validate_spec({'v': 1, 'brief': 'oops', 'root': {'type': 'text', 'value': 'x'}})
    assert spec is not None and 'brief' not in spec
    spec, _ = validate_spec({'v': 1, 'brief': {'items': []}, 'root': {'type': 'text', 'value': 'x'}})
    assert spec is not None and 'brief' not in spec


def test_instructions_describe_briefings():
    text = build_instructions(GenUISettings())
    assert '"brief"' in text and '(≤5' in text and 'source' in text


# -- troubleshooting: ranked causes and follow-up questions -----------------------------------

CAR = {
    'v': 1,
    'root': {
        'type': 'stack',
        'children': [
            {
                'type': 'causes',
                'items': [
                    {
                        'title': 'میل موج‌گیر',
                        'detail': 'روی دست‌انداز تق‌تق می‌کند.',
                        'sign': 'با فرمان تغییر نمی‌کند.',
                        'image': 'https://img.example.com/a.jpg',
                    },
                    {'title': 'سیبک', 'detail': 'لقی', 'image': 'http://img.example.com/b.jpg'},
                    {'title': 'no detail'},
                ],
            },
            {
                'type': 'questions',
                'items': [
                    {'id': 'car', 'label': 'خودرو، مدل و سال؟', 'kind': 'text'},
                    {'id': 'side', 'label': 'کدام سمت؟', 'kind': 'choice', 'options': ['چپ', 'راست', 'مطمئن نیستم']},
                ],
            },
        ],
    },
}


def test_causes_and_questions_validate_and_project():
    spec, _ = validate_spec(CAR)
    causes, questions = spec['root']['children']
    assert [item['title'] for item in causes['items']] == ['میل موج‌گیر', 'سیبک']
    assert 'image' not in causes['items'][1]  # http is not a safe image
    assert questions['items'][1]['options'][2] == {'label': 'مطمئن نیستم', 'value': 'مطمئن نیستم'}

    text = project_spec(spec)
    assert '1. **میل موج‌گیر** — روی دست‌انداز تق‌تق می‌کند.' in text
    assert '- کدام سمت؟ (چپ / راست / مطمئن نیستم)' in text

    no_forms, _ = validate_spec(CAR, {**default_policy(), 'actions': {**default_policy()['actions'], 'forms': False}})
    assert [child['type'] for child in no_forms['root']['children']] == ['causes']


def test_instructions_describe_troubleshooting_blocks():
    full = build_instructions(GenUISettings())
    assert 'causes(' in full and 'questions(' in full and 'diagnosing a problem' in full
    no_forms = build_instructions(GenUISettings(actions={'forms': False}))
    assert 'questions(' not in no_forms and "when the user's answers would change" not in no_forms
