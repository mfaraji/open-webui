# Operations

## Configuration reference

### Environment (`docker-compose.yml`, service `open-webui`)

| Variable | Value | Why |
|---|---|---|
| `VECTOR_DB` | `pgvector` | Selects the pgvector client. Default is `chroma`. |
| `PGVECTOR_DB_URL` | unset | Defaults to `DATABASE_URL`, so vectors share the app database. Set it only to split them out. |
| `PGVECTOR_CREATE_EXTENSION` | `"false"` | The `openwebui` role is not a superuser and `vector` is not a trusted extension, so the app cannot create it. A superuser creates it once. |
| `PGVECTOR_INITIALIZE_MAX_VECTOR_LENGTH` | `"1536"` | Column dimension, fixed when `document_chunk` is first created. Must equal the embedding model's output. |
| `PGVECTOR_INDEX_METHOD` | `hnsw` | The default (`ivfflat`) needs about 5,000 rows before its index is useful; HNSW works from the first row. |

Other `PGVECTOR_*` settings (pool size, HNSW `m`/`ef_construction`, iterative scan, halfvec,
pgcrypto) stay at their defaults. See `backend/open_webui/config.py`.

### Saved settings (database `config` table)

Embedding settings are persistent config: values in the database override environment variables
after the first start. Change them in **Admin → Settings → Documents** or in the `config` table.

| Key | Value |
|---|---|
| `rag.embedding_engine` | `"openai"` (any OpenAI-compatible API) |
| `rag.embedding_model` | `"text-embedding-3-small"` |
| `rag.openai.api_base_url` | `"http://127.0.0.1:4000/v1"` (LiteLLM) |
| `rag.openai.api_key` | the LiteLLM key Open WebUI uses (`LITELLM_PAID_KEY`) |
| `rag.embedding_batch_size` | `32` (was `1`, suited to a local CPU model) |

### LiteLLM

- `litellm-config.yaml` declares `text-embedding-3-small` (`mode: embedding`).
- The key Open WebUI uses has a model allowlist, so `text-embedding-3-small` must be on it.
  `/key/update` replaces the list, so send the full list.

### PostgreSQL

- Extension: `CREATE EXTENSION vector;` (0.8.7 available on the host's PostgreSQL 18), run as
  `postgres`.
- The `openwebui` database had a collation version mismatch (recorded glibc 2.39, OS 2.43). The
  migration runs `REINDEX DATABASE` and `ALTER DATABASE … REFRESH COLLATION VERSION` first, so new
  indexes aren't built on a mismatched collation.

## Migration summary

The full runbook is `migrations/pgvector/README.md` in the deployment repo. In short:

1. Back up the config files, `pg_dump` the database, copy the Chroma folder.
2. Patch `docker-compose.yml` and `litellm-config.yaml`.
3. Restart LiteLLM; add the model to the key; check that an embedding returns 1536 dims.
4. Stop Open WebUI.
5. As `postgres`: reindex, refresh collation, create the extension.
6. Set the embedding settings in the `config` table.
7. Start Open WebUI (creates `document_chunk` and its indexes).
8. Re-embed with `03-reembed.sh`: chat files via `POST /api/v1/retrieval/process/file`, memories
   via `POST /api/v1/memories/reindex`, knowledge bases via `POST /api/v1/knowledge/reindex`.
9. After a few days without problems, delete `/app/backend/data/vector_db`.

Downtime is steps 4–7, about 5 minutes. Vectors are not copied from Chroma: everything is
re-embedded, which costs well under a cent at current volume.

## Verification

```sql
-- in the openwebui database
SELECT extversion FROM pg_extension WHERE extname = 'vector';
SELECT count(DISTINCT collection_name) AS collections, count(*) AS chunks,
       vector_dims(min(vector)) AS dims
FROM document_chunk;
SELECT indexname, indexdef FROM pg_indexes WHERE tablename = 'document_chunk';
```

In the app: upload a Persian document in a new chat and ask about it (the answer should cite it);
ask something a memory covers.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| Startup fails: `VECTOR_LENGTH … does not match existing vector column dimension` | `PGVECTOR_INITIALIZE_MAX_VECTOR_LENGTH` differs from the existing table. Restore the matching value, or (for a new model) drop `document_chunk` and re-embed. |
| Startup fails creating the extension | `PGVECTOR_CREATE_EXTENSION` is not `false`, or the extension was never created. Run `CREATE EXTENSION vector;` as `postgres`. |
| Upload works but answers ignore the file | Embedding failed. Check the Open WebUI log for LiteLLM errors; a 401/403 usually means the model is missing from the key's allowlist. |
| Old chat files are ignored | They weren't re-embedded. Re-run `03-reembed.sh`. The log shows them as failed collections. |
| Warning about collation version on every connection | The collation step was skipped. Run the reindex and refresh as `postgres`. |

## Changing the embedding model later

The vector column has a fixed dimension. A model with another dimension means: stop Open WebUI,
`DROP TABLE document_chunk;`, set `PGVECTOR_INITIALIZE_MAX_VECTOR_LENGTH`, change the saved
settings, start, re-embed. HNSW supports at most 2,000 dimensions (4,000 with
`PGVECTOR_USE_HALFVEC=true`).

## Rollback

Until the Chroma folder is deleted, rollback is lossless: restore the two config files, put the
five `rag.*` settings back (engine `""`, model `sentence-transformers/all-MiniLM-L6-v2`, base URL
`https://api.openai.com/v1`, key `""`, batch size `1`), and recreate LiteLLM and Open WebUI. Files
uploaded while on pgvector need re-embedding after rolling back. The extension, the
`document_chunk` table and the collation fix can stay.
