# ADR 0001: pgvector replaces Chroma as the vector store

**Status:** accepted (2026-12-05), not yet applied

## Context

Open WebUI's app data moved to the host PostgreSQL early on, but `VECTOR_DB` was never set, so
vectors stayed in the default Chroma store: a file-based database inside the container's data
volume. Nobody chose this; it was the default.

That leaves two stores to back up and restore, and the vectors are not in the PostgreSQL backups.
Chroma's local mode is also single-process, which blocks running more than one Open WebUI
instance. At current volume (17 MB, 19 files, 16 memories, no knowledge bases) Chroma performs
fine.

## Decision

- Set `VECTOR_DB=pgvector` and keep vectors in the same `openwebui` database (`PGVECTOR_DB_URL`
  unset).
- Create the `vector` extension once as `postgres`; the app does not create it
  (`PGVECTOR_CREATE_EXTENSION=false`), because the `openwebui` role is not a superuser.
- Use an HNSW index (`PGVECTOR_INDEX_METHOD=hnsw`).
- Re-embed instead of copying vectors, combined with the embedding model change in ADR 0002.

## Alternatives considered

- **Keep Chroma.** Works today; leaves vectors outside backups and blocks scaling out. Cheapest
  now, but the switch only gets more expensive as data grows.
- **A dedicated vector database (Qdrant, Milvus).** Another service to run, secure and back up,
  for a volume PostgreSQL handles easily.
- **A separate database for vectors.** Isolates load, but splits backups again for no current
  benefit. `PGVECTOR_DB_URL` allows it later without code changes.
- **ivfflat index (the default).** Needs thousands of rows to train useful lists; recall is poor
  until then. HNSW costs more memory per row, which is negligible here.

## Consequences

- One `pg_dump` covers chats and vectors.
- The vector dimension is fixed when the table is created; changing the embedding model to one
  with a different dimension means dropping the table and re-embedding.
- The extension and collation steps need a superuser, so the migration can't be fully automated
  by the app's own role.
- Vector queries now load the shared PostgreSQL; at current volume this is negligible.
