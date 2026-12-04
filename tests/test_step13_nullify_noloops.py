"""Regression test for --nullify_noloops in step 13.

This guards a real regression that used to exist: the noloop-nullification
was applied with in-place numpy writes inside multiprocessing workers, whose
modifications are NOT visible to the parent process. The run *looked* like it
nullified noloop ifgs (and printed a "0 values dropped" style summary) while
the inversion actually used the un-nullified data.

Test strategy: build a tiny synthetic TS with a network in which several ifgs
belong to no closed triangle ("noloop ifgs"), one of them carrying a strong
spike. Run step 13 (a) without and (b) with --nullify_noloops and verify:
  - with nullify: a NON-ZERO number of values are reported dropped,
  - the noloop ifgs' residual RMS becomes NaN (they are excluded),
  - the other residuals change vs. the non-nullified run.
"""
import numpy as np
import os
import subprocess
import sys

STEP = os.path.normpath(os.path.join(os.path.dirname(__file__), '..', 'licsbas', 'steps', '_13_sb_inv.py'))


def _build_ts(root):
    ifgdir = os.path.join(root, 'GEOCml5')
    ts = os.path.join(root, 'TS_GEOCml5')
    os.makedirs(ifgdir, exist_ok=True)
    os.makedirs(os.path.join(ts, 'results'), exist_ok=True)
    os.makedirs(os.path.join(ts, 'info'), exist_ok=True)
    for name in ('11bad_ifg.txt', '12bad_ifg.txt', '120bad_ifg.txt'):
        open(os.path.join(ts, 'info', name), 'w').close()
    open(os.path.join(ts, 'info', 'ref.txt'), 'w').write('49:51/49:51\n')
    open(os.path.join(ifgdir, 'slc.mli.par'), 'w').write(
        "source_program LiCSBAS_test\n"
        "range_pixel_spacing 13.0\n"
        "azim_pixel_spacing 21.0\n"
        "range_samples 100\n"
        "azimuth_lines 100\n"
        "radar_frequency 5.405e9\n")
    open(os.path.join(ifgdir, 'EQA.dem_par'), 'w').write(
        "width 100\nnlines 100\n"
        "post_lat 53.800\npost_lon -1.550\n"
        "corner_lat 53.801\ncorner_lon -1.551\n"
        "ellipsoid_ra 6378137.0\nellipsoid_reciprocal_flattening 298.257223563\n")
    # Network: triangle (d0,d1,d2) + chain to d4. Noloop ifgs (no closed triangle):
    #   20160121_20160401, 20160210_20160302, 20160302_20160401.
    dates = ["20160101", "20160121", "20160210", "20160302", "20160401"]
    pairs = [(0, 1), (1, 2), (0, 2), (2, 3), (3, 4), (1, 4)]
    L = W = 100
    noloop_ifg = "20160121_20160401"
    for (a, b) in pairs:
        ifgd = dates[a] + "_" + dates[b]
        d = os.path.join(ifgdir, ifgd)
        os.makedirs(d, exist_ok=True)
        rng = np.random.RandomState(int(ifgd[:4]) + 13)
        amp = 3.0 + (a * 3 + b)
        x = rng.rand(L, W) * amp
        unw = (np.sin(np.linspace(0, 3.5, L, endpoint=False))[:, None] *
               np.sin(np.linspace(0, 3.5, W, endpoint=False))[None, :] * x).astype(np.float32)
        if ifgd == noloop_ifg:
            unw[40:60, 40:60] += 300.0
        unw[[0, 1], [5, 6]] = 0.0
        unw.tofile(os.path.join(d, ifgd + ".unw"))
    return ifgdir, ts


def _run(ifgdir, extra=(), cwd='.'):
    root = os.path.abspath('..') if os.path.basename(os.getcwd()) == 'tests' else os.getcwd()
    cmd = [sys.executable, STEP, '-d', ifgdir, '--input_units', 'mm',
           '--nopngs', '--mem_size', '100', '--n_unw_r_thre', '0.5'] + list(extra)
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=os.path.dirname(os.path.dirname(STEP)))
    return r


def _resid_map(ts):
    a = np.fromfile(os.path.join(ts, 'results', 'resid_rms'), np.float32).reshape(100, 100)
    return a


def _rmss(ts):
    out = {}
    with open(os.path.join(ts, 'info', '13resid.txt')) as f:
        for line in f:
            parts = line.split()
            if len(parts) == 2:
                out[parts[0]] = parts[1]
    return out


def test_nullify_noloops_applied_and_visible(tmp_path):
    ifgdir, ts = _build_ts(str(tmp_path))

    # Run A: no nullify
    rA = _run(ifgdir)
    assert rA.returncode == 0, rA.stdout + rA.stderr
    rmsA = _resid_map(ts)
    rAmap = _rmss(ts)
    # the noloop ifg carries the spike (finite residual in the no-nullify run)
    assert abs(float(rAmap['20160121_20160401'])) > 1.0

    # Run B: with nullify
    for f in os.listdir(os.path.join(ts, 'results')):
        os.remove(os.path.join(ts, 'results', f))
    incdir = os.path.join(ts, '13increment')
    if os.path.isdir(incdir):
        for f in os.listdir(incdir):
            os.remove(os.path.join(incdir, f))
    os.remove(os.path.join(ts, 'info', '13resid.txt'))

    rB = _run(ifgdir, ('--nullify_noloops',))
    assert rB.returncode == 0, rB.stdout + rB.stderr
    # The fix under test: a NON-ZERO count of values must be reported dropped
    dropped_found = None
    for line in rB.stdout.splitlines():
        if 'values dropped after noloop_ifg masking' in line:
            dropped_found = line
            break
    assert dropped_found is not None, "no 'values dropped' summary line found"
    dropped = dropped_found.strip().split('/')[0]
    assert dropped.isdigit() and int(dropped) > 0, "expected non-zero dropped count, got: " + dropped_found

    rmsB = _resid_map(ts)
    rBmap = _rmss(ts)
    # noloop ifgs are nulled -> their residual RMS is NaN
    assert rBmap.get('20160121_20160401') == 'nan'
    assert rBmap.get('20160210_20160302') == 'nan'
    assert rBmap.get('20160302_20160401') == 'nan'
    # loop ifgs still have a (smaller) residual
    assert float(rBmap['20160101_20160210']) < float(rAmap['20160101_20160210'])
    assert not np.allclose(rmsA, rmsB, equal_nan=True)
