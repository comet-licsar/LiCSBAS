"""
Tests for the LiCSBAS2 (upstream) update tracker - pure, no-network helpers only
(licsbas/tools/licsbas2_track.py: mapping, log parsing, state roundtrip).
The git/network paths are exercised manually via `./track_licsbas2.sh`.
"""
import importlib
import os
import tempfile

import pytest

licsbas = pytest.importorskip("licsbas")
track = importlib.import_module("licsbas.tools.licsbas2_track")


def _root():
    return track.repo_root_of(track.__file__)


def test_map_step_files():
    r = _root()
    assert track.map_licsbas2_to_v3("bin/LiCSBAS02_ml_prep.py", r) == ["licsbas/steps/_02_ml_prep.py"]
    # case-insensitive: LiCSBAS2 uses e.g. GACOS, v3 uses gacos
    assert track.map_licsbas2_to_v3("bin/LiCSBAS03op_GACOS.py", r) == ["licsbas/steps/_03op_gacos.py"]
    # multi-digit step numbers
    assert track.map_licsbas2_to_v3("bin/LiCSBAS133_write_h5.py", r)[0] == "licsbas/steps/_133_write_h5.py"


def test_map_lib_and_scripts():
    r = _root()
    assert track.map_licsbas2_to_v3("LiCSBAS_lib/LiCSBAS_tools_lib.py", r) == ["licsbas/tools_lib.py"]
    assert track.map_licsbas2_to_v3("LiCSBAS_lib/LiCSBAS_io_lib.py", r) == ["licsbas/io_lib.py"]
    assert track.map_licsbas2_to_v3("bin/LiCSBAS_asf2geoc.py", r) == ["licsbas/scripts/_asf2geoc.py"]


def test_map_batch_and_unknown():
    r = _root()
    cands = track.map_licsbas2_to_v3("batch_LiCSBAS.sh", r)
    assert "batch_LiCSBAS.sh" in cands and "licsbas/batch.py" in cands
    assert track.map_licsbas2_to_v3("README.md", r) == ["? (manual check)"]


def test_parse_log_lines():
    text = (
        "a1b2c3\x1f2026-10-03\x1fSome One\x1fsome subject\n"
        "\n"
        "d4e5f6\x1f2026-10-04\x1fOther\x1fanother subject\n"
    )
    rows = track.parse_log_lines(text)
    assert len(rows) == 2
    assert rows[0] == {"sha": "a1b2c3", "date": "2026-10-03", "author": "Some One",
                       "subject": "some subject"}


def test_state_roundtrip():
    with tempfile.TemporaryDirectory() as tmp:
        root = tmp
        p = os.path.join(root, "licsbas2_state.json")
        st = track.load_state(root)
        assert st["baseline"] is None
        st["baseline"] = "deadbeef"
        st["reviewed"].append({"sha": "deadbeef", "summary": "s", "note": "n"})
        track.save_state(root, st)
        st2 = track.load_state(root)
        assert st2["baseline"] == "deadbeef"
        assert st2["reviewed"][0]["sha"] == "deadbeef"
        assert os.path.isfile(p)


def test_repo_root():
    r = _root()
    assert os.path.isfile(os.path.join(r, "licsbas", "steps", "_02_ml_prep.py"))
