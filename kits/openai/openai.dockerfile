# syntax=docker/dockerfile:1
# Env-only overlay: this kit ships no files (the runbooks are wired to the
# local DMR and live in the default kit). Everything else is behavior,
# declared in openai.yaml.
FROM scratch

# v1 environment.variables, on the final stage so it merges into the
# composed image. The API key is not here: credential@1 in openai.yaml puts a
# proxy-managed sentinel in its variable instead.
#
# MIGRATION NOTE: v1 also set NO_PROXY/no_proxy. Dropped: in v3 a merged env
# key is first-writer-owned and the base workload already sets both, so a
# different value refuses the composition. Traffic to the host (Docker Model
# Runner) now goes through the sandbox proxy, gated by network-policy@1.
ENV OPENAI_BASE_URL="https://api.openai.com/v1" \
    SURREALDB_URL="surrealkv:///home/agent/.surrealdb/data" \
    SURREALDB_NS="sandbox" \
    SURREALDB_DB="memory"
