# Generative UI evaluation — run 2026-11-30-v2

Models: gemini-4-neon, gemini-4-carbon, gemini-4-argon, gemini-4-hydrogen, gpt-6.2-astra, gpt-6.2-sol. Scenarios: 14. Repetitions: 2 (gpt-*: 1). Baseline without instructions: yes. Instructions: 7884 characters.

## Cross-model summary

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

## Scenario × model (passes / runs)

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

## Failures

- **01-weather-text** · gemini-4-argon · rep 0: invalid: root.children[0].children[1].children[0].unit: Invalid $expr: Unexpected character "'"; root.children[0].children[1].children[1].unit: Invalid $expr: Unexpected character "'"; root.children[0].childre; ungrounded numbers [34.0, 28.0, 32.0, 32.0, 32.0, 32.0]; $expr "unit==1 ? round(highC*9/5+32) : highC" reads undefined state ['highC']; $expr "unit==1 ? round(lowC*9/5+32) : lowC" reads undefined state ['lowC']
- **01-weather-text** · gemini-4-argon · rep 1: invalid: root.children[0].children[1].children[0].unit: Invalid $expr: Unexpected character "'"; root.children[0].children[3].series[0].data: Invalid $expr: Unexpected character "["; root.children[0].children[
- **01-weather-text** · gpt-6.2-sol · rep 0: no view
- **02-financials-json** · gemini-4-carbon · rep 1: components ['card', 'stack']; invalid: ; missing facts ['455.2', '54.8', '1.10']; browser[desktop]: states=['ready'] leak=False errors=[]; browser[mobile]: states=['ready'] leak=False errors=[]
- **03-workout-cards** · gemini-4-carbon · rep 1: invalid: ; browser[desktop]: states=['ready', 'ready'] leak=True errors=[]; browser[mobile]: states=['ready', 'ready'] leak=True errors=[]
- **03-workout-cards** · gpt-6.2-astra · rep 0: HTTP 429: {"error":{"message":"Budget has been exceeded! Key=<redacted>:24h Current cost: 4.677215, Estimated request cost: 1.2987600000000001, Max budget: 5.0"
- **04-nutrition-log** · gpt-6.2-astra · rep 0: tool round HTTP 429: {"error":{"message":"Budget has been exceeded! Key=<redacted>:24h Current cost: 4.837855, Estimated request cost: 0.176696, Max budget: 5.0
- **05-calendar-agenda** · gpt-6.2-astra · rep 0: tool round HTTP 429: {"error":{"message":"Budget has been exceeded! Key=<redacted>:24h Current cost: 4.839287, Estimated request cost: 0.176672, Max budget: 5.0
- **06-invoices-dashboard** · gemini-4-neon · rep 0: tool action names unavailable tool "send_reminder"; tool action names unavailable tool "send_reminder"
- **06-invoices-dashboard** · gemini-4-neon · rep 1: tool action names unavailable tool "send_reminder"; tool action names unavailable tool "send_reminder"
- **06-invoices-dashboard** · gemini-4-carbon · rep 0: components ['card', 'stack']; missing facts ['2350|2,350', '760']
- **06-invoices-dashboard** · gpt-6.2-astra · rep 0: HTTP 429: {"error":{"message":"Budget has been exceeded! Key=<redacted>:24h Current cost: 3.745615, Estimated request cost: 1.30032, Max budget: 5.0","type":"bu
- **07-market-prices** · gemini-4-hydrogen · rep 0: tool action names unavailable tool "get_news"
- **07-market-prices** · gpt-6.2-astra · rep 0: HTTP 429: {"error":{"message":"ExceededBudget: Key over 24h budget. Spend=$5.1156, Limit=$5.00","type":"budget_exceeded","param":null,"code":"429"}}
- **09a-mortgage-calculator** · gemini-4-neon · rep 0: ungrounded numbers [25.0, 25.0, 4.5, 5.5, 6.5, 7.5]
- **09a-mortgage-calculator** · gemini-4-neon · rep 1: ungrounded numbers [25.0, 25.0]
- **09a-mortgage-calculator** · gpt-6.2-astra · rep 0: HTTP 429: {"error":{"message":"Budget has been exceeded! Key=<redacted>:24h Current cost: 3.8190149999999994, Estimated request cost: 1.296648, Max budget: 5.0"
- **09b-investment-calculator** · gemini-4-hydrogen · rep 0: ungrounded numbers [2.5]
- **09b-investment-calculator** · gpt-6.2-astra · rep 0: HTTP 429: {"error":{"message":"Budget has been exceeded! Key=<redacted>:24h Current cost: 3.8190150000000003, Estimated request cost: 1.2966, Max budget: 5.0","
- **10a-text-greeting** · gpt-6.2-astra · rep 0: HTTP 429: {"error":{"message":"Budget has been exceeded! Key=<redacted>:24h Current cost: 7.517175, Max budget: 5.0","type":"budget_exceeded","param":null,"code
- **10b-text-fact** · gpt-6.2-astra · rep 0: HTTP 429: {"error":{"message":"Budget has been exceeded! Key=<redacted>:24h Current cost: 4.940479, Estimated request cost: 1.296344, Max budget: 5.0","type":"b
- **10c-text-explain** · gpt-6.2-astra · rep 0: HTTP 429: {"error":{"message":"ExceededBudget: Key over 24h budget. Spend=$7.3581, Limit=$5.00","type":"budget_exceeded","param":null,"code":"429"}}
- **10d-text-tool-single** · gpt-6.2-astra · rep 0: tool round HTTP 429: {"error":{"message":"Budget has been exceeded! Key=<redacted>:24h Current cost: 6.238415, Max budget: 5.0","type":"budget_exceeded","param"
