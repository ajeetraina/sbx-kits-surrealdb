"""Static checks on the runbooks and how they ship.

No sandbox required. These verify the demo scripts are syntactically valid, use
the SurrealDB idioms the docs claim, and - crucially - that a kit which tells the
agent about ``~/runbooks/`` actually ships those files. That last invariant is the
one that catches the "python3 ~/runbooks/travel.py: No such file" class of bug,
where a spec advertises runbooks a tag never packaged.
"""
import py_compile

import pytest

from conftest import RUNBOOKS_DIR, KITS

RUNBOOKS = ["graph.py", "travel.py", "README.md"]


@pytest.mark.parametrize("name", RUNBOOKS)
def test_runbook_file_present(name):
    assert (RUNBOOKS_DIR / name).is_file(), f"missing runbook: {name}"


@pytest.mark.parametrize("name", ["graph.py", "travel.py"])
def test_runbook_compiles(name, tmp_path):
    """A shipped runbook that doesn't even parse would fail only in the sandbox."""
    py_compile.compile(
        str(RUNBOOKS_DIR / name), cfile=str(tmp_path / f"{name}c"), doraise=True
    )


def test_travel_runbook_uses_config_and_native_vector_search():
    src = (RUNBOOKS_DIR / "travel.py").read_text()
    # Reads the kit-written config rather than hard-coding the embedder.
    assert "/home/agent/.surrealdb/config.json" in src
    assert 'cfg["embedder"]["dims"]' in src
    # Uses SurrealDB's native HNSW index + KNN operator (not an external vector db).
    assert "HNSW" in src
    assert "<|" in src
    # Handles both embedder families the kits ship.
    assert "gemini" in src
    assert "OpenAI" in src


def test_graph_runbook_is_pure_multimodel():
    """graph.py is the no-embedder, no-key demo: graph edges, not vectors."""
    src = (RUNBOOKS_DIR / "graph.py").read_text()
    assert "RELATE" in src
    assert "->visited->" in src
    # It must not need an embedder or any cloud client: no import of an LLM SDK
    # and no embed() call (the word "embedded"/"embedder" in prose is fine).
    assert "import openai" not in src and "from openai" not in src
    assert "genai" not in src
    assert "embed(" not in src


@pytest.mark.parametrize("kit_id", list(KITS), ids=list(KITS))
def test_runbook_advertising_matches_shipping(kit_id):
    """If a kit's agent context points the agent at ~/runbooks/, the kit must ship
    the runbooks that back it - and if it doesn't mention them, it must not imply
    they're there. This is the guard for the missing-runbooks failure mode."""
    meta = KITS[kit_id]
    context = meta["context"].read_text()
    mentions_runbooks = "runbooks" in context.lower()
    assert mentions_runbooks == meta["ships_runbooks"], (
        f"{kit_id}: agent context mentions runbooks={mentions_runbooks} but "
        f"ships_runbooks={meta['ships_runbooks']}"
    )
    recipe = meta["recipe"].read_text()
    if meta["ships_runbooks"]:
        # The kit's own build context must hold the runbooks, and its recipe
        # must copy them to where the context says they are.
        assert (meta["runbooks"] / "travel.py").is_file()
        assert (meta["runbooks"] / "graph.py").is_file()
        assert "COPY files/home/runbooks /out/home/agent/runbooks" in recipe
    else:
        assert "runbooks" not in recipe.split("FROM", 1)[1]


def test_push_script_publishes_every_kit():
    """push-kits.sh must build each v3 kit from its own directory and descriptor."""
    from conftest import REPO_ROOT
    script = (REPO_ROOT / "scripts" / "push-kits.sh").read_text()
    assert "docker buildx build" in script
    # The v1/v2 packer is gone (comments may still mention it).
    code = "\n".join(l for l in script.splitlines() if not l.lstrip().startswith("#"))
    assert "sbx kit push" not in code
    assert '"$repo_root" surrealdb.yaml' in script
    assert 'kits/*/' in script
