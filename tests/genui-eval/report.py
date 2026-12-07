"""Merge model scores (run.py) and browser measurements (eval.e2e.ts) into a report.

  python3 tests/genui-eval/report.py <run-id> [--render DIR] [--markdown OUT.md]

Standard library only. Writes results/<run-id>/summary.json and report.md.
"""

from __future__ import annotations

import argparse
import json
import statistics
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent


def mean(values):
    values = [v for v in values if v is not None]
    return statistics.fmean(values) if values else None


def median(values):
    values = [v for v in values if v is not None]
    return statistics.median(values) if values else None


def pct(value):
    return '—' if value is None else f'{value * 100:.0f}%'


def num(value, digits=0, suffix=''):
    if value is None:
        return '—'
    return f'{value:,.{digits}f}{suffix}'


def load_render(render_dir: Path | None) -> dict:
    """{(key, project): record}"""
    out = {}
    if not render_dir or not render_dir.is_dir():
        return out
    for project_dir in render_dir.iterdir():
        if not project_dir.is_dir() or project_dir.name == 'screens':
            continue
        for path in project_dir.glob('*.json'):
            record = json.loads(path.read_text())
            out[(record['key'], record['project'])] = record
    return out


def browser_ok(record: dict) -> bool:
    if record is None:
        return False
    states = record['states']
    return (
        not record['leak']
        and len(states) >= record['expectedBlocks']
        and all(state == 'ready' for state in states)
        and not record['errors']
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('run_id')
    parser.add_argument('--render', type=Path, default=None, help='eval.e2e.ts output directory')
    parser.add_argument('--markdown', type=Path, default=None, help='also write the report here')
    args = parser.parse_args()

    run_dir = HERE / 'results' / args.run_id
    records = [json.loads(line) for line in (run_dir / 'responses.jsonl').read_text().splitlines() if line.strip()]
    meta = json.loads((run_dir / 'meta.json').read_text()) if (run_dir / 'meta.json').exists() else {}
    render_dir = args.render or (run_dir / 'render')
    render = load_render(render_dir)
    empty = {project: render.get(('__empty', project)) for project in ('desktop', 'mobile')}

    genui = [r for r in records if r['variant'] == 'genui']
    baseline = {(r['model'], r['scenario']): r for r in records if r['variant'] == 'baseline' and 'error' not in r}
    models = list(dict.fromkeys(r['model'] for r in records))
    scenarios = list(dict.fromkeys(r['scenario'] for r in records))

    per_model = {}
    for model in models:
        rows = [r for r in genui if r['model'] == model]
        ok = [r for r in rows if 'score' in r]
        scored = [r['score'] for r in ok]
        with_blocks = [s for s in scored if s['blocks']]
        keys = [f'{r["model"]}__{r["scenario"]}__{r["rep"]}' for r in ok if r['score']['blocks']]
        renders = [render.get((key, project)) for key in keys for project in ('desktop', 'mobile')]
        renders_present = [x for x in renders if x]
        dyn_attempted = sum((x.get('interactions') or {}).get('attempted', 0) for x in renders_present)
        dyn_ok = sum((x.get('interactions') or {}).get('ok', 0) for x in renders_present)
        a11y = [sum(v['nodes'] for v in (x.get('axe') or []) if v['impact'] in ('serious', 'critical')) for x in renders_present]
        mobile = [x for x in renders_present if x['project'] == 'mobile']

        def delta(field, variant_rows=ok):
            values = []
            for r in variant_rows:
                b = baseline.get((r['model'], r['scenario']))
                if b and r.get(field) is not None and b.get(field) is not None:
                    total = r[field] + ((r.get('tool_round') or {}).get(field) or 0)
                    base_total = b[field] + ((b.get('tool_round') or {}).get(field) or 0)
                    values.append(total - base_total)
            return mean(values)

        heap_deltas = [
            x['heapMB'] - empty[x['project']]['heapMB'] for x in renders_present if empty.get(x['project']) and x.get('heapMB') is not None
        ]
        per_model[model] = {
            'responses': len(rows),
            'errors': len(rows) - len(ok),
            'pass_rate': mean([1.0 if s['pass'] else 0.0 for s in scored]),
            'validity': mean([s['validity'] for s in with_blocks]),
            'renderable': mean([s['renderable'] for s in with_blocks]),
            'browser_render': mean([1.0 if browser_ok(x) else 0.0 for x in renders]) if renders else None,
            'decision': mean([1.0 if s['decision_ok'] else 0.0 for s in scored]),
            'appropriateness': mean([s['appropriateness'] for s in scored]),
            'fact_recall': mean([s['fact_recall'] for s in scored]),
            'grounded': mean([s['grounded'] for s in with_blocks]),
            'interaction_static': mean([s['interaction'] for s in with_blocks]),
            'interaction_browser': dyn_ok / dyn_attempted if dyn_attempted else None,
            'checks': mean([1.0 if all(c['ok'] for c in s['checks']) else 0.0 for s in scored if s['checks']]),
            'prompt_tokens': mean([r.get('prompt_tokens') for r in ok]),
            'completion_tokens': mean([r.get('completion_tokens') for r in ok]),
            'extra_prompt_tokens': delta('prompt_tokens'),
            'extra_completion_tokens': delta('completion_tokens'),
            'latency_s': median([r.get('latency_s') for r in ok]),
            'ttft_s': median([r.get('ttft_s') for r in ok]),
            'extra_latency_s': delta('latency_s'),
            'render_ms': median([x.get('renderMs') for x in renders_present]),
            'heap_mb': mean(heap_deltas),
            'dom_nodes': mean([x.get('domNodes') - (empty[x['project']] or {}).get('domNodes', 0) for x in renders_present if empty.get(x['project'])]),
            'a11y_serious': sum(a11y) if a11y else None,
            'mobile_overflow': sum(1 for x in mobile if x['layout']['overflowingViews'] or x['layout']['pageOverflow']) if mobile else None,
            'mobile_small_targets': sum(x['layout']['smallTargets'] for x in mobile) if mobile else None,
            'cost_usd': sum((r.get('cost_usd') or 0) + ((r.get('tool_round') or {}).get('cost_usd') or 0) for r in records if r['model'] == model),
        }

    matrix = defaultdict(dict)
    failures = []
    for scenario in scenarios:
        for model in models:
            rows = [r for r in genui if r['model'] == model and r['scenario'] == scenario]
            passed = 0
            for r in rows:
                key = f'{r["model"]}__{r["scenario"]}__{r["rep"]}'
                s = r.get('score')
                rendered = [render.get((key, p)) for p in ('desktop', 'mobile')] if s and s['blocks'] else []
                browser_fail = [x for x in rendered if x and not browser_ok(x)]
                if s and s['pass'] and not browser_fail:
                    passed += 1
                    continue
                reasons = []
                if 'error' in r:
                    reasons.append(r['error'][:160])
                elif r.get('finish_reason') == 'length':
                    reasons.append(f'hit the output limit ({r.get("completion_tokens")} tokens, {r.get("reasoning_tokens")} reasoning)')
                elif s:
                    if not s['decision_ok']:
                        if not s['blocks']:
                            reasons.append('no view')
                        elif s['ui_used']:
                            reasons.append('used a view')
                        else:
                            reasons.append('view did not parse')
                    elif s['appropriateness'] < 1:
                        reasons.append(f'components {s["components"]}')
                    if s['blocks'] and s['validity'] != 1.0:
                        reasons.append('invalid: ' + '; '.join(i for i in s['issues'] if 'Text truncated' not in i)[:200])
                    if s['fact_recall'] < 0.8:
                        reasons.append(f'missing facts {s["missing_facts"]}')
                    if s['grounded'] < 0.9:
                        reasons.append(f'ungrounded numbers {s["ungrounded"][:6]}')
                    if s['interaction'] < 1:
                        reasons.append('; '.join(s['interaction_problems'])[:200])
                    for c in s['checks']:
                        if not c['ok']:
                            reasons.append(f'calculation off (closest {c["closest"]}, want {c["targets"]})')
                    for x in browser_fail:
                        reasons.append(f'browser[{x["project"]}]: states={x["states"]} leak={x["leak"]} errors={x["errors"][:2]}')
                failures.append({'scenario': scenario, 'model': model, 'rep': r['rep'], 'reasons': reasons})
            matrix[scenario][model] = f'{passed}/{len(rows)}' if rows else '—'

    summary = {'run': args.run_id, 'meta': meta, 'models': per_model, 'matrix': matrix, 'failures': failures}
    (run_dir / 'summary.json').write_text(json.dumps(summary, indent=1, ensure_ascii=False))

    lines = [f'# Generative UI evaluation — run {args.run_id}', '']
    if meta:
        lines += [
            f'Models: {", ".join(models)}. Scenarios: {len(scenarios)}. Repetitions: {meta.get("reps")}'
            + (f' (gpt-*: {meta.get("paid_reps")})' if meta.get('paid_reps') is not None else '')
            + f'. Baseline without instructions: {"yes" if meta.get("baseline") else "no"}. '
            f'Instructions: {meta.get("instructions_chars")} characters.',
            '',
        ]
    lines += ['## Cross-model summary', '', '| Metric | ' + ' | '.join(models) + ' |', '|---|' + '---|' * len(models)]
    rows = [
        ('Scenario pass rate', 'pass_rate', pct),
        ('UI schema validity', 'validity', pct),
        ('Renderable (validator)', 'renderable', pct),
        ('Rendered in browser (desktop+mobile)', 'browser_render', pct),
        ('View vs text decision', 'decision', pct),
        ('Visualization appropriateness', 'appropriateness', pct),
        ('Fact recall', 'fact_recall', pct),
        ('Numbers grounded in sources', 'grounded', pct),
        ('Interaction refs resolve (static)', 'interaction_static', pct),
        ('Interactions work in browser', 'interaction_browser', pct),
        ('Calculations correct', 'checks', pct),
        ('Extra prompt tokens vs baseline', 'extra_prompt_tokens', lambda v: num(v)),
        ('Extra completion tokens vs baseline', 'extra_completion_tokens', lambda v: num(v)),
        ('Median latency (final turn)', 'latency_s', lambda v: num(v, 1, ' s')),
        ('Median time to first token', 'ttft_s', lambda v: num(v, 1, ' s')),
        ('Extra latency vs baseline (mean)', 'extra_latency_s', lambda v: num(v, 1, ' s')),
        ('Median render time (parse→ready)', 'render_ms', lambda v: num(v, 0, ' ms')),
        ('JS heap per message vs empty', 'heap_mb', lambda v: num(v, 1, ' MB')),
        ('DOM nodes per message vs empty', 'dom_nodes', lambda v: num(v)),
        ('Serious/critical axe nodes (total)', 'a11y_serious', lambda v: num(v)),
        ('Mobile views overflowing', 'mobile_overflow', lambda v: num(v)),
        ('Mobile targets < 24 px (total)', 'mobile_small_targets', lambda v: num(v)),
        ('LiteLLM cost reported', 'cost_usd', lambda v: f'${v:.3f}' if v else '—'),
    ]
    for label, field, fmt in rows:
        lines.append(f'| {label} | ' + ' | '.join(fmt(per_model[m][field]) for m in models) + ' |')
    lines += ['', '## Scenario × model (passes / runs)', '', '| Scenario | ' + ' | '.join(models) + ' |', '|---|' + '---|' * len(models)]
    for scenario in scenarios:
        lines.append(f'| {scenario} | ' + ' | '.join(matrix[scenario].get(m, '—') for m in models) + ' |')
    if failures:
        lines += ['', '## Failures', '']
        for f in failures:
            lines.append(f'- **{f["scenario"]}** · {f["model"]} · rep {f["rep"]}: ' + ('; '.join(f['reasons']) or 'see responses.jsonl'))
    text = '\n'.join(lines) + '\n'
    (run_dir / 'report.md').write_text(text)
    if args.markdown:
        args.markdown.write_text(text)
    print(text)


if __name__ == '__main__':
    main()
