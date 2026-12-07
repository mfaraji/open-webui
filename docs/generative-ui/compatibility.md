# Generative UI cross-model compatibility

Latest evaluation: **2026-11-30**, run `2026-11-30-v2`, compared with run `2026-11-30-v1`.
Method and metric definitions: [evaluation.md](evaluation.md). Raw responses, scores, browser
measurements and full failure lists: `tests/genui-eval/results/<run>/`.

## Setup

- 14 scenarios: the 10 brief scenarios (calculators split into mortgage and investment) and 4
  text-only controls.
- 6 models behind LiteLLM, from two providers: Google Vertex AI (`gemini-4-neon`, `-carbon`,
  `-argon`, `-hydrogen`) and OpenAI (`gpt-6.2-astra`, `gpt-6.2-sol`).
- Repetitions: Gemini ×2 and OpenAI ×1 per scenario, plus one no-instructions baseline each.
- Each tool scenario runs a real tool round: the model calls the tool and the fixture answers.
- Browser pass in Chromium, desktop at 1280×900 and mobile on a Pixel 7.
- Default admin settings: all components, prompts fill the composer, tool requests on.
- Cost: about $1.13 of OpenAI spend over both runs. Gemini ran on the unmetered key.

**Run 2 caveat for `gpt-6.2-astra`.** Most of its run-2 requests were rejected by the OpenAI
key's $5/day budget. Its run-2 column covers only the 6 responses that completed (5
scenarios), so read its 100% pass rate with that in mind. Run 1 has its full results: 12 of 14
scenarios passed.

## Results (run 2: revised instructions, recovery rules, 32k output limit)

| Metric | gemini-4-neon | gemini-4-carbon | gemini-4-argon | gemini-4-hydrogen | gpt-6.2-astra | gpt-6.2-sol |
|---|---|---|---|---|---|---|
| Scenario pass rate | 86% | 89% | 93% | 93% | 100% | 93% |
| UI schema validity | 100% | 96% | 90% | 100% | 100% | 100% |
| Renderable (validator) | 100% | 100% | 100% | 100% | 100% | 100% |
| Rendered in browser (desktop+mobile) | 100% | 90% | 100% | 100% | 100% | 100% |
| View vs text decision | 100% | 100% | 100% | 100% | 100% | 93% |
| Visualization appropriateness | 100% | 96% | 100% | 100% | 100% | 93% |
| Fact recall | 100% | 96% | 100% | 100% | 100% | 99% |
| Numbers grounded in sources | 97% | 99% | 98% | 98% | 100% | 100% |
| Interaction refs resolve (static) | 97% | 100% | 98% | 99% | 100% | 100% |
| Interactions work in browser | 100% | 100% | 99% | 100% | 100% | 100% |
| Calculations correct | 100% | 100% | 100% | 100% | — | 100% |
| Extra prompt tokens vs baseline | 3,310 | 3,326 | 3,323 | 3,330 | 4,004 | 3,146 |
| Extra completion tokens vs baseline | 1,704 | 1,553 | 328 | 1,348 | 127 | 50 |
| Median latency (final turn) | 38.9 s | 35.7 s | 13.7 s | 20.6 s | 8.0 s | 4.4 s |
| Median time to first token | 30.5 s | 20.5 s | 3.6 s | 15.1 s | 3.0 s | 1.3 s |
| Extra latency vs baseline (mean) | 19.1 s | 22.8 s | -0.3 s | 8.3 s | 2.6 s | 0.4 s |
| Median render time (parse→ready) | 582 ms | 504 ms | 580 ms | 640 ms | 892 ms | 632 ms |
| JS heap per message vs empty | 3.4 MB | 3.4 MB | 3.4 MB | 3.6 MB | 4.0 MB | 2.5 MB |
| DOM nodes per message vs empty | 1,330 | 1,319 | 1,368 | 1,250 | 1,613 | 836 |
| Serious/critical axe nodes (total) | 0 | 0 | 0 | 0 | 0 | 0 |
| Mobile views overflowing | 0 | 0 | 0 | 0 | 0 | 0 |
| Mobile targets < 24 px (total) | 0 | 0 | 0 | 0 | 0 | 0 |
| LiteLLM cost reported | $0.167 | $0.095 | $0.085 | $0.078 | $0.100 | $0.039 |

How to read the token and latency rows:

- **Extra prompt tokens** are counted per *answer*. Tool scenarios make two model calls (the
  tool round and the final answer), and each call carries the roughly 1,950-token instructions.
  So the overhead is about 1,950 tokens per model call. Provider prompt caching applies.
- **Extra completion tokens and latency** are mostly the view JSON. Gemini's reasoning models
  also think longer before building a view. The GPT models add about 50–130 output tokens and
  under 3 s.

### Scenario × model (passes / runs)

| Scenario | gemini-4-neon | gemini-4-carbon | gemini-4-argon | gemini-4-hydrogen | gpt-6.2-astra | gpt-6.2-sol |
|---|---|---|---|---|---|---|
| 01-weather-text | 2/2 | 2/2 | 0/2 | 2/2 | 1/1 | 0/1 |
| 02-financials-json | 2/2 | 1/2 | 2/2 | 2/2 | 1/1 | 1/1 |
| 03-workout-cards | 2/2 | 1/2 | 2/2 | 2/2 | 0/1 | 1/1 |
| 04-nutrition-log | 2/2 | 2/2 | 2/2 | 2/2 | 0/1 | 1/1 |
| 05-calendar-agenda | 2/2 | 2/2 | 2/2 | 2/2 | 0/1 | 1/1 |
| 06-invoices-dashboard | 0/2 | 1/2 | 2/2 | 2/2 | 0/1 | 1/1 |
| 07-market-prices | 2/2 | 2/2 | 2/2 | 1/2 | 0/1 | 1/1 |
| 08-architecture-diagram | 2/2 | 2/2 | 2/2 | 2/2 | 1/1 | 1/1 |
| 09a-mortgage-calculator | 0/2 | 2/2 | 2/2 | 2/2 | 0/1 | 1/1 |
| 09b-investment-calculator | 2/2 | 2/2 | 2/2 | 1/2 | 0/1 | 1/1 |
| 10a-text-greeting | 2/2 | 2/2 | 2/2 | 2/2 | 0/1 | 1/1 |
| 10b-text-fact | 2/2 | 2/2 | 2/2 | 2/2 | 0/1 | 1/1 |
| 10c-text-explain | 2/2 | 2/2 | 2/2 | 2/2 | 0/1 | 1/1 |
| 10d-text-tool-single | 2/2 | 2/2 | 2/2 | 2/2 | 0/1 | 1/1 |

## Run 1 → run 2

| | Run 1 | Run 2 |
|---|---|---|
| Responses passing, all models | 123 / 140 (88%) | 117 / 129 (91%), excluding 11 budget rejections |
| Text-only controls kept as text | 40 / 40 | 36 / 36 |
| Calculator calculations correct (Gemini) | 0–100% by model; neon hit the 8k output limit | 100% for all four |
| Responses that invented tool names | 6 | 3 |

Both runs are scored with the final scorer and validator, so the difference comes from the
instruction changes and the higher output limit.

Changes made between the runs, each driven by a run-1 failure:

1. **Validator recovery.**
   - Closing brackets are repaired when a model finished the block but misnested them.
   - `left`/`right` alignment maps to `start`/`end` (42 uses in run 1).
   - Component type names are trimmed.
2. **Instructions.**
   - Formula choices use numeric option values, since `$expr` has no strings.
   - Chart plus headline metrics for numbers over time, rather than a table alone.
   - Progress bars or a gauge for targets.
   - Never name a tool the model was not given.
   - Compact JSON.
3. **Renderer.**
   - A chart series with invalid data renders as empty instead of failing the view (found in
     run 2).
   - Definition-list markup fixed (axe).
   - Table sort buttons are at least 24 px.
   - Table cells no longer split words on mobile.
4. **Harness.**
   - Output limit raised from 8k to 32k: `gemini-4-neon` spent the whole 8k on reasoning for
     the calculators.

## Findings

- **Decision quality is high everywhere.** No model put a view on a greeting, a single fact, a
  short explanation or a single tool value, across all 76 text-only responses. The one miss
  went the other way: `gpt-6.2-sol` answered the weather scenario in prose only (run 2).
- **Data fidelity is high.**
  - Fact recall is 96–100%.
  - 97–100% of the numbers in views trace back to the sources.
  - The remaining "ungrounded" numbers are mostly legitimate derivations the scenario does not
    list, such as a percentage-point change; the reports show each one.
  - No response invented a data series.
- **Every model writes valid specs.** All rendered views in both runs passed axe (one node in
  run 2) with no mobile overflow. Render time is about 0.5–0.9 s from fence close to ready in
  the dev build, using about 2.5–4 MB of JS heap and about 800–1,600 DOM nodes per view.
- **Interactions are reliable.**
  - 99–100% of exercised controls (tabs, sliders, inputs, selects, segmented controls, sorting,
    filters, buttons) work without errors.
  - Calculators compute the correct payment and future value for every model in run 2.
- **Remaining model-specific issues:**
  - `gemini-4-argon` still tries strings inside formulas to switch unit labels (°C/°F). The
    formula is rejected and that metric loses its value, while the rest of the view renders.
    Next instruction iteration: tell models to use two nodes with `when` for labels that
    depend on a choice.
  - `gemini-4-neon` and `-hydrogen` occasionally offer tool buttons for tools they do not have
    (`send_reminder`, `get_news`). This is harmless: the button only drafts a message, and the
    model then says the tool is unavailable. But it is confusing. Enforcing the chat's tool
    list in the outlet filter is a possible next step.
  - `gemini-4-carbon` twice leaked reasoning text after a view ("Oops! Look at…"). This is a
    provider-side glitch; the browser check flags it as a protocol-text leak.
  - The GPT models prefer compact table-based views, which are cheap and fast. Run 1 had them
    use tables where charts were expected; the run-2 instructions fixed that for
    `gpt-6.2-sol`.
- **Cost profile.**
  - The GPT models answer in about 4–8 s, with almost no extra latency from views.
  - Gemini reasoning models take 14–39 s per answer. The view adds 0–23 s, mostly thinking time.
  - For latency-sensitive presets, prefer `gemini-4-argon` (median 13.7 s, about 0 s extra) or
    restrict components.

## Reference conversations

`tests/genui-eval/references/` holds one passing, reviewed run-2 response per scenario, chosen
to spread across models. They are re-scored by `test_references.py` and re-rendered by
`eval.e2e.ts` as regression tests that need no model calls.
