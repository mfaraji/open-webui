# Generative UI browser tests

Playwright tests for the renderer, run against the dev-only `/genui-playground` route,
which renders fixture messages (`src/lib/genui/__tests__/fixtures/*.md`) through the real
chat Markdown pipeline. API calls are mocked per test, so no backend or model is needed.

```sh
# 1. dev server (from the repo root)
npx vite dev --host 127.0.0.1 --port 5180
# 2. runner image (once) and tests
docker build -t genui-e2e tests/genui-e2e
docker run --rm --network host -v "$PWD/tests/genui-e2e:/e2e/specs:ro" genui-e2e --config specs/playwright.config.ts
```
