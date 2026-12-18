#!/usr/bin/env bash
set -euo pipefail

namespace="${DOCKERHUB_NAMESPACE:-${DOCKER_NAMESPACE:-ajeetraina777}}"
tag="${TAG:-latest}"
platforms="${PLATFORMS:-linux/amd64,linux/arm64}"
repo_root="$(cd "$(dirname "$0")/.." && pwd)"
image="docker.io/$namespace/sbx-surrealdb-kits"

# publish KIT_DIR DESCRIPTOR NAME_TAG
# Builds one v3 kit and pushes it. In v3 the kit IS the image: the descriptor
# (<stem>.yaml) rides in a manifest annotation, the recipe (<stem>.dockerfile)
# builds the content, and the BuildKit frontend named on the descriptor's
# `# syntax=docker/sandbox-kit:3` line validates and annotates it - so there is
# no staging directory and no separate `sbx kit push` step any more.
#
# Each kit's build context is its own directory: the root kit ships the
# canonical files/home/runbooks, kits/dmr carries its own copy of them.
#
# Every kit is pushed under its name tag (:latest, :dmr, ...) and, beside it, a
# version-shaped tag built from the descriptor's `version:` (:1.0.0,
# :dmr-1.0.0, ...) so a published kit always says which build it is.
publish() {
  local kit_dir="$1" descriptor="$2" name_tag="$3"
  local version version_tag
  version="$(sed -n 's/^version: *"\{0,1\}\([^"]*\)"\{0,1\} *$/\1/p' "$kit_dir/$descriptor" | head -n1)"
  [ -n "$version" ] || { echo "no version: in $kit_dir/$descriptor" >&2; exit 1; }
  if [ "$name_tag" = "latest" ]; then version_tag="$version"; else version_tag="$name_tag-$version"; fi

  (
    cd "$kit_dir"
    docker buildx build . -f "$descriptor" \
      --platform "$platforms" \
      --provenance=true \
      --push \
      -t "$image:$name_tag" \
      -t "$image:$version_tag"
  )
  echo "Pushed $image:$name_tag and $image:$version_tag"
}

# Default kit (DMR) at the repo root -> :$tag (default :latest).
publish "$repo_root" surrealdb.yaml "$tag"

# Per-provider kits under kits/ -> :<provider> (e.g. :dmr, :openai, :gemini).
for dir in "$repo_root"/kits/*/; do
  provider="$(basename "$dir")"
  publish "${dir%/}" "$provider.yaml" "$provider"
done
