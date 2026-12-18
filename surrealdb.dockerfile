# syntax=docker/dockerfile:1
# Overlay for the SurrealDB mixin: lands on any agent base.
#
# The runbooks are staged under /out and copied into scratch. Ownership is
# set level by level: /home stays root's, /home/agent and everything under
# it belong to the agent (uid 1000). A `COPY --chown=1000:1000` straight
# into /home/agent would chown /home too, handing the agent a directory it
# should not own.
#
# Every *.py dropped into files/home/runbooks/ ships with no descriptor
# change - the same convention the v1 files/ tree followed.
FROM alpine:3.22 AS build
COPY files/home/runbooks /out/home/agent/runbooks
RUN chown 0:0 /out/home && chmod 0755 /out/home \
 && chmod 0755 /out/home/agent \
 && chown -R 1000:1000 /out/home/agent

FROM scratch
COPY --from=build /out /

# v1 environment.variables. ENV on the final stage merges into the composed
# image and reaches the agent process (a profile.d drop would only reach a
# login shell).
#
# MIGRATION NOTE: v1 also set NO_PROXY/no_proxy. Dropped: in v3 a merged env
# key is first-writer-owned and the base workload already sets both, so a
# different value refuses the composition. Traffic to the host (Docker Model
# Runner) now goes through the sandbox proxy, gated by network-policy@1.
ENV OPENAI_BASE_URL="http://host.docker.internal:12434/engines/v1" \
    OPENAI_API_KEY="dmr" \
    SURREALDB_URL="surrealkv:///home/agent/.surrealdb/data" \
    SURREALDB_NS="sandbox" \
    SURREALDB_DB="memory"
