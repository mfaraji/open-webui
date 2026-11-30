"""Offline regression tests over the reference conversations (no model calls).

Each references/<scenario>.json holds one vetted model response. These tests re-score them with
the current validator, catalog and scorer, so a protocol or validator change that would break
real model output fails here. The browser half runs in tests/genui-e2e/eval.e2e.ts with
GENUI_EVAL_INPUT pointing at this references directory.

  docker run --rm -e WEBUI_SECRET_KEY=test -e DATA_DIR=/tmp/data \\
    -v $PWD/backend/open_webui:/app/backend/open_webui:ro -v $PWD/tests/genui-eval:/eval:ro \\
    -w /eval --entrypoint sh ashpazi/open-webui:source -c "pip install -q pytest; python -m pytest -q -p no:cacheprovider"
"""

import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
for candidate in (Path('/app/backend'), *(parent / 'backend' for parent in HERE.parents)):
    if (candidate / 'open_webui' / 'genui').is_dir():
        sys.path.insert(0, str(candidate))
        break
sys.path.insert(0, str(HERE))

from genui_eval.score import score_response  # noqa: E402

SCENARIOS = {p.stem: json.loads(p.read_text()) for p in sorted((HERE / 'scenarios').glob('*.json'))}
REFERENCES = sorted((HERE / 'references').glob('*.json'))


def test_every_scenario_has_a_reference():
    missing = set(SCENARIOS) - {p.stem for p in REFERENCES}
    assert not missing, f'scenarios without a reference conversation: {sorted(missing)}'


@pytest.mark.parametrize('path', REFERENCES, ids=lambda p: p.stem)
def test_reference_still_passes(path):
    reference = json.loads(path.read_text())
    scenario = SCENARIOS[reference['scenario']]
    score = score_response(scenario, reference['content'])
    detail = {k: score[k] for k in ('issues', 'missing_facts', 'ungrounded', 'interaction_problems', 'checks')}
    assert score['pass'], detail
    if scenario['expect']['ui'] == 'required':
        assert score['validity'] == 1.0, detail


@pytest.mark.parametrize('scenario_id', sorted(SCENARIOS))
def test_scenarios_are_well_formed(scenario_id):
    scenario = SCENARIOS[scenario_id]
    assert scenario['id'] == scenario_id
    assert scenario['expect']['ui'] in ('required', 'forbidden', 'optional')
    if scenario.get('tool'):
        assert {'name', 'description', 'parameters', 'output'} <= set(scenario['tool'])


def test_scorer_rejects_fabrication_and_wrong_decisions():
    weather = SCENARIOS['01-weather-text']
    fabricated = (
        'Here is the forecast.\n\n```genui\n'
        + json.dumps({'v': 1, 'root': {'type': 'card', 'title': 'Tabriz', 'children': [
            {'type': 'metric', 'label': 'Now', 'value': 31, 'unit': '°C'},
            {'type': 'metric', 'label': 'Humidity', 'value': 44, 'format': 'percent'},
            {'type': 'chart', 'kind': 'line', 'labels': ['Mon', 'Tue'], 'series': [{'data': [27, 29]}]}]}})
        + '\n```'
    )
    score = score_response(weather, fabricated)
    assert not score['pass'] and score['grounded'] < 0.9
    chatty = score_response(SCENARIOS['10a-text-greeting'], 'Thanks!\n\n```genui\n{"v":1,"root":{"type":"text","value":"You are welcome"}}\n```')
    assert not chatty['decision_ok'] and not chatty['pass']
