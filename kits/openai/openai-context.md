## SurrealDB (embedded, multi-model - OpenAI embedder)

The surrealdb Python SDK is installed with embedded storage engines, so a full
multi-model database (documents, graph, native vector search) runs in-process
with no server and no external database. Vector search embeds text via OpenAI
(text-embedding-3-small, 1536-dim). The API key is supplied by the sbx proxy
from the stored openai secret, so it is not present in the sandbox. On-disk
store at ~/.surrealdb/data, config at ~/.surrealdb/config.json.
