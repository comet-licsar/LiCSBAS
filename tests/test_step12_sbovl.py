"""
Test step 12 (loop closure) with `--sbovl` (sbovl stack, unit mm).

Covers:
- loop_lib.read_unw_loop_ph(suffix='.sbovldiff.adf.mm')
- loop_lib.make_loop_png(is_rad=False)  (no phase wrapping in the panels)
- main(argv) with --sbovl: exit 0, results written, and
  loop_ph_avg / loop_ph_avg_abs are the plain (absolute) loop closure error
  in mm — NOT wrapped phase (a 30 mm loop must stay 30, not ~1.4 after
  wrapping to +-pi).
"""
import importlib
import os

import numpy as np
import pytest

licsbas = pytest.importorskip("licsbas")
loop_lib = importlib.import_module("licsbas.loop_lib")

LENGTH = WIDTH = 8
PAIRS = ["20200101_20200117", "20200117_20200202", "20200101_20200202"]


def _mk_geoc(root, loop_offset=30.0):
    """3 IFGs forming 1 loop; loop = 10 + 20 - (30 + offset) = -offset mm everywhere."""
    geoc = os.path.join(root, "GEOCml5")
    ts = os.path.join(root, "TS_GEOCml5")
    os.makedirs(os.path.join(ts, "info"), exist_ok=True)
    vals = {"20200101_20200117": np.float32(10.0),
            "20200117_20200202": np.float32(20.0),
            "20200101_20200202": np.float32(10.0 + 20.0 + loop_offset)}
    for p in PAIRS:
        os.makedirs(os.path.join(geoc, p), exist_ok=True)
        np.full((LENGTH, WIDTH), vals[p], np.float32).tofile(
            os.path.join(geoc, p, p + ".sbovldiff.adf.mm"))
        with open(os.path.join(geoc, p, p + ".cc"), "wb") as f:
            f.write(b"\x80" * LENGTH * WIDTH)
    with open(os.path.join(geoc, "slc.mli.par"), "w") as f:
        f.write("azimuth_lines %d\n" % LENGTH)
        f.write("range_samples %d\n" % WIDTH)
    open(os.path.join(ts, "info", "11bad_ifg.txt"), "w").close()
    return geoc, ts, vals


def test_read_unw_loop_ph_suffix(tmp_path):
    geoc, ts, vals = _mk_geoc(tmp_path)
    a12, a23, a13, d12, d23, d13 = loop_lib.read_unw_loop_ph(
        np.array([1, 1, -1]), PAIRS, geoc, LENGTH, WIDTH,
        suffix=".sbovldiff.adf.mm")
    assert d12 == "20200101_20200117"
    assert np.allclose(a12, vals["20200101_20200117"])
    assert np.allclose(a13, vals["20200101_20200202"])
    # default suffix is still .unw (missing here -> read error)
    with pytest.raises(Exception):
        loop_lib.read_unw_loop_ph(np.array([1, 1, -1]), PAIRS, geoc, LENGTH, WIDTH)


def test_make_loop_png_is_rad_false(tmp_path):
    a = np.full((LENGTH, WIDTH), 10.0, np.float32)
    b = np.full((LENGTH, WIDTH), 20.0, np.float32)
    c = np.full((LENGTH, WIDTH), 60.0, np.float32)
    lp = a + b - c
    png = os.path.join(tmp_path, "loop.png")
    loop_lib.make_loop_png(a, b, c, lp, png, ["a", "b", "c", "loop (mm)"], 3, is_rad=False)
    assert os.path.exists(png) and os.path.getsize(png) > 0


def test_main_sbovl_avg_abs_is_plain_mm(tmp_path):
    geoc, ts, _ = _mk_geoc(tmp_path, loop_offset=30.0)
    main = importlib.import_module("licsbas.steps._12_loop_closure").main
    rc = main(["prog", "-d", geoc, "-t", ts, "--sbovl", "--nopngs", "--n_para", "1"])
    assert rc in (None, 0), "main() should succeed with a consistent sbovl stack"

    results = os.path.join(ts, "results")
    avg = np.fromfile(os.path.join(results, "loop_ph_avg"), np.float32).reshape(LENGTH, WIDTH)
    avg_abs = np.fromfile(os.path.join(results, "loop_ph_avg_abs"), np.float32).reshape(LENGTH, WIDTH)

    # the loop closure error is -30 mm everywhere; after the ref-area
    # compensation it must be a *plain* mean/abs-mean in mm.
    # (If wrapped to +-pi like the rad path, 30 rad would become 30-5*2pi ~ -1.4!)
    assert np.allclose(np.abs(avg), 30.0, rtol=1e-5), f"loop_ph_avg={np.unique(avg)[:5]}"
    assert np.allclose(avg_abs, 30.0, rtol=1e-5), f"loop_ph_avg_abs={np.unique(avg_abs)[:5]}"


def test_keep_ifg_list_removes_kept_from_bad(tmp_path):
    """LiCSBAS2 ab3f6e5 (#182): --keep_ifg_list keeps listed ifgs even if bad.

    A single loop of 3 ifgs with 200 mm closure error (> 50 mm loop_thre)
    flags all 3 as bad. Keeping one of them must:
    - exclude it from 12bad_ifg.txt (the other two stay removed),
    - write 12loop/keep_ifg_man.txt,
    - leave it usable (main still completes, 12ref written).
    """
    geoc, ts, _ = _mk_geoc(tmp_path, loop_offset=200.0)
    main = importlib.import_module("licsbas.steps._12_loop_closure").main
    keepfile = str(tmp_path / "keep.txt")
    with open(keepfile, "w") as f:
        f.write("20200101_20200117\n")
    rc = main(["prog", "-d", geoc, "-t", ts, "--sbovl", "--nopngs", "--n_para", "1",
               "--keep_ifg_list", keepfile])
    assert rc in (None, 0), "main() should succeed with --keep_ifg_list"

    bad = open(os.path.join(ts, "info", "12bad_ifg.txt")).read().split()
    assert "20200101_20200117" not in bad
    assert "20200117_20200202" in bad and "20200101_20200202" in bad
    kept = open(os.path.join(ts, "12loop", "keep_ifg_man.txt")).read().split()
    assert "20200101_20200117" in kept
    assert os.path.exists(os.path.join(ts, "info", "12ref.txt"))


def test_rm_and_keep_overlap_is_error(tmp_path):
    geoc, ts, _ = _mk_geoc(tmp_path, loop_offset=200.0)
    main = importlib.import_module("licsbas.steps._12_loop_closure").main
    f_rm = str(tmp_path / "rm.txt"); f_kep = str(tmp_path / "keep.txt")
    for f in (f_rm, f_kep):
        open(f, "w").write("20200101_20200117\n")
    rc = main(["prog", "-d", geoc, "-t", ts, "--sbovl",
               "--rm_ifg_list", f_rm, "--keep_ifg_list", f_kep])
    assert rc == 2  # overlapping ifg in both lists -> Usage error
