# Generative UI evaluation — run 2026-11-30-v1

Models: gemini-4-neon, gemini-4-carbon, gemini-4-argon, gemini-4-hydrogen, gpt-6.2-astra, gpt-6.2-sol. Scenarios: 14. Repetitions: 2 (gpt-*: 1). Baseline without instructions: yes. Instructions: 7578 characters.

## Cross-model summary

| Metric | gemini-4-neon | gemini-4-carbon | gemini-4-argon | gemini-4-hydrogen | gpt-6.2-astra | gpt-6.2-sol |
|---|---|---|---|---|---|---|
| Scenario pass rate | 79% | 93% | 93% | 89% | 86% | 86% |
| UI schema validity | 94% | 97% | 90% | 100% | 100% | 100% |
| Renderable (validator) | 94% | 100% | 100% | 100% | 100% | 100% |
| Rendered in browser (desktop+mobile) | 82% | 90% | 100% | 100% | 100% | 100% |
| View vs text decision | 86% | 100% | 100% | 100% | 100% | 93% |
| Visualization appropriateness | 86% | 98% | 100% | 100% | 93% | 89% |
| Fact recall | 93% | 96% | 100% | 100% | 100% | 100% |
| Numbers grounded in sources | 99% | 99% | 99% | 100% | 100% | 100% |
| Interaction refs resolve (static) | 90% | 94% | 100% | 96% | 100% | 100% |
| Interactions work in browser | 100% | 99% | 100% | 100% | 100% | 100% |
| Calculations correct | 0% | 75% | 100% | 100% | 100% | 100% |
| Extra prompt tokens vs baseline | 3,163 | 3,209 | 3,181 | 3,236 | 3,016 | 3,016 |
| Extra completion tokens vs baseline | 1,731 | 1,301 | 178 | 608 | 61 | 51 |
| Median latency (final turn) | 37.6 s | 40.3 s | 12.5 s | 18.3 s | 5.7 s | 4.0 s |
| Median time to first token | 27.1 s | 29.6 s | 3.0 s | 13.5 s | 1.9 s | 1.3 s |
| Extra latency vs baseline (mean) | 15.6 s | 18.8 s | 2.6 s | 4.2 s | 0.5 s | 0.5 s |
| Median render time (parse→ready) | 684 ms | 664 ms | 694 ms | 676 ms | 840 ms | 772 ms |
| JS heap per message vs empty | 3.0 MB | 3.4 MB | 3.3 MB | 3.4 MB | 2.3 MB | 2.5 MB |
| DOM nodes per message vs empty | 1,179 | 1,267 | 1,184 | 1,302 | 833 | 922 |
| Serious/critical axe nodes (total) | 0 | 0 | 0 | 0 | 0 | 0 |
| Mobile views overflowing | 0 | 0 | 0 | 0 | 0 | 0 |
| Mobile targets < 24 px (total) | 14 | 14 | 14 | 14 | 0 | 0 |
| LiteLLM cost reported | $0.162 | $0.091 | $0.081 | $0.082 | $0.149 | $0.037 |

## Scenario × model (passes / runs)

| Scenario | gemini-4-neon | gemini-4-carbon | gemini-4-argon | gemini-4-hydrogen | gpt-6.2-astra | gpt-6.2-sol |
|---|---|---|---|---|---|---|
| 01-weather-text | 2/2 | 1/2 | 0/2 | 2/2 | 1/1 | 1/1 |
| 02-financials-json | 2/2 | 1/2 | 2/2 | 2/2 | 0/1 | 0/1 |
| 03-workout-cards | 2/2 | 2/2 | 2/2 | 2/2 | 1/1 | 1/1 |
| 04-nutrition-log | 2/2 | 2/2 | 2/2 | 2/2 | 0/1 | 0/1 |
| 05-calendar-agenda | 2/2 | 2/2 | 2/2 | 2/2 | 1/1 | 1/1 |
| 06-invoices-dashboard | 0/2 | 2/2 | 2/2 | 1/2 | 1/1 | 1/1 |
| 07-market-prices | 2/2 | 2/2 | 2/2 | 0/2 | 1/1 | 1/1 |
| 08-architecture-diagram | 2/2 | 2/2 | 2/2 | 2/2 | 1/1 | 1/1 |
| 09a-mortgage-calculator | 0/2 | 1/2 | 2/2 | 2/2 | 1/1 | 1/1 |
| 09b-investment-calculator | 0/2 | 2/2 | 2/2 | 2/2 | 1/1 | 1/1 |
| 10a-text-greeting | 2/2 | 2/2 | 2/2 | 2/2 | 1/1 | 1/1 |
| 10b-text-fact | 2/2 | 2/2 | 2/2 | 2/2 | 1/1 | 1/1 |
| 10c-text-explain | 2/2 | 2/2 | 2/2 | 2/2 | 1/1 | 1/1 |
| 10d-text-tool-single | 2/2 | 2/2 | 2/2 | 2/2 | 1/1 | 1/1 |

## Failures

- **01-weather-text** · gemini-4-carbon · rep 0: browser[desktop]: states=[] leak=False errors=[]
- **01-weather-text** · gemini-4-argon · rep 0: invalid: root.children[0].children[1].children[0].value: Invalid $expr: Unexpected character "'"; root.children[0].children[1].children[0].value: Required prop "value" missing or invalid; root.children[0].chil
- **01-weather-text** · gemini-4-argon · rep 1: invalid: root.children[0].children[1].children[0].value: Invalid $expr: Unexpected character "'"; root.children[0].children[1].children[0].value: Required prop "value" missing or invalid; root.children[0].chil; ungrounded numbers [48.0, 28.0, 32.0, 32.0, 32.0, 32.0]
- **02-financials-json** · gemini-4-carbon · rep 1: tool action names unavailable tool "get_segment_breakdown"; browser[desktop]: states=['ready'] leak=False errors=['pageerror: Failed to fetch dynamically imported module: http://127.0.0.1:5180/node_modules/@sveltejs/kit/src/runtime/client/entry.js']
- **02-financials-json** · gpt-6.2-astra · rep 0: components ['card', 'table', 'text']
- **02-financials-json** · gpt-6.2-sol · rep 0: components ['card', 'table']
- **04-nutrition-log** · gpt-6.2-astra · rep 0: components ['card', 'table', 'text']
- **04-nutrition-log** · gpt-6.2-sol · rep 0: no view
- **06-invoices-dashboard** · gemini-4-neon · rep 0: tool action names unavailable tool "draft_reminder"; tool action names unavailable tool "draft_reminder"; browser[desktop]: states=['error'] leak=False errors=[]; browser[mobile]: states=['error'] leak=False errors=[]
- **06-invoices-dashboard** · gemini-4-neon · rep 1: tool action names unavailable tool "send_reminder"; tool action names unavailable tool "send_reminder"; browser[desktop]: states=['error'] leak=False errors=[]; browser[mobile]: states=['error'] leak=False errors=[]
- **06-invoices-dashboard** · gemini-4-hydrogen · rep 0: tool action names unavailable tool "get_invoice"; tool action names unavailable tool "get_invoice"
- **07-market-prices** · gemini-4-hydrogen · rep 0: tool action names unavailable tool "get_company_news"
- **07-market-prices** · gemini-4-hydrogen · rep 1: tool action names unavailable tool "get_quote"
- **09a-mortgage-calculator** · gemini-4-neon · rep 0: hit the output limit (8000 tokens, 8000 reasoning)
- **09a-mortgage-calculator** · gemini-4-neon · rep 1: hit the output limit (8000 tokens, 8000 reasoning)
- **09a-mortgage-calculator** · gemini-4-carbon · rep 0: components ['card', 'stack']; invalid: ; missing facts ['2216|2,216|2217|2,217']; expected a calculation ($expr) driven by an input; calculation off (closest None, want [2216.58]); browser[desktop]: states=['ready'] leak=True errors=[]; browser[mobile]: states=['ready'] leak=True errors=[]
- **09b-investment-calculator** · gemini-4-neon · rep 0: hit the output limit (8000 tokens, 8000 reasoning)
- **09b-investment-calculator** · gemini-4-neon · rep 1: hit the output limit (8000 tokens, 7054 reasoning)
