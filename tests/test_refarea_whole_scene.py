"""Whole-scene reference-area token '0:0/0:0'.

Step 12 may rewrite 12ref.txt to the whole-scene token '0:0/0:0' when its
prelim reference area gets fully nulled (e.g. ref in a minor connected
component with --nullify_fix_ref). Every ref-area reader (steps 12-16 and the
standalone vstd-scaling script) must accept that token as 'the whole scene'
instead of an empty [0:0] slice.
"""
import os
import sys

sys.path.insert(0, os.path.normpath(os.path.join(os.path.dirname(__file__), '..', 'licsbas', 'steps')))
sys.path.insert(0, os.path.normpath(os.path.join(os.path.dirname(__file__), '..', 'licsbas', 'scripts')))
sys.path.insert(0, os.path.normpath(os.path.dirname(__file__)))

import test_step13_nullify_noloops as nb


def test_step16_read_refarea_expands_whole_scene(tmp_path):
    import _16_filt_ts as s16
    f = tmp_path / '12ref.txt'
    f.write_text('0:0/0:0\n')
    assert s16.read_refarea(str(f), width=100, length=200) == [0, 100, 0, 200]
    # a real box passes through unchanged
    f.write_text('10:20/30:40\n')
    assert s16.read_refarea(str(f), width=100, length=200) == [10, 20, 30, 40]


def test_script_parse_refarea_whole_scene():
    import _remove_reference_effect_from_vstd as script
    # 0:0/0:0 with shape -> scene centre
    assert script.parse_refarea('0:0/0:0', h=8, w=4) == (4, 2)
    # normal box unchanged
    assert script.parse_refarea('10:20/30:40', h=80, w=100) == (35, 15)


def test_step13_accepts_whole_scene_token(tmp_path):
    """Step 13 must accept a '0:0/0:0' ref file (previously an empty slice ->
    'All nan in ref area' removal + crash)."""
    ifgdir, ts = nb._build_ts(str(tmp_path))
    with open(os.path.join(ts, 'info', 'ref.txt'), 'w') as f:
        f.write('0:0/0:0\n')
    r = nb._run(ifgdir, ('--nullify_noloops',))
    assert r.returncode == 0, r.stdout + r.stderr
    assert 'using the WHOLE SCENE' in r.stdout
    assert 'All nan in ref area' not in r.stdout
