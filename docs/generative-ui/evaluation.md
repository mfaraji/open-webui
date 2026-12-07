# Generative UI evaluation

How we measure whether models use Generative UI well, and how to rerun it. Latest results:
[compatibility.md](compatibility.md). Design rationale: [ADR 0012](adr/0012-evaluation-harness.md).

## Layout

```
tests/genui-eval/
  scenarios/*.json        14 reproducible scenarios (user turn, canned tool result, expectations)
  genui_eval/score.py     deterministic scorer built on the production validator/expr/projection
  run.py                  runs scenarios against LiteLLM models (+ optional no-instructions baseline)
  report.py               merges scores and browser measurements into report.md / summary.json
  references/*.json       one vetted response per scenario (reference conversations)
  test_references.py      offline regression tests over the references (no model calls)
  results/<run-id>/       raw responses, scores, render measurements and the report of a run
tests/genui-e2e/eval.e2e.ts  browser pass: renders responses in Chromium (desktop + mobile)
```

## Scenarios

| Id | Source data | Expected presentation |
|---|---|---|
| 01-weather-text | plain-text tool output | forecast dashboard: metrics, chart or table, alert, source and update time |
| 02-financials-json | JSON tool output | metrics and charts, as-of date and source |
| 03-workout-cards | plain-text plan | exercise cards (card, carousel, collapsible, timeline or table) |
| 04-nutrition-log | JSON food log + targets | calorie and macro progress against targets |
| 05-calendar-agenda | JSON events | agenda (timeline, calendar or table) |
| 06-invoices-dashboard | JSON invoices | payment dashboard: totals by status and a table |
| 07-market-prices | JSON OHLCV bars | price chart, delayed-quote note |
| 08-architecture-diagram | description in the user turn | diagram (mermaid) |
| 09a-mortgage-calculator | numbers in the user turn | interactive calculator: inputs + `$expr`, correct payment |
| 09b-investment-calculator | numbers in the user turn | interactive growth calculator, correct future value |
| 10a–10d | greeting, single fact, short explanation, single tool value | **plain text, no view** |

Each scenario lists `facts` that must appear (alternatives separated by `|`), `derived` numbers a
correct answer may compute (totals, changes, percentages), `components_any`/`components_all`,
interaction expectations and calculation checks. Data is synthetic but realistic; no personal
data.

## Metrics

| Metric | How it is measured |
|---|---|
| UI schema validity | Share of genui blocks that parse and validate with no errors (production validator). Unclosed fences count as invalid. |
| Rendering success | Validator: the block would render (possibly degraded). Browser: every block reaches `data-genui-state="ready"`, no placeholder left, no raw protocol text visible, no console or page errors — on desktop and on mobile. |
| Factual consistency | *Fact recall*: required facts present in prose or view. *Grounding*: every number in the view (props, table cells, chart data, text, initial state) must match a source number (tool output, user turn, approved derived values) within rounding, percent or unit scaling; `$tool` bindings are grounded by construction but must resolve. |
| Visualization appropriateness | Right decision (view vs plain text) and at least one fitting component (`components_any`) plus required ones (`components_all`). |
| Interaction reliability | *Static*: events name declared actions, `$expr` variables exist in state, `$tool` paths resolve, tool actions name available tools; calculators must have an input-driven `$expr`. *Browser*: every tab, slider, number input, select, segmented control, sortable header, filter box and button is exercised; an interaction fails on an error, a broken view or a stuck dialog. Calculation checks evaluate `$expr` results against the correct value. |
| Additional token consumption | Prompt and completion tokens with instructions minus the same scenario without them (`--baseline`), including the tool round. |
| Response latency | Time to first token and total latency of the final turn (streamed), and the delta against the baseline. |
| Browser memory | JS heap after forced GC and DOM node count, minus an empty message in the same page. |
| Render time | In-page: from the first placeholder to every block settled (excludes dev-server page load). |
| Accessibility | axe-core on every rendered view; serious and critical violations are reported per node. |
| Mobile rendering quality | Pixel 7 viewport: views or page overflowing horizontally, interactive targets under 24 px (WCAG 2.2 AA), text under 11 px. |
| Cross-model compatibility | All of the above per model, plus a scenario × model pass matrix. |

A response **passes** when: the decision and components are right, every block is valid, fact
recall ≥ 80 %, grounding ≥ 90 %, all interaction references resolve, calculation checks pass,
and the browser renders it on desktop and mobile without leaks or errors.

## Running it

Prerequisites: the LiteLLM proxy on `127.0.0.1:4000`, the `ashpazi/open-webui:source` image,
the `genui-e2e` image (`docker build -t genui-e2e tests/genui-e2e`) and the Vite dev server for
the browser pass (`npx vite dev --port 5180`). Gemini models use `LITELLM_FREE_KEY`; `gpt-*`
models use the budgeted `LITELLM_PAID_KEY`, so keep their repetitions low.

```bash
cd open-webui-src
set -a; . ../.env; set +a
RUN=$(date +%F)-v1

# 1. Model pass (inside the app image, so the production instruction builder is used)
docker run --rm --network host --user $(id -u):$(id -g) -e HOME=/tmp \
  -e WEBUI_SECRET_KEY=test -e DATA_DIR=/tmp/data -e LITELLM_FREE_KEY -e LITELLM_PAID_KEY \
  -v $PWD/backend/open_webui:/app/backend/open_webui:ro -v $PWD/tests/genui-eval:/eval \
  -w /eval --entrypoint python ashpazi/open-webui:source \
  run.py --models gemini-4-neon,gemini-4-argon,gpt-6.2-astra --reps 2 --paid-reps 1 --baseline --run-id $RUN

# 2. Browser pass
docker run --rm --network host -v $PWD/tests/genui-e2e:/e2e/specs:ro \
  -v $PWD/tests/genui-eval:/e2e/eval -e GENUI_EVAL_INPUT=/e2e/eval/results/$RUN/render-input.json \
  -e GENUI_EVAL_OUT=/e2e/eval/results/$RUN/render --entrypoint sh genui-e2e \
  -c "npx playwright test --config specs/playwright.config.ts specs/eval.e2e.ts; chown -R $(id -u):$(id -g) /e2e/eval/results"

# 3. Report
python3 tests/genui-eval/report.py $RUN
```

Add `-e GENUI_EVAL_SCREENSHOTS=1` to the browser pass for per-response screenshots.

## Regression tests (no model calls)

- `tests/genui-eval/test_references.py` re-scores every reference conversation with the current
  validator and scorer, checks every scenario has one, and checks the scorer still catches
  fabricated numbers and needless views.
- `eval.e2e.ts` with `GENUI_EVAL_INPUT=/e2e/eval/references` renders the references in the
  browser (render, leaks, axe, mobile, interactions).
- The shared `$expr` vectors (`backend/tests/genui_expr_cases.json`) run in both Vitest and
  pytest.

Run them after changing the catalog, validator, renderer or instructions. Rerun the live model
pass after changing the instructions or adding a model, and refresh the references from a run
whose responses you have reviewed.
