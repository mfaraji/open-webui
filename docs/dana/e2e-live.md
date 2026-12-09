# Live end-to-end tests of the personal agent

`backend/tests/e2e_live/test_dana_agent_live.py` drives a real server with a real model: it creates a workflow by asking the agent, changes it, runs it, waits for the scheduler to deliver the result card, checks that two runs never overlap, asks the agent to explain the history, checks another account cannot see or touch any of it, switches the agent's underlying model, and stops the workflow. Then channels: it asks the agent for a Fitness channel, checks that each channel keeps its own history while memory is shared, that a recurring task asked in the channel delivers there, that renaming keeps history and work, that another account cannot reach it, and that deleting it by conversation waits for approval and moves its work to the main conversation. Nothing is mocked.

It signs up the first account as admin and changes default permissions, so **never point it at production**. Run it against a throwaway instance built from the same image, with an empty SQLite database:

```bash
# A throwaway server on port 8091, same image, its own empty database (inside the container).
# OPENAI_API_KEY is read from the deployment .env without printing it.
set -a; . /home/orion/ai/.env; set +a
docker run -d --name dana-live-e2e --network host \
  -e PORT=8091 -e WEBUI_SECRET_KEY="$(openssl rand -hex 24)" \
  -e DATABASE_URL=sqlite:////tmp/live.db \
  -e ENABLE_OPENAI_API=true -e ENABLE_OLLAMA_API=false \
  -e OPENAI_API_BASE_URL=http://127.0.0.1:4000/v1 -e OPENAI_API_KEY="$LITELLM_PAID_KEY" \
  ashpazi/open-webui:source

# The agent preset: a model JSON exported from GET /api/v1/models/model?id=dana (any base model works).
DANA_LIVE_URL=http://127.0.0.1:8091 DANA_LIVE_BOOTSTRAP=1 \
DANA_LIVE_PRESET=/path/to/dana_model.json DANA_LIVE_PROMPT=/path/to/system_prompt.md \
  python -m pytest -q backend/tests/e2e_live

docker rm -f dana-live-e2e
```

The tests run in order and build on each other. Answers come from a real model, so a step can fail because the model chose differently (for example, it asked a question instead of creating the workflow); the assertion message shows the tool calls it made. Without `DANA_LIVE_URL` every test is skipped, so the normal suite is unaffected.

Not covered here: a real integration (MCP) server applying an approved change, phone push delivery to a real device, and multi-worker deployments.
