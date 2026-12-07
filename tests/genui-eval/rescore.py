"""Re-score a recorded run with the current scorer and validator (no model calls).

  docker run ... --entrypoint python ashpazi/open-webui:source rescore.py <run-id>
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
for candidate in (Path('/app/backend'), *(parent / 'backend' for parent in HERE.parents)):
    if (candidate / 'open_webui' / 'genui').is_dir():
        sys.path.insert(0, str(candidate))
        break
sys.path.insert(0, str(HERE))

from genui_eval.score import score_response  # noqa: E402

run_dir = HERE / 'results' / sys.argv[1]
scenarios = {p.stem: json.loads(p.read_text()) for p in (HERE / 'scenarios').glob('*.json')}
path = run_dir / 'responses.jsonl'
records = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
for record in records:
    if 'content' in record:
        record['score'] = score_response(scenarios[record['scenario']], record['content'])
path.write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in records))
print(f'rescored {len(records)} records; passes: {sum(1 for r in records if r.get("score", {}).get("pass"))}')
