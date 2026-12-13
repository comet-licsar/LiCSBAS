"""Tests for the reference-effect (semivariogram) vstd scaling.

Covers:
  - licsbas.variogram_lib core (fit quality on a synthetic profile)
  - the `licsbas-remove-reference-effect-from-vstd` script in TS-native mode
  - step 15's swap_to_vstd_scaled name remapping
"""
import os
import subprocess
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from licsbas import variogram_lib as vg  # noqa: E402
from licsbas.scripts import _remove_reference_effect_from_vstd as sc  # noqa: E402
from licsbas.steps import _15_mask_ts as step15  # noqa: E402


def _synthetic_ts(tsadir, seed=0):
    W, L = 40, 30
    os.makedirs(os.path.join(tsadir, "results"), exist_ok=True)
    os.makedirs(os.path.join(tsadir, "info"), exist_ok=True)
    yy, xx = np.mgrid[0:L, 0:W]
    d = np.hypot(xx - 15, yy - 10) * 0.03  # km at 30 m/px
    rng = np.random.RandomState(seed)
    vstd = (0.2 + 1.0 * (1 - np.exp(-3 * d / 8.0)) + rng.normal(0, 0.02, (L, W))).astype(np.float32)
    vstd.tofile(os.path.join(tsadir, "results", "vstd"))
    with open(os.path.join(tsadir, "info", "13parameters.txt"), "w") as f:
        f.write("range_samples:  %d\n" % W)
        f.write("azimuth_lines:  %d\n" % L)
        f.write("pixel_spacing_r: 30.00 m\n")
        f.write("pixel_spacing_a: 30.00 m\n")
        f.write("ref_area:       15:16/10:11\n")
    return vstd


def test_core_recovers_synthetic_profile(tmp_path):
    tsad = str(tmp_path / "TS_GEOCml5")
    vstd = _synthetic_ts(tsad)
    res = vg.scale_ref_effect(vstd, 30.0, 30.0, ref_px=(10, 15), verbose=False)
    # reference recovered within 2 px
    assert abs(res["ref_px"][0] - 10) <= 2 and abs(res["ref_px"][1] - 15) <= 2
    # nugget near the input intercept (~0.2)
    assert 0.1 < res["nugget"] < 0.45
    # far pixels scaled up (model(d) < sill)
    scaled = res["scaled"]
    assert np.nanmax(scaled) > np.nanmax(vstd) * 1.0


def test_script_ts_mode_writes_outputs(tmp_path, capsys):
    tsad = str(tmp_path / "TS_GEOCml5")
    vstd = _synthetic_ts(tsad)
    rc = sc.main(["prog", "-t", tsad, "--no-plot"])
    assert rc == 0
    out = np.fromfile(os.path.join(tsad, "results", "vstd_scaled"), np.float32).reshape(30, 40)
    assert out.shape == vstd.shape
    assert np.isfinite(out).sum() > 0.99 * vstd.size
    parfile = os.path.join(tsad, "info", "vstd_scaled_params.txt")
    assert os.path.exists(parfile)
    assert any(m in open(parfile).read() for m in ("spherical", "exponential", "linear"))


def test_swap_to_vstd_scaled(tmp_path):
    names = ['coh_avg', 'n_unw', 'vstd', 'maxTlen']
    # not requested -> unchanged
    assert step15.swap_to_vstd_scaled(names, str(tmp_path), False) == names
    # requested but missing -> unchanged (warning printed)
    assert step15.swap_to_vstd_scaled(names, str(tmp_path), True) == names
    # requested and present -> swapped
    open(str(tmp_path / "vstd_scaled"), "w").write("x")
    got = step15.swap_to_vstd_scaled(names, str(tmp_path), True)
    assert got == ['coh_avg', 'n_unw', 'vstd_scaled', 'maxTlen']


# ---------------------------------------------------------------- Phase C/D
def test_refarea_read_parse(tmp_path, monkeypatch):
    """step 16 read_refarea + step 15 save_refarea_15 round-trip."""
    f = tmp_path / "15ref.txt"
    from licsbas.steps import _16_filt_ts as step16
    step15.save_refarea_15((6327, 6330, 3384, 3387), str(tmp_path))
    assert step16.read_refarea(str(tmp_path / "15ref.txt")) == [6327, 6330, 3384, 3387]


def test_picker_returns_initial_refarea():
    """--interactive picker: left-drag state + initial ref area are exposed."""
    import matplotlib
    matplotlib.use("Agg")
    L, W = 12, 16
    rng = np.random.RandomState(0)
    vel = (rng.normal(0, 5, (L, W))).astype(np.float32)
    names = ['n_gap', 'stc']
    g = np.ones((L, W), np.float32) * 3.0
    g[0, 0] = np.nan  # a few invalid pixels only
    data_dict = {'n_gap': g, 'stc': (rng.random((L, W)) * 10).astype(np.float32)}
    bool_nan = np.isnan(g)
    res = step15.interactive_threshold_picker(
        names, ['', 'mm'], ['gt', 'gt'], {'n_gap': 3, 'stc': 12}, data_dict, vel, bool_nan,
        np.ones(L * W, bool), L * W, ref13area=(5, 8, 3, 5), wait=False)
    assert res['_refarea'] == (5, 8, 3, 5)


def test_estimate_range_km_smoke():
    """semivariogram range estimation returns a sane positive range."""
    rng = np.random.RandomState(1)
    L, W = 60, 80
    yy, xx = np.mgrid[0:L, 0:W]
    data = np.zeros((L, W))
    for _ in range(30):
        r0, c0 = rng.randint(0, L), rng.randint(0, W)
        data += rng.normal(0, 5) * np.exp(-((yy - r0) ** 2 + (xx - c0) ** 2) / (2 * 6.0 ** 2))
    data = data + rng.normal(0, 0.5, (L, W))
    res = vg.estimate_range_km(data, 100.0, 100.0)
    assert 0.2 <= res['range_km'] <= 25.0
    assert res['model'] in ('spherical', 'exponential', 'linear')
    # deterministic
    res2 = vg.estimate_range_km(data, 100.0, 100.0)
    assert res2['range_km'] == res['range_km']


def test_estimate_spatial_sigma_km():
    """General semivariogram library utility (median range over sampled epochs -> sigma = R/3 (clipped))
    - still available to users of licsbas.variogram_lib even though the
    step-16 ``--auto_spatial_cum`` CLI flag was removed (--auto_spatial is
    the recommended way)."""
    def blob(seed):
        rng = np.random.RandomState(seed)
        L, W = 80, 100
        yy, xx = np.mgrid[0:L, 0:W]
        d = np.zeros((L, W))
        for _ in range(35):
            r0, c0 = rng.randint(0, L), rng.randint(0, W)
            d += rng.normal(0, 5) * np.exp(-((yy - r0) ** 2 + (xx - c0) ** 2) / (2 * 6.0 ** 2))
        return (d + rng.normal(0, 0.5, (L, W))).astype(np.float32)

    eps = [blob(i) for i in (1, 2, 3, 4, 5)]
    st = vg.estimate_spatial_sigma_km(eps, 100.0, 100.0, n_epochs=5)
    assert len(st['epochs']) == 5 and len(st['ranges_km']) == 5
    assert st['median_range_km'] > 0.05
    # sigma must be the clipped R/3, NOT the raw range
    expected = min(max(st['median_range_km'] / 3.0, 0.3), 5.0)
    assert abs(st['sigma_km'] - expected) < 0.011
    assert 0.3 <= st['sigma_km'] <= 5.0
    # deterministic (seeded)
    assert vg.estimate_spatial_sigma_km(eps, 100.0, 100.0, n_epochs=5) == st
    # fewer epochs than available epochs requested
    st3 = vg.estimate_spatial_sigma_km(eps, 100.0, 100.0, n_epochs=3)
    assert len(st3['epochs']) == 3


def test_step16_help_lists_auto_spatial_flag():
    """Wiring smoke: step 16 exposes the recommended ``--auto_spatial`` flag,
    and the now-removed ``--auto_spatial_cum`` is gone (superseded by the
    vstd-based --auto_spatial); the vstd estimation pipeline yields a
    valid sigma within the 0.3-5 km clip."""
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    r = subprocess.run([sys.executable, os.path.join(root, 'licsbas', 'steps', '_16_filt_ts.py'), '-h'],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
    assert r.returncode == 0
    assert '--auto_spatial' in r.stdout
    # the removed flag must no longer be advertised
    assert '--auto_spatial_cum' not in r.stdout

    # the vstd -> sigma pipeline itself (same math step 16 --auto_spatial uses)
    import numpy as np
    from licsbas import variogram_lib as vg
    rng = np.random.RandomState(0)
    L = W = 60
    base = np.ones((L, W))
    for f, amp in ((2, 4.0), (5, 2.0)):
        X, Y = np.meshgrid(np.linspace(0, 1, W), np.linspace(0, 1, L))
        base += amp * np.cos(2 * np.pi * f * X) * np.cos(2 * np.pi * f * Y)
    base += 0.1 * rng.randn(L, W)
    res = vg.scale_ref_effect(base, 100.0, 100.0)
    sigma = min(5.0, max(0.3, res['range_km'] / 3.0))
    assert 0.3 <= sigma <= 5.0
    assert 'range_km' in res and res['range_km'] > 0
