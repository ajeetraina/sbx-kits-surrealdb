# Tests

Two layers:

- **Static** (`test_specs.py`, `test_runbooks_static.py`) - validate every v3 kit
  descriptor (`<kit>.yaml`), its recipe `ENV`, the `config.json` each one writes, and the runbooks. No sandbox, no
  network, no SurrealDB. These run in CI on every push.
- **Sandbox** (`test_runbooks_sandbox.py`, marked `sandbox`) - run the runbooks
  inside a real `sbx` sandbox with the kit applied, exercising the embedded
  SurrealDB, the DMR embedder, and cross-run vector recall. Opt-in.

## Run the static tests

```console
python3 -m venv .venv && . .venv/bin/activate
pip install -r tests/requirements.txt
pytest -m "not sandbox"
```

## Run the sandbox integration tests

Create a sandbox with the kit once, then point the tests at it by name:

```console
sbx run shell --kit "$PWD"      # detach with Ctrl-b d, or exit the shell
SBX_KIT_SANDBOX=shell-sbx-kits-surrealdb pytest -m sandbox -v
```

`graph.py` runs with no keys. `travel.py` also needs Docker Model Runner up on the
host with `ai/mxbai-embed-large` and `ai/gemma3` pulled; that case skips if DMR is
unreachable. Without `SBX_KIT_SANDBOX` (or without the `sbx` CLI) the whole
`sandbox` layer skips, so `pytest` alone is always safe to run.

## What each guard is for

| Test | Catches |
|------|---------|
| `test_install_pins_surrealdb_sdk` | SDK pin drifting from the `2.0.0` the README promises |
| `test_config_db_matches_store_and_namespace` | config `db.url`/namespace diverging from the on-disk store |
| `test_embedder_contract` | wrong provider/model/dims for a tag (e.g. HNSW dims mismatch) |
| `test_embedder_endpoint_and_domain` | an embedder endpoint not in the egress allowlist |
| `test_dmr_kit_mirrors_root` | root and `kits/dmr` drifting apart |
| `test_runbook_advertising_matches_shipping` | an agent context pointing at `~/runbooks/` a kit never packaged |
| `test_env_does_not_collide_with_base` | a mixin `ENV` (e.g. `NO_PROXY`) that the base already owns, which refuses composition |
| `test_cloud_kits_hold_no_key` | a baked API key, or a `credential@1` inject domain outside the runtime allowlist |
| `test_travel_runbook_recalls_across_runs` | the store/embed/KNN loop silently breaking |
