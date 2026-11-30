"""
Tests for step 15 `--interactive` (interactive threshold selection).

Covers (all headless-safe):
- make_mask(): threshold -> mask logic (gt / lt indices, auto-adjust)
- interactive_threshold_picker(wait=False): dry-run mode returns the initial thresholds
- _ensure_interactive_backend(): raises a clear Usage error when no interactive
  backend is usable (deterministic via candidates / LICSBAS_INTERACTIVE_BACKEND)
- main(): full non-interactive run on a tiny TS dir; interactive run aborted
  cleanly with rc=2 when no backend is available.
"""
import importlib
import os

import numpy as np
import pytest

licsbas = pytest.importorskip("licsbas")
step15 = importlib.import_module("licsbas.steps._15_mask_ts")

LENGTH = WIDTH = 8
NAMES = ['coh_avg', 'n_unw', 'vstd', 'maxTlen', 'n_gap', 'stc', 'n_ifg_noloop',
         'n_loop_err_rat', 'resid_rms']
UNITS = ['', '', 'mm/yr', 'yr', '', 'mm', '', '', 'mm']
GT_LT = ['lt', 'lt', 'gt', 'lt', 'gt', 'gt', 'gt', 'gt', 'gt']
VALUES = {'coh_avg': 0.7, 'n_unw': 20.0, 'vstd': 3.0, 'maxTlen': 5.0, 'n_gap': 3.0,
          'stc': 4.0, 'n_ifg_noloop': 2.0, 'n_loop_err_rat': 0.2, 'resid_rms': 5.0}


def _mk_ts(root):
    ts = os.path.join(root, "TS_GEOCml5")
    res = os.path.join(ts, "results")
    info = os.path.join(ts, "info")
    os.makedirs(res, exist_ok=True)
    os.makedirs(info, exist_ok=True)

    def wfn(name, val):
        np.full((LENGTH, WIDTH), val, np.float32).tofile(os.path.join(res, name))

    wfn("vel", 5.0)
    for name, val in VALUES.items():
        wfn(name, val)
    with open(os.path.join(info, "13parameters.txt"), "w") as f:
        f.write("range_samples %d\n" % WIDTH)
        f.write("azimuth_lines %d\n" % LENGTH)
        f.write("wavelength 0.05\n")
        f.write("n_im 10\n")
    with open(os.path.join(info, "12ref.txt"), "w") as f:
        f.write("2:3/2:3")
    with open(os.path.join(info, "13ref.txt"), "w") as f:
        f.write("2:3/2:3")
    return ts


def test_make_mask_helper():
    vel = np.ones((4, 4))
    bool_nan = np.zeros((4, 4), bool)
    bool_nan[0, 0] = True
    data_dict = {"bad_index": np.full((4, 4), 5.0, np.float32),
                 "good_index": np.full((4, 4), 0.9, np.float32)}

    # 'lt' semantics: values BELOW the threshold are BAD (e.g. low coherence)
    # good_index = 0.9 below thre 1.0 -> masked
    thre = {"bad_index": 10.0, "good_index": 1.0}
    mask_pt, rates = step15.make_mask(["bad_index", "good_index"], ["gt", "lt"],
                                      data_dict, vel, bool_nan, 15, dict(thre),
                                      auto_adjust=False)
    assert float(np.all(mask_pt)) == 0.0  # every valid pixel masked

    # good_index = 0.9 above thre 0.5 -> kept
    thre = {"bad_index": 10.0, "good_index": 0.5}
    mask_pt, _ = step15.make_mask(["bad_index", "good_index"], ["gt", "lt"],
                                  data_dict, vel, bool_nan, 15, dict(thre),
                                  auto_adjust=False)
    assert float(np.all(mask_pt)) == 1.0

    # auto-adjust: threshold masking ALL pixels gets lifted to ceil(minvalue)
    data2 = {"idx": np.full((4, 4), 7.0, np.float32)}
    thre = {"idx": 1.0}
    step15.make_mask(["idx"], ["gt"], data2, vel, bool_nan, 15, thre,
                     auto_adjust=True, verbose=False)
    assert thre["idx"] >= 7.0


def test_picker_dry_run_clamps_thresholds_to_data_range():
    vel = np.full((LENGTH, WIDTH), 5.0, np.float32)
    bool_nan = np.isnan(vel)
    sample_range = np.linspace(2, 10, LENGTH * WIDTH, dtype=np.float32).reshape(LENGTH, WIDTH)
    data_dict = {nm: sample_range for nm in NAMES}
    thre = {nm: -5.0 for nm in NAMES}
    mask_pt, _ = step15.make_mask(NAMES, GT_LT, data_dict, vel, bool_nan, 64, dict(thre),
                                  auto_adjust=False)
    out = step15.interactive_threshold_picker(
        NAMES, UNITS, GT_LT, dict(thre), data_dict, vel, bool_nan, mask_pt, 64,
        ref12area=(2, 3, 2, 3), ref13area=(2, 3, 2, 3), wait=False)
    assert out is not None
    for nm in NAMES:
        assert out[nm] == pytest.approx(2.0)

    thre = {nm: 15.0 for nm in NAMES}
    out = step15.interactive_threshold_picker(
        NAMES, UNITS, GT_LT, thre, data_dict, vel, bool_nan, mask_pt, 64, wait=False)
    assert all(out[nm] == pytest.approx(10.0) for nm in NAMES)
    assert out['_vmin'] == pytest.approx(5.0)
    assert out['_vmax'] == pytest.approx(6.0)

    thre = {nm: 5.678 for nm in NAMES}
    out = step15.interactive_threshold_picker(
        NAMES, UNITS, GT_LT, thre, data_dict, vel, bool_nan, mask_pt, 64, wait=False)
    for nm in NAMES:
        expected = 6 if nm in {'n_unw', 'n_ifg_noloop', 'n_gap'} else 5.68
        assert out[nm] == pytest.approx(expected)


def test_interactive_threshold_precision():
    assert step15._normalise_interactive_threshold('coh_avg', 0.123456) == 0.12
    for name in ('n_unw', 'n_ifg_noloop', 'n_gap', 'n_gap_merged'):
        assert step15._normalise_interactive_threshold(name, 3.7) == 4
    assert step15._format_interactive_data_limit('coh_avg', 0.123456) == '0.12'
    assert step15._format_interactive_data_limit('n_gap', 3.7) == '4'


def test_ensure_backend_raises_when_none():
    with pytest.raises(Exception) as e:
        step15._ensure_interactive_backend(candidates=["agg"])
    assert "interactive" in str(e.value) or "Usage" in type(e.value).__name__


def test_main_noninteractive_smoke(tmp_path):
    ts = _mk_ts(tmp_path)
    rc = step15.main(["prog", "-t", ts, "--noautoadjust"])
    assert rc in (None, 0)
    assert os.path.exists(os.path.join(ts, "results", "vel.mskd"))
    assert os.path.exists(os.path.join(ts, "results", "mask"))
    assert os.path.exists(os.path.join(ts, "info", "15parameters.txt"))
    mask = np.fromfile(os.path.join(ts, "results", "mask"), np.float32).reshape(LENGTH, WIDTH)
    assert np.nansum(mask) == LENGTH * WIDTH  # all kept with these generous values


def test_main_interactive_fails_cleanly_without_backend(tmp_path, monkeypatch):
    ts = _mk_ts(tmp_path)
    monkeypatch.setenv("LICSBAS_INTERACTIVE_BACKEND", "agg")  # deterministic: not interactive
    rc = step15.main(["prog", "-t", ts, "--interactive", "--noautoadjust"])
    assert rc == 2
    # aborted interactively -> mask / vel.mskd must not have been written yet
    assert not os.path.exists(os.path.join(ts, "results", "vel.mskd"))
