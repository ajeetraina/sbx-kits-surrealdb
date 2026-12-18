"""Validate every v3 kit descriptor, its recipe ENV, and the config.json it writes.

These are pure-data tests: no sandbox, no network, no SurrealDB. They guard the
invariants the README and runbooks depend on - the SDK pin, the on-disk store
path, the namespace, and each kit's embedder contract - so drift between the four
kits is caught before a kit is ever pushed. The build itself (``docker buildx
build . -f <kit>.yaml``) is what validates the descriptor against the v3 grammar.
"""
import filecmp

import pytest

from conftest import (
    CONFIG_PATH, KITS, KITS_DIR, REPO_ROOT, SURREALDB_URL,
    allowed, capabilities, config_from_spec, install_steps, lifecycle,
    load_spec, recipe_env,
)


def test_descriptor_identity(kit):
    spec = kit["spec_data"]
    assert kit["spec"].read_text().splitlines()[0] == "# syntax=docker/sandbox-kit:3"
    assert spec["schemaVersion"] == "3"
    assert spec["kind"] == "mixin"
    # v3 decodes strictly: a leftover v1/v2 `name:` fails the build.
    assert "name" not in spec
    assert spec["displayName"].strip()
    assert spec["description"].strip()
    # Absent fields publish an artifact that cannot say what it is.
    assert spec["version"]
    assert spec["sourceUrl"] == "https://github.com/ajeetraina/sbx-kits-surrealdb"
    # The repo carries no license, so the kits must not claim one.
    assert "licenses" not in spec


def test_recipe_is_companion(kit):
    """The frontend finds the recipe by filename stem; a typo means no content."""
    assert kit["recipe"].is_file(), f"missing recipe: {kit['recipe']}"


def test_agent_context_reaches_the_agent(kit):
    """v1 `memory:` became agent-context@1; an unreferenced body fails silently."""
    (entry,) = capabilities(kit["spec_data"], "agent-context@1")
    ref = entry["config"]["contentFile"].removeprefix("./")
    assert ref == kit["context"].name
    assert kit["context"].read_text().strip()
    # A mixin may not pick the agent's context filename; the workload does.
    assert "filename" not in entry["config"]


def test_no_v1_spec_left_behind(kit):
    """sbx refuses to compose v1/v2 kits with v3 ones, and prefers spec.yaml."""
    assert not (kit["dir"] / "spec.yaml").exists()


def test_install_pins_surrealdb_sdk(kit):
    """Every kit must install the exact SDK pin the README promises (2.0.0)."""
    install = install_steps(kit["spec_data"])
    cmds = " ".join(step["command"] for step in install)
    assert "surrealdb==2.0.0" in cmds
    # The SDK is installed for the agent user, not root.
    assert all(step.get("user") == "1000" for step in install)


def test_install_hook_declares_proxy_env(kit):
    """v3 hook env is deny-by-default; pip needs the proxy vars to reach PyPI."""
    for step in install_steps(kit["spec_data"]):
        assert {"HTTP_PROXY", "HTTPS_PROXY"} <= set(step.get("env", []))


def test_install_client_matches_provider(kit):
    cmds = " ".join(s["command"] for s in install_steps(kit["spec_data"]))
    if kit["provider"] == "gemini":
        assert "google-genai" in cmds
    else:
        assert "openai" in cmds


def test_pip_domains_allowed(kit):
    """The install hook runs in the install phase, so PyPI must be allowed there."""
    domains = allowed(kit["spec_data"], "install")
    assert "pypi.org" in domains
    assert "files.pythonhosted.org" in domains


def test_runtime_keeps_v1_hosts(kit):
    """The v1 flat allowlist moved to runtime; the phase split must lose no host."""
    runtime = allowed(kit["spec_data"], "runtime")
    for host in ("pypi.org", "files.pythonhosted.org", "raw.githubusercontent.com",
                 "github.com", "release-assets.githubusercontent.com"):
        assert host in runtime


def test_config_db_matches_store_and_namespace(kit):
    db = kit["config"]["db"]
    assert db["url"] == SURREALDB_URL
    assert db["namespace"] == "sandbox"
    assert db["database"] == kit["database"]


def test_config_url_matches_env(kit):
    """SURREALDB_URL env and the config the runbooks read must agree on the store."""
    env = kit["env"]
    assert env["SURREALDB_URL"] == kit["config"]["db"]["url"]
    assert env["SURREALDB_NS"] == kit["config"]["db"]["namespace"]


def test_env_does_not_collide_with_base(kit):
    """A merged env key is first-writer-owned: the base sets NO_PROXY, so a mixin
    restating it with a different value refuses the whole composition."""
    for key in ("NO_PROXY", "no_proxy", "HTTP_PROXY", "HTTPS_PROXY"):
        assert key not in kit["env"]


def test_embedder_contract(kit):
    emb = kit["config"]["embedder"]
    assert emb["provider"] == kit["provider"]
    assert emb["model"] == kit["model"]
    assert emb["dims"] == kit["dims"]
    assert isinstance(emb["dims"], int) and emb["dims"] > 0


def test_embedder_endpoint_and_domain(kit):
    """Each embedder's endpoint must be reachable through the runtime allowlist."""
    emb = kit["config"]["embedder"]
    runtime = allowed(kit["spec_data"], "runtime")
    if kit["id"] in ("root", "dmr"):
        assert "host.docker.internal:12434" in emb["base_url"]
        assert kit["env"]["OPENAI_BASE_URL"] == emb["base_url"]
        # No NO_PROXY bypass in v3: DMR traffic goes through the proxy.
        assert "host.docker.internal:12434" in runtime
    elif kit["id"] == "openai":
        assert emb["base_url"] == "https://api.openai.com/v1"
        assert kit["env"]["OPENAI_BASE_URL"] == emb["base_url"]
        assert "api.openai.com" in runtime
    elif kit["id"] == "gemini":
        # Gemini uses the google-genai SDK, not a base_url in config.
        assert "generativelanguage.googleapis.com" in runtime


def test_config_file_is_idempotent(kit):
    """The config is seeded once and never clobbers a user edit."""
    entry = next(e for e in lifecycle(kit["spec_data"])["files"] if e["path"] == CONFIG_PATH)
    assert entry["overwrite"] is False
    assert entry["mode"] == "0644"


@pytest.mark.parametrize("kit_id,service,var", [
    ("openai", "openai", "OPENAI_API_KEY"),
    ("gemini", "google", "GOOGLE_API_KEY"),
])
def test_cloud_kits_hold_no_key(kit_id, service, var):
    """OpenAI/Gemini kits must not bake a key; the sbx proxy injects the stored secret."""
    meta = KITS[kit_id]
    assert var not in recipe_env(meta["recipe"])
    spec = load_spec(meta["spec"])
    (cred,) = capabilities(spec, "credential@1")
    cfg = cred["config"]
    assert cfg["service"] == service
    assert cfg["phase"] == "runtime"
    assert cfg["apiKey"]["name"] == var
    assert cfg["apiKey"]["proxyManaged"] is True
    # v3 validation: every inject domain must be allowed in the same phase.
    runtime = allowed(spec, "runtime")
    for rule in cfg["apiKey"]["inject"]:
        assert rule["domain"] in runtime


def test_dmr_kit_mirrors_root():
    """kits/dmr is documented as a mirror of the root kit - keep them in lockstep."""
    root, dmr = KITS["root"], KITS["dmr"]
    root_spec, dmr_spec = load_spec(root["spec"]), load_spec(dmr["spec"])
    for field in ("kind", "schemaVersion", "version", "sourceUrl"):
        assert root_spec[field] == dmr_spec[field]
    assert config_from_spec(root_spec) == config_from_spec(dmr_spec)
    # Same hook (descriptions are prose and may differ).
    strip = lambda steps: [{k: v for k, v in s.items() if k != "description"} for s in steps]
    assert strip(install_steps(root_spec)) == strip(install_steps(dmr_spec))
    assert recipe_env(root["recipe"]) == recipe_env(dmr["recipe"])
    # A kit's build context is its own directory, so kits/dmr carries a copy of
    # the runbooks. The copy must be byte-identical to the canonical tree.
    cmp = filecmp.dircmp(root["runbooks"], dmr["runbooks"], ignore=["__pycache__"])
    assert not (cmp.left_only or cmp.right_only or cmp.diff_files), (
        f"runbooks drifted: only-root={cmp.left_only} only-dmr={cmp.right_only} "
        f"differ={cmp.diff_files}"
    )
    _, mismatch, errors = filecmp.cmpfiles(
        root["runbooks"], dmr["runbooks"], cmp.common_files, shallow=False)
    assert not mismatch and not errors


def test_all_four_kits_are_covered():
    """Fail loudly if a new kit is added under kits/ without a test contract."""
    on_disk = {p.parent.name for p in KITS_DIR.glob("*/*.yaml")}
    on_disk.add("root")
    assert on_disk == set(KITS), f"kits/ and KITS disagree: {on_disk ^ set(KITS)}"
    assert (REPO_ROOT / "surrealdb.yaml").is_file()
