## SurrealDB (embedded, multi-model - Docker Model Runner)

The surrealdb Python SDK is installed with embedded storage engines, so a full
multi-model database (documents, graph, native vector search) runs in-process
with no server and no external database. On-disk store at ~/.surrealdb/data,
config at ~/.surrealdb/config.json. Vector search embeds text via the local
Docker Model Runner (ai/mxbai-embed-large, 1024-dim). Demos under ~/runbooks/.
