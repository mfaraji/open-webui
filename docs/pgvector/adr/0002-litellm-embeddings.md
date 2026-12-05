# ADR 0002: Embeddings through LiteLLM with `text-embedding-3-small`

**Status:** accepted (2026-12-05), not yet applied

## Context

Open WebUI embedded documents with its default local model, `sentence-transformers/all-MiniLM-L6-v2`
(384 dimensions, CPU). That model is trained mainly on English, while the deployment is
Persian-first (`DEFAULT_LOCALE=fa-IR`), so retrieval over Persian documents is weak. Switching the
vector store (ADR 0001) requires re-embedding anyway, so the model can change at no extra
migration cost.

All other model traffic already goes through LiteLLM, which handles keys, budgets and spend
tracking.

## Decision

- Add `text-embedding-3-small` to `litellm-config.yaml` and to the model allowlist of the LiteLLM
  key Open WebUI uses.
- Set Open WebUI's embedding engine to `openai` pointing at LiteLLM
  (`http://127.0.0.1:4000/v1`), batch size 32.
- Vector dimension 1536 (the model's default), within pgvector's 2,000-dimension HNSW limit.

## Alternatives considered

- **Keep MiniLM.** Free and local, but poor for Persian.
- **A local multilingual model (`multilingual-e5`, `bge-m3`).** No API cost or external
  dependency, but adds CPU and memory load to the Open WebUI container (already capped at 4 GB)
  and slows uploads.
- **`text-embedding-3-large` (3,072 dims).** Better quality, but needs dimension reduction or
  halfvec to fit HNSW, and costs about 6× more.
- **Gemini embeddings via Vertex.** Comparable quality; `text-embedding-3-small` was chosen because
  the OpenAI account was already verified to offer it and it needs no dimension parameter.
- **Calling OpenAI directly.** Bypasses LiteLLM's budgets and spend tracking.

## Consequences

- Uploads, memory writes and every retrieval query now make an embedding API call. While LiteLLM
  or OpenAI is down, new files can't be embedded and retrieval returns nothing; chat itself keeps
  working.
- Spend counts against the Open WebUI key's budget; at current volume it is negligible.
- Document text is sent to OpenAI for embedding, as chat content already is.
