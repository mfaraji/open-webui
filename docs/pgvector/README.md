# pgvector vector store

**Status:** prepared, not yet applied (2026-12-05).

Open WebUI stores document and memory embeddings in a vector database for retrieval (RAG). This
feature moves that store from the built-in Chroma (a file inside the container's data volume) to
**pgvector** in the PostgreSQL database Open WebUI already uses for everything else. At the same
time it replaces the local English-only embedding model with a multilingual one served through
LiteLLM, because both changes require re-embedding and doing them together re-embeds once.

No source code changes: Open WebUI already ships a pgvector client
(`backend/open_webui/retrieval/vector/dbs/pgvector.py`). The feature is configuration, a one-time
migration, and these docs.

| Document | Contents |
|---|---|
| [operations.md](operations.md) | Configuration reference, migration summary, verification, troubleshooting, rollback |
| [adr/0001-pgvector-vector-store.md](adr/0001-pgvector-vector-store.md) | Why pgvector replaces Chroma |
| [adr/0002-litellm-embeddings.md](adr/0002-litellm-embeddings.md) | Why `text-embedding-3-small` via LiteLLM replaces local MiniLM |

The runnable migration (SQL, patches, re-embed script and step-by-step runbook) lives in the
deployment repo at `migrations/pgvector/`.

## Before and after

| | Before | After |
|---|---|---|
| Vector store | Chroma, `/app/backend/data/vector_db` in the `open-webui-data` volume | pgvector, table `document_chunk` in the `openwebui` database |
| Embedding model | `sentence-transformers/all-MiniLM-L6-v2`, local CPU, 384 dims, English-centric | `text-embedding-3-small` via LiteLLM, 1536 dims, multilingual |
| Index | Chroma's internal HNSW | pgvector HNSW (`m=16`, `ef_construction=64`) plus a GIN full-text index |
| Backups | Vectors not covered by database backups | One `pg_dump` covers chats and vectors |
| Scaling | Single instance only (file-based store) | Ready for multiple instances (would still need Redis) |

## How it fits together

```text
Upload / memory ──> Open WebUI ──(embeddings API)──> LiteLLM :4000 ──> OpenAI text-embedding-3-small
                        │
                        └──(SQL)──> PostgreSQL "openwebui"
                                      ├─ app tables (chats, users, files, config …)
                                      └─ document_chunk (id, collection_name, text, vmetadata, vector(1536))
```

Collections are rows grouped by `collection_name`: `file-<file id>` for a chat upload,
the knowledge base id for a knowledge base, `user-memory-<user id>` for memories.

## Scope at the time of writing

- 19 chat-uploaded files with vectors (of 2,191 files; the rest were never embedded)
- 16 memories
- 0 knowledge bases
- Chroma store: 17 MB
