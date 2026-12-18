## SurrealDB (embedded, multi-model - Gemini embedder)

The surrealdb Python SDK plus the google-genai SDK are installed. A full
multi-model database (documents, graph, native vector search) runs in-process
with no server and no external database. Vector search embeds text via Gemini
(gemini-embedding-001, 768-dim). The API key is supplied by the sbx proxy from
the stored google secret, so it is not present in the sandbox. On-disk store at
~/.surrealdb/data, config at ~/.surrealdb/config.json.
