"""End-to-end runbook tests inside a real sbx sandbox.

These actually execute the runbooks against the embedded SurrealDB the kit
installs, via ``sbx exec``. They are the only tests that exercise the real store,
the DMR embedder, and cross-run vector recall - the full loop the README promises.

They are opt-in so the static suite stays runnable anywhere (CI included):

    # create a sandbox with the kit once, then point the tests at it
    sbx run shell --kit "$PWD"        # (Ctrl-b d / exit to detach)
    SBX_KIT_SANDBOX=shell-sbx-kits-surrealdb pytest -m sandbox -v

Without SBX_KIT_SANDBOX (or without the sbx CLI on PATH) every test here skips.
The travel.py case additionally needs Docker Model Runner up on the host with
ai/mxbai-embed-large and ai/gemma3 pulled; it skips if DMR is unreachable.
"""
import os
import subprocess

import pytest

from conftest import sbx_available

SANDBOX = os.environ.get("SBX_KIT_SANDBOX")

pytestmark = [
    pytest.mark.sandbox,
    pytest.mark.skipif(not sbx_available(), reason="sbx CLI not on PATH"),
    pytest.mark.skipif(not SANDBOX, reason="set SBX_KIT_SANDBOX to a kit sandbox"),
]

RUNBOOK_DIR = "/home/agent/runbooks"


def sbx_exec(*args: str, timeout: int = 180) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["sbx", "exec", SANDBOX, *args],
        capture_output=True, text=True, timeout=timeout,
    )


def test_kit_installed_in_sandbox():
    """Sanity: the sandbox really has the kit (SDK pin + config + runbooks)."""
    r = sbx_exec("python3", "-c",
                 "import importlib.metadata as m; print(m.version('surrealdb'))")
    assert r.returncode == 0, r.stderr
    assert "2.0.0" in r.stdout
    assert sbx_exec("test", "-f", f"{RUNBOOK_DIR}/travel.py").returncode == 0
    assert sbx_exec("test", "-f", f"{RUNBOOK_DIR}/graph.py").returncode == 0


def test_graph_runbook_traverses_edges():
    """graph.py needs no embedder - always runnable when a sandbox is present."""
    r = sbx_exec("python3", f"{RUNBOOK_DIR}/graph.py")
    assert r.returncode == 0, r.stderr
    out = r.stdout
    assert "Alice visited:" in out and "Lisbon" in out and "Porto" in out
    assert "Lisbon visitors:" in out and "Alice" in out
    assert "5-star trips:" in out


def _dmr_up() -> bool:
    r = sbx_exec("curl", "-sf", "-m", "5",
                 "http://host.docker.internal:12434/engines/v1/models", timeout=20)
    return r.returncode == 0 and "mxbai-embed-large" in r.stdout


def test_travel_runbook_recalls_across_runs():
    """Two fresh processes: the second must recall the first via KNN vector search."""
    if not _dmr_up():
        pytest.skip("Docker Model Runner not reachable from the sandbox")

    fact = "I'm vegetarian, I like aisle seats. Book me to Lisbon."
    first = sbx_exec("python3", f"{RUNBOOK_DIR}/travel.py", fact)
    assert first.returncode == 0, first.stderr
    assert "recalled: (nothing yet)" in first.stdout or "recalled:" in first.stdout

    second = sbx_exec("python3", f"{RUNBOOK_DIR}/travel.py", "Plan my return leg.")
    assert second.returncode == 0, second.stderr
    # The stored fact must resurface in the recall line of the fresh process.
    recall_line = next(
        (l for l in second.stdout.splitlines() if l.startswith("recalled:")), ""
    )
    assert "vegetarian" in recall_line or "aisle" in recall_line, second.stdout
