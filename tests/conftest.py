"""Shared fixtures and helpers for the kit test suite.

The tests treat the repo as data. Each kit is a v3 companion pair - a
``<stem>.yaml`` descriptor plus a ``<stem>.dockerfile`` recipe - and an
``agent-context@1`` body in ``<stem>-context.md``. The root DMR kit lives at the
repo root (``surrealdb.*``); the per-provider kits live under ``kits/<id>/``.

Behavior (install hook, seeded ``config.json``, egress, credentials) is read out
of the descriptor's ``capabilities``; static environment is read out of the
recipe's ``ENV`` instructions, which is where v3 keeps it.
"""
import json
import shlex
import shutil
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
KITS_DIR = REPO_ROOT / "kits"

CAP = "com.docker.sandbox/"


def _kit_paths(directory: Path, stem: str) -> dict:
    return {
        "dir": directory,
        "spec": directory / f"{stem}.yaml",
        "recipe": directory / f"{stem}.dockerfile",
        "context": directory / f"{stem}-context.md",
    }


# The four kits this repo ships. ``root`` is the canonical DMR kit at the repo
# root; ``kits/dmr`` mirrors it; ``kits/openai`` and ``kits/gemini`` swap the
# embedder. The remaining keys capture the per-kit embedder contract the docs
# promise.
KITS = {
    "root": {
        **_kit_paths(REPO_ROOT, "surrealdb"),
        "runbooks": REPO_ROOT / "files" / "home" / "runbooks",
        "provider": "openai",
        "model": "ai/mxbai-embed-large",
        "dims": 1024,
        "database": "memory",
        "ships_runbooks": True,
    },
    "dmr": {
        **_kit_paths(KITS_DIR / "dmr", "dmr"),
        "runbooks": KITS_DIR / "dmr" / "files" / "home" / "runbooks",
        "provider": "openai",
        "model": "ai/mxbai-embed-large",
        "dims": 1024,
        "database": "memory",
        "ships_runbooks": True,
    },
    "openai": {
        **_kit_paths(KITS_DIR / "openai", "openai"),
        "runbooks": None,
        "provider": "openai",
        "model": "text-embedding-3-small",
        "dims": 1536,
        "database": "memory_openai",
        "ships_runbooks": False,
    },
    "gemini": {
        **_kit_paths(KITS_DIR / "gemini", "gemini"),
        "runbooks": None,
        "provider": "gemini",
        "model": "gemini-embedding-001",
        "dims": 768,
        "database": "memory_gemini",
        "ships_runbooks": False,
    },
}

SURREALDB_URL = "surrealkv:///home/agent/.surrealdb/data"
CONFIG_PATH = "/home/agent/.surrealdb/config.json"
RUNBOOKS_DIR = REPO_ROOT / "files" / "home" / "runbooks"


def load_spec(path: Path) -> dict:
    return yaml.safe_load(path.read_text())


def capabilities(spec: dict, name: str) -> list:
    """Every capability entry of type ``com.docker.sandbox/<name>``."""
    return [c for c in spec.get("capabilities", []) if c["type"] == CAP + name]


def capability(spec: dict, name: str) -> dict:
    """The single entry of a singleton capability (lifecycle@1, network-policy@1...)."""
    found = capabilities(spec, name)
    assert len(found) == 1, f"expected one {name}, found {len(found)}"
    return found[0]


def lifecycle(spec: dict) -> dict:
    return capability(spec, "lifecycle@1")["config"]


def install_steps(spec: dict) -> list:
    return lifecycle(spec).get("install", [])


def allowed(spec: dict, phase: str) -> list:
    """The allow list of one network-policy@1 phase (install or runtime)."""
    return capability(spec, "network-policy@1")["config"].get(phase, {}).get("allow", [])


def config_from_spec(spec: dict) -> dict:
    """Extract and JSON-parse the config.json that a kit's lifecycle@1 files writes."""
    for entry in lifecycle(spec).get("files", []):
        if entry.get("path") == CONFIG_PATH:
            return json.loads(entry["content"])
    raise AssertionError(f"no lifecycle@1 files entry writes {CONFIG_PATH}")


def recipe_env(path: Path) -> dict:
    """The ENV a recipe's final stage sets (the env the mixin merges into the sandbox)."""
    # Join line continuations, then keep only the last stage's instructions.
    text = path.read_text().replace("\\\n", " ")
    lines = [l.strip() for l in text.splitlines() if l.strip() and not l.lstrip().startswith("#")]
    last_from = max(i for i, l in enumerate(lines) if l.upper().startswith("FROM "))
    env = {}
    for line in lines[last_from:]:
        if line.upper().startswith("ENV "):
            for token in shlex.split(line[4:]):
                key, _, value = token.partition("=")
                env[key] = value
    return env


# --- parametrization helpers -------------------------------------------------

def pytest_configure(config):
    config.addinivalue_line(
        "markers",
        "sandbox: integration test that runs a runbook inside a real sbx sandbox "
        "(needs the sbx CLI and SBX_KIT_SANDBOX; auto-skipped otherwise)",
    )


@pytest.fixture(params=list(KITS), ids=list(KITS))
def kit(request):
    """Yield each kit's metadata dict, augmented with its parsed spec, config and env."""
    meta = dict(KITS[request.param])
    meta["id"] = request.param
    assert meta["spec"].exists(), f"missing descriptor: {meta['spec']}"
    meta["spec_data"] = load_spec(meta["spec"])
    meta["config"] = config_from_spec(meta["spec_data"])
    meta["env"] = recipe_env(meta["recipe"])
    return meta


def sbx_available() -> bool:
    return shutil.which("sbx") is not None
