"""Run the Generative UI evaluation scenarios against models behind LiteLLM.

Runs inside the Open WebUI image so it uses the production instruction builder and validator:

  docker run --rm --network host --env-file ../.env \\
    -v $PWD/backend/open_webui:/app/backend/open_webui:ro -v $PWD/tests/genui-eval:/eval \\
    -w /eval --entrypoint python ashpazi/open-webui:source run.py --models gemini-4-neon,gpt-6.2-astra

Each (scenario, model, rep) is sent once with the genui instructions; --baseline also sends it
without them so the instruction overhead (tokens, latency) can be measured. Results go to
results/<run-id>/: responses.jsonl (raw + scores), render-input.json (for the browser pass) and
summary.json. Nothing here calls Open WebUI; the conversation is reconstructed the way the
middleware sends it (system prompt + instructions, user turn, tool call, tool result).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
for candidate in (Path('/app/backend'), *(parent / 'backend' for parent in HERE.parents)):
    if (candidate / 'open_webui' / 'genui').is_dir():
        sys.path.insert(0, str(candidate))
        break
sys.path.insert(0, str(HERE))

from open_webui.genui.prompt import build_instructions  # noqa: E402
from open_webui.genui.settings import GenUISettings  # noqa: E402

from genui_eval.score import output_items, score_response  # noqa: E402

BASE_SYSTEM = 'You are a helpful assistant. Today is Sunday, 2026-11-30.'
CALL_ID = 'call_eval'


def load_scenarios(selector: str | None) -> list[dict]:
    scenarios = [json.loads(p.read_text()) for p in sorted((HERE / 'scenarios').glob('*.json'))]
    if selector:
        wanted = selector.split(',')
        scenarios = [s for s in scenarios if any(s['id'].startswith(w) for w in wanted)]
    return scenarios


def build_messages(scenario: dict, instructions: str | None) -> tuple[list[dict], list[dict] | None]:
    system = BASE_SYSTEM + ('\n\n' + instructions if instructions else '')
    messages = [{'role': 'system', 'content': system}, *scenario['messages']]
    tool = scenario.get('tool')
    tools = None
    if tool:
        tools = [{'type': 'function', 'function': {'name': tool['name'], 'description': tool['description'], 'parameters': tool['parameters']}}]
    return messages, tools


def tool_round(base_url: str, model: str, messages: list[dict], tools: list[dict], scenario: dict, timeout: float) -> dict:
    """Let the model call the tool itself (as in the real tool loop), then answer with the fixture.

    Providers such as Gemini attach signatures to their own tool calls and reject synthetic
    ones, so the assistant message is passed back exactly as returned.
    """
    body = {'model': model, 'messages': messages, 'tools': tools, 'tool_choice': 'required', 'max_tokens': 4000}
    request = urllib.request.Request(
        f'{base_url}/v1/chat/completions',
        data=json.dumps(body).encode(),
        headers={'Authorization': f'Bearer {api_key(model)}', 'Content-Type': 'application/json'},
    )
    started = time.monotonic()
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            cost = response.headers.get('x-litellm-response-cost')
            payload = json.loads(response.read())
    except urllib.error.HTTPError as error:
        return {'error': redact(f'tool round HTTP {error.code}: {error.read()[:300].decode("utf-8", "replace")}')}
    except Exception as error:
        return {'error': f'tool round {type(error).__name__}: {error}'}
    message = payload['choices'][0]['message']
    calls = message.get('tool_calls') or []
    if not calls:
        return {'error': 'model did not call the tool'}
    output = scenario['tool']['output']
    text = output if isinstance(output, str) else json.dumps(output, ensure_ascii=False)
    replies = [{'role': 'tool', 'tool_call_id': call['id'], 'content': text} for call in calls]
    usage = payload.get('usage') or {}
    return {
        'messages': [{k: v for k, v in message.items() if v is not None}, *replies],
        'latency_s': round(time.monotonic() - started, 3),
        'prompt_tokens': usage.get('prompt_tokens'),
        'completion_tokens': usage.get('completion_tokens'),
        'cost_usd': float(cost) if cost else None,
        'arguments': [call['function'].get('arguments') for call in calls],
    }


def redact(text: str) -> str:
    """Drop key identifiers that LiteLLM echoes in error messages."""
    return re.sub(r'Key=[0-9a-f]{16,}', 'Key=<redacted>', text)


def api_key(model: str) -> str:
    key = os.environ.get('LITELLM_PAID_KEY' if model.startswith('gpt') else 'LITELLM_FREE_KEY') or os.environ.get('LITELLM_API_KEY')
    if not key:
        raise SystemExit(f'No LiteLLM key for {model} (set LITELLM_FREE_KEY / LITELLM_PAID_KEY)')
    return key


def complete(base_url: str, model: str, messages: list[dict], tools: list[dict] | None, timeout: float) -> dict:
    body = {
        'model': model,
        'messages': messages,
        'stream': True,
        'stream_options': {'include_usage': True},
        # Reasoning models can spend several thousand tokens thinking before a large view.
        'max_tokens': 32000,
    }
    if tools:
        body['tools'] = tools
        body['tool_choice'] = 'none'
    request = urllib.request.Request(
        f'{base_url}/v1/chat/completions',
        data=json.dumps(body).encode(),
        headers={'Authorization': f'Bearer {api_key(model)}', 'Content-Type': 'application/json'},
    )
    started = time.monotonic()
    first = None
    parts: list[str] = []
    usage: dict = {}
    finish = None
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            cost = response.headers.get('x-litellm-response-cost')
            for raw in response:
                line = raw.decode('utf-8', 'replace').strip()
                if not line.startswith('data:'):
                    continue
                data = line[5:].strip()
                if data == '[DONE]':
                    break
                chunk = json.loads(data)
                if chunk.get('usage'):
                    usage = chunk['usage']
                for choice in chunk.get('choices') or []:
                    delta = choice.get('delta') or {}
                    if delta.get('content'):
                        if first is None:
                            first = time.monotonic()
                        parts.append(delta['content'])
                    finish = choice.get('finish_reason') or finish
    except urllib.error.HTTPError as error:
        return {'error': redact(f'HTTP {error.code}: {error.read()[:300].decode("utf-8", "replace")}'), 'latency_s': time.monotonic() - started}
    except Exception as error:  # network, timeout, malformed stream
        return {'error': f'{type(error).__name__}: {error}', 'latency_s': time.monotonic() - started}
    ended = time.monotonic()
    details = usage.get('completion_tokens_details') or {}
    return {
        'content': ''.join(parts),
        'finish_reason': finish,
        'ttft_s': round(first - started, 3) if first else None,
        'latency_s': round(ended - started, 3),
        'prompt_tokens': usage.get('prompt_tokens'),
        'completion_tokens': usage.get('completion_tokens'),
        'reasoning_tokens': details.get('reasoning_tokens'),
        'cost_usd': float(cost) if cost else None,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--models', required=True, help='comma-separated LiteLLM model names')
    parser.add_argument('--reps', type=int, default=1, help='repetitions per scenario with instructions')
    parser.add_argument('--paid-reps', type=int, default=None, help='repetitions for gpt-* models (budgeted key)')
    parser.add_argument('--baseline', action='store_true', help='also run once without the genui instructions')
    parser.add_argument('--scenarios', default=None, help='comma-separated id prefixes')
    parser.add_argument('--base-url', default=os.environ.get('LITELLM_URL', 'http://127.0.0.1:4000'))
    parser.add_argument('--concurrency', type=int, default=4)
    parser.add_argument('--timeout', type=float, default=240)
    parser.add_argument('--run-id', default=datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S'))
    args = parser.parse_args()

    scenarios = load_scenarios(args.scenarios)
    models = [m.strip() for m in args.models.split(',') if m.strip()]
    instructions = build_instructions(GenUISettings())
    jobs = []
    for model in models:
        reps = args.paid_reps if (args.paid_reps is not None and model.startswith('gpt')) else args.reps
        for scenario in scenarios:
            for rep in range(reps):
                jobs.append((scenario, model, 'genui', rep))
            if args.baseline:
                jobs.append((scenario, model, 'baseline', 0))

    out_dir = HERE / 'results' / args.run_id
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f'{len(jobs)} requests → {out_dir}', flush=True)

    def run(job):
        scenario, model, variant, rep = job
        messages, tools = build_messages(scenario, instructions if variant == 'genui' else None)
        record = {'scenario': scenario['id'], 'category': scenario['category'], 'model': model, 'variant': variant, 'rep': rep}
        if tools:
            first = tool_round(args.base_url, model, messages, tools, scenario, args.timeout)
            if 'error' in first:
                response = {'error': first['error']}
            else:
                messages = messages + first.pop('messages')
                record['tool_round'] = first
                response = complete(args.base_url, model, messages, tools, args.timeout)
        else:
            response = complete(args.base_url, model, messages, tools, args.timeout)
        record.update(response)
        if 'content' in response:
            record['score'] = score_response(scenario, response['content'])
        mark = 'ERR' if 'error' in response else ('PASS' if record['score']['pass'] else 'fail')
        print(f'{mark:4} {model:20} {variant:8} {scenario["id"]:28} {response.get("latency_s", 0):6.1f}s', flush=True)
        return record

    with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        records = list(pool.map(run, jobs))

    scenario_by_id = {s['id']: s for s in scenarios}
    with open(out_dir / 'responses.jsonl', 'w') as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + '\n')
    render_input = [
        {
            'key': f'{r["model"]}__{r["scenario"]}__{r["rep"]}',
            'scenario': r['scenario'],
            'model': r['model'],
            'rep': r['rep'],
            'blocks': r['score']['blocks'],
            'content': r['content'],
            'output': output_items(scenario_by_id[r['scenario']], r['content']),
        }
        for r in records
        if r['variant'] == 'genui' and 'content' in r
    ]
    (out_dir / 'render-input.json').write_text(json.dumps(render_input, ensure_ascii=False))
    (out_dir / 'meta.json').write_text(
        json.dumps(
            {
                'run_id': args.run_id,
                'models': models,
                'reps': args.reps,
                'paid_reps': args.paid_reps,
                'baseline': args.baseline,
                'scenarios': [s['id'] for s in scenarios],
                'instructions_chars': len(instructions),
                'instructions_sha256': hashlib.sha256(instructions.encode()).hexdigest()[:16],
                'started': args.run_id,
            },
            indent=1,
        )
    )
    print(f'wrote {len(records)} records; next: browser pass (tests/genui-e2e eval.e2e.ts) and report.py {args.run_id}')


if __name__ == '__main__':
    main()
