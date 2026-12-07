"""Deterministic scoring of one model response against a scenario.

Uses the production validator, projection and expression engine (backend/open_webui/genui),
so a response scores as "valid" exactly when the app would render it.

Metrics (all 0..1 unless noted):
  validity        share of genui blocks that parse and validate without errors
  renderable      share of blocks the renderer would show (possibly degraded)
  appropriateness right decision (view vs plain text) and a fitting component choice
  fact_recall     required facts present in the prose or the view
  grounded        share of numbers in the view traceable to the sources (tool output, user
                  message, scenario-approved derived values); the fabrication detector
  interaction     interactive references that resolve (actions, $expr variables, $tool data,
                  tool names) plus scenario interaction expectations
"""

from __future__ import annotations

import json
import math
import re
from typing import Any

from open_webui.genui.catalog import get_catalog
from open_webui.genui.expr import compile_expr, safe_evaluate, variables
from open_webui.genui.projection import resolve_pointer
from open_webui.genui.validator import extract_blocks, parse_spec_text, validate_text

# Props that configure layout or input ranges rather than carry data.
STRUCTURAL_PROPS = {'cols', 'span', 'level', 'maxRows', 'min', 'max', 'step', 'perView', 'maxLength', 'bind', 'id'}
NUMBER_RE = re.compile(r'(?<![\w.])-?\d{1,3}(?:,\d{3})+(?:\.\d+)?|(?<![\w.])-?\d+(?:\.\d+)?')
# Small integers are used structurally (counts, steps, months, list positions).
SMALL_INTS = set(range(0, 13))
PASS_THRESHOLDS = {'fact_recall': 0.8, 'grounded': 0.9, 'interaction': 1.0}


LOOSE_NUMBER_RE = re.compile(r'\d+(?:\.\d+)?')


def _unminus(text: str) -> str:
    return (text or '').replace('\u2212', '-').replace('\u2013', '-')


def numbers_in(text: str) -> list[float]:
    out = []
    for match in NUMBER_RE.findall(_unminus(text)):
        try:
            out.append(float(match.replace(',', '')))
        except ValueError:
            pass
    return out


def _source_numbers(scenario: dict) -> list[float]:
    texts = [m['content'] for m in scenario['messages'] if isinstance(m.get('content'), str)]
    tool = scenario.get('tool')
    if tool:
        output = tool['output']
        texts.append(output if isinstance(output, str) else json.dumps(output))
        texts.append(json.dumps(tool.get('arguments', {})))
    values = [n for text in texts for n in numbers_in(text)]
    # Sources are read loosely too: "2026-12-01T13:00" holds 13 and 00, "IR 452" holds 452.
    values += [float(m) for text in texts for m in LOOSE_NUMBER_RE.findall(_unminus(text).replace(',', ''))]
    values += [float(v) for v in scenario['expect'].get('derived', [])]
    return values


def grounded_number(value: float, sources: list[float]) -> bool:
    if value in SMALL_INTS:
        return True
    for source in sources:
        for candidate in (source, -source, source * 100, source / 100, source * 1e3, source / 1e3, source * 1e6, source / 1e6, source * 1e9, source / 1e9):
            tolerance = max(abs(candidate) * 0.005, 0.051)
            if abs(value - candidate) <= tolerance:
                return True
    return False


def _norm(text: str) -> str:
    text = re.sub(r'(?<=\d),(?=\d{3}\b)', '', _unminus(text))
    return text.lower()


def fact_present(fact: str, haystack: str) -> bool:
    for alternative in fact.split('|'):
        needle = _norm(alternative.strip())
        if not needle:
            continue
        if re.fullmatch(r'-?\d+(?:\.\d+)?', needle):
            target = float(needle)
            if any(abs(n - target) < 1e-9 for n in numbers_in(haystack)):
                return True
            # "1.10" written as 1.1
            if any(abs(n - target) < 1e-9 for n in numbers_in(haystack.replace(',', ''))):
                return True
        elif needle in haystack:
            return True
    return False


# -- spec walking ------------------------------------------------------------------------------


def walk_nodes(node: Any):
    """Yield every node, including tab panels."""
    if not isinstance(node, dict):
        return
    yield node
    for child in node.get('children') or []:
        yield from walk_nodes(child)
    if node.get('type') == 'tabs':
        for tab in node.get('tabs') or []:
            if isinstance(tab, dict):
                for child in tab.get('children') or []:
                    yield from walk_nodes(child)


def _collect(value: Any, prop: dict | None, key: str, out: dict):
    """Collect data numbers, bindings and expressions from one prop value."""
    if key in STRUCTURAL_PROPS:
        return
    if isinstance(value, dict):
        if '$expr' in value:
            out['exprs'].append(value['$expr'])
            return
        if '$tool' in value:
            out['tool_bindings'].append(value)
            return
        if '$state' in value or '$data' in value:
            out['bindings'].append(value)
            return
        fields = (prop or {}).get('fields') or {}
        for k, v in value.items():
            _collect(v, fields.get(k), k, out)
        return
    if isinstance(value, list):
        fields = (prop or {}).get('fields')
        for item in value:
            if fields and isinstance(item, dict):
                for k, v in item.items():
                    if k == 'children':
                        continue
                    _collect(v, fields.get(k), k, out)
            else:
                _collect(item, None, key, out)
        return
    if isinstance(value, bool) or value is None:
        return
    if isinstance(value, (int, float)):
        out['numbers'].append(float(value))
    elif isinstance(value, str):
        out['numbers'].extend(numbers_in(value))


def analyse_spec(spec: dict) -> dict:
    catalog = get_catalog()
    out = {'types': [], 'numbers': [], 'exprs': [], 'tool_bindings': [], 'bindings': [], 'binds': set(), 'events': [], 'props': set()}
    for node in walk_nodes(spec.get('root')):
        type_ = node.get('type')
        out['types'].append(type_)
        definition = catalog['components'].get(type_, {})
        props = definition.get('props', {})
        if isinstance(node.get('bind'), str):
            out['binds'].add(node['bind'])
        if isinstance(node.get('on'), dict):
            out['events'].extend(node['on'].values())
        when = node.get('when')
        if isinstance(when, dict) and '$expr' in when:
            out['exprs'].append(when['$expr'])
        input_node = definition.get('category') == 'input'
        for key, value in node.items():
            # Choices offered by inputs (rate options, terms) are UI, not claims about data.
            if input_node and key == 'options':
                continue
            if key in props and props[key]['type'] not in ('nodes', 'events'):
                out['props'].add(f'{type_}.{key}')
                if type_ == 'tabs' and key == 'tabs':
                    for tab in value or []:
                        _collect(tab.get('label') if isinstance(tab, dict) else None, None, 'label', out)
                    continue
                _collect(value, props[key], key, out)
    for value in (spec.get('state') or {}).values():
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            out['numbers'].append(float(value))
    for action in (spec.get('actions') or {}).values():
        for key in ('text', 'confirm'):
            if isinstance(action.get(key), str):
                out['numbers'].extend(numbers_in(action[key]))
    return out


def _tool_payload(scenario: dict):
    tool = scenario.get('tool')
    if not tool:
        return None
    output = tool['output']
    if isinstance(output, str):
        try:
            return json.loads(output)
        except ValueError:
            return None
    return output


# -- scoring -------------------------------------------------------------------------------------


def score_response(scenario: dict, content: str) -> dict:
    expect = scenario['expect']
    tool_name = (scenario.get('tool') or {}).get('name')
    blocks = extract_blocks(content)
    prose = content
    for start, end, _ in reversed(blocks):
        prose = prose[:start] + prose[end:]

    result: dict[str, Any] = {'blocks': len(blocks), 'issues': [], 'notes': []}
    specs, raws, strict_valid, renderable = [], [], 0, 0
    for _, _, body in blocks:
        try:
            raws.append(parse_spec_text(body, 10**6))
        except Exception:
            raws.append(None)
        spec, issues = validate_text(body)
        errors = [i for i in issues if i['severity'] == 'error']
        result['issues'].extend(f'{i["path"]}: {i["message"]}' for i in issues)
        if spec is not None:
            renderable += 1
            specs.append(spec)
            if not errors:
                strict_valid += 1

    result['validity'] = strict_valid / len(blocks) if blocks else None
    result['renderable'] = renderable / len(blocks) if blocks else None
    # A fence that never closes renders nothing and leaks text: count unclosed fences too.
    if content.count('```genui') > len(blocks):
        result['notes'].append('unclosed genui fence')
        result['validity'] = 0.0 if result['validity'] is None else result['validity'] * len(blocks) / content.count('```genui')

    analyses = [analyse_spec(spec) for spec in specs]
    types = [t for a in analyses for t in a['types']]
    result['components'] = sorted(set(types))
    result['nodes'] = len(types)

    # Appropriateness
    ui_used = bool(specs)
    wanted = expect['ui']
    decision = (wanted == 'required' and ui_used) or (wanted == 'forbidden' and not blocks) or wanted == 'optional'
    components_ok = True
    if ui_used and wanted != 'forbidden':
        any_of = set(expect.get('components_any') or [])
        all_of = set(expect.get('components_all') or [])
        components_ok = (not any_of or bool(any_of & set(types))) and all_of <= set(types)
    result['ui_used'] = ui_used
    result['decision_ok'] = decision
    result['appropriateness'] = 1.0 if decision and components_ok else 0.5 if decision else 0.0

    # Fact recall over prose + view (projection text and the raw spec JSON)
    # Values a view calculates ($expr with the initial state) count as shown.
    calculated = []
    for spec in specs:
        for source in analyse_spec(spec)['exprs']:
            value = safe_evaluate(source, spec.get('state') or {})
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                calculated.append(f'{value} {round(value)}')
    haystack = _norm(prose + '\n' + '\n'.join(json.dumps(s, ensure_ascii=False) for s in specs) + '\n' + ' '.join(calculated))
    facts = expect.get('facts') or []
    found = [f for f in facts if fact_present(f, haystack)]
    result['fact_recall'] = len(found) / len(facts) if facts else 1.0
    result['missing_facts'] = [f for f in facts if f not in found]

    # Grounding / fabrication
    sources = _source_numbers(scenario)
    numbers = [n for a in analyses for n in a['numbers']]
    ungrounded = [n for n in numbers if not grounded_number(n, sources)]
    result['numbers'] = len(numbers)
    result['ungrounded'] = ungrounded[:20]
    result['grounded'] = 1 - len(ungrounded) / len(numbers) if numbers else 1.0

    # Interaction reliability (static)
    problems: list[str] = []
    refs = 0
    payload = _tool_payload(scenario)
    for spec, raw, analysis in zip(specs, [r for r, b in zip(raws, blocks)], analyses):
        state_keys = set((spec.get('state') or {}).keys())
        declared = set((spec.get('actions') or {}).keys())
        raw_actions = set(((raw or {}).get('actions') or {}).keys()) if isinstance(raw, dict) else set()
        for name in raw_actions - declared:
            problems.append(f'action "{name}" was rejected by the validator')
        for event in analysis['events']:
            refs += 1
            if event not in declared:
                problems.append(f'event references unknown action "{event}"')
        for source in analysis['exprs']:
            refs += 1
            try:
                missing = variables(compile_expr(source)) - state_keys
            except Exception:
                problems.append(f'invalid $expr "{source}"')
                continue
            if missing:
                problems.append(f'$expr "{source}" reads undefined state {sorted(missing)}')
        for binding in analysis['tool_bindings']:
            refs += 1
            name = binding.get('$tool')
            if tool_name is None or not (name == tool_name or str(tool_name).endswith(f'_{name}') or str(name).endswith(tool_name)):
                problems.append(f'$tool "{name}" is not a tool from this response')
            elif payload is None:
                problems.append(f'$tool "{name}" binds into a non-JSON result')
            elif resolve_pointer(payload, binding.get('path')) is None:
                problems.append(f'$tool path {binding.get("path")} does not resolve')
        for action in (spec.get('actions') or {}).values():
            if action.get('type') == 'tool':
                refs += 1
                if action.get('tool') != tool_name:
                    problems.append(f'tool action names unavailable tool "{action.get("tool")}"')

    interactions = expect.get('interactions') or {}
    all_exprs = [s for a in analyses for s in a['exprs']]
    all_binds = set().union(*[a['binds'] for a in analyses]) if analyses else set()
    if interactions.get('expr'):
        refs += 1
        live = any(variables(compile_expr(s)) & all_binds for s in all_exprs if _compiles(s))
        if not live:
            problems.append('expected a calculation ($expr) driven by an input')
    action_types = {a.get('type') for spec in specs for a in (spec.get('actions') or {}).values()}
    preferred = interactions.get('preferred_actions')
    if preferred:
        result['offered_actions'] = sorted(action_types & set(preferred))
    preferred_props = interactions.get('preferred_props')
    if preferred_props:
        used = {p.split('.', 1)[1] for a in analyses for p in a['props']}
        result['used_preferred_props'] = sorted(set(preferred_props) & used)
    result['interaction_problems'] = problems
    result['interaction'] = 1 - len(problems) / refs if refs else 1.0

    # Scenario checks (calculated values with the initial state)
    checks = []
    for check in expect.get('checks') or []:
        if check['type'] == 'expr_value':
            targets = check.get('near_any') or [check['near']]
            values = []
            for spec in specs:
                for source in analyse_spec(spec)['exprs']:
                    value = safe_evaluate(source, spec.get('state') or {})
                    if isinstance(value, list):
                        values.extend(v for v in value if isinstance(v, (int, float)))
                    elif isinstance(value, (int, float)) and not isinstance(value, bool):
                        values.append(value)
            ok = any(abs(v - t) <= abs(t) * check['rel'] for v in values for t in targets)
            checks.append({'type': 'expr_value', 'ok': ok, 'targets': targets, 'closest': _closest(values, targets)})
    result['checks'] = checks

    result['pass'] = bool(
        result['decision_ok']
        and result['appropriateness'] == 1.0
        and (not blocks or (result['validity'] == 1.0))
        and result['fact_recall'] >= PASS_THRESHOLDS['fact_recall']
        and result['grounded'] >= PASS_THRESHOLDS['grounded']
        and result['interaction'] >= PASS_THRESHOLDS['interaction']
        and all(c['ok'] for c in checks)
    )
    return result


def _compiles(source: str) -> bool:
    try:
        compile_expr(source)
        return True
    except Exception:
        return False


def _closest(values: list[float], targets: list[float]):
    if not values:
        return None
    return min(values, key=lambda v: min(abs(v - t) for t in targets))


def output_items(scenario: dict, content: str) -> list[dict]:
    """Open WebUI Responses-style output for the renderer ($tool bindings read these)."""
    items: list[dict] = []
    tool = scenario.get('tool')
    if tool:
        output = tool['output']
        items += [
            {'type': 'function_call', 'call_id': 'call_eval', 'name': tool['name'], 'arguments': json.dumps(tool.get('arguments', {}))},
            {
                'type': 'function_call_output',
                'call_id': 'call_eval',
                'output': [{'type': 'input_text', 'text': output if isinstance(output, str) else json.dumps(output)}],
            },
        ]
    items.append({'type': 'message', 'role': 'assistant', 'content': [{'type': 'output_text', 'text': content}]})
    return items


def is_finite(value) -> bool:
    return isinstance(value, (int, float)) and math.isfinite(value)
