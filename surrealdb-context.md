## SurrealDB (embedded, multi-model)

The `surrealdb` Python SDK is installed with its embedded storage engines, so a
full multi-model database runs in-process - no server to start, no external
database. An on-disk store persists at `~/.surrealdb/data` (surrealkv), and the
connection + embedder config lives at `~/.surrealdb/config.json`.

    from surrealdb import Surreal
    db = Surreal("surrealkv:///home/agent/.surrealdb/data")
    db.connect()
    db.use("sandbox", "memory")     # embedded needs no signin

One database gives you documents, graph edges (`RELATE a->edge->b`), and native
vector search. For semantic memory, embed text with the local Docker Model Runner
and store the vector alongside the text, then query it with SurrealDB's KNN
operator:

    DEFINE INDEX mem_vec ON memories FIELDS embedding HNSW DIMENSION 1024 DIST COSINE TYPE F32;
    SELECT text, vector::distance::knn() AS dist FROM memories
      WHERE embedding <|3,64|> $vec ORDER BY dist ASC;

Runnable demos live under `~/runbooks/` (`travel.py` for vector memory,
`graph.py` for multi-model graph queries).
