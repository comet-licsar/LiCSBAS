# Changelog — LiCSBAS

### 2026-12-17 (LiCSAtmo atmospheric correction — new optional step 15op, EXPERIMENTAL)
- **New optional step `LiCSBAS15op_licsatmo`** (entry point `licsbas-15op-licsatmo`,
  `licsbas/steps/_15op_licsatmo.py`, `bin/LiCSBAS15op_licsatmo.py` wrapper): an
  ICASAR-based atmospheric correction that runs *between* step 15 and step 16.
  It estimates the turbulent/ionospheric component of the cumulative time series
  (ICASAR ICA + HDBSCAN), removes it, and writes a **corrected** cumulative/velocity
  series out as a new h5 (default `cum_filt_licsatmo.h5`) plus PNGs. It is a parallel
  estimate — it does NOT modify the regular `cum.h5` / `cum_filt.h5`. CLI uses
  **argparse** (like `_02op_phasebias`), not getopt.
- **New `licsatmo` extra** (`pyproject.toml`): the `licsatmo` + `licsalert` packages
  are **git-only** (not on PyPI) and are pulled from the `comet-licsar` remotes,
  together with `scikit-image`/`scikit-learn`. Install with
  `pip install "licsbas[licsatmo]"`. Both are imported **lazily** (inside functions)
  so `-h`, `--dry-run` and `import licsbas` all work without them. Deliberately
  **kept out of `[all]`** so the base `pip install licsbas[all]` stays pip-friendly.
- **Both batch mechanisms wired (rule 9):**
  - python: `licsbas-batch --licsatmo` (+ `--licsatmo-tica`, `--licsatmo-filtered`,
    `--licsatmo-sources`) → `BatchConfig.p15op_*`; emitted in `build_pipeline`
    between steps 15 and 16 (key `"15op"`, `optional=True`).
  - shell: `p15op_licsatmo="y"` + `p15op_*` vars in `batch_LiCSBAS.sh`; the block runs
    only when enabled and `15` is in `[start_step, end_step]`.
- **Step 15op CLI:** `--sica-tica sica|tica`; `--n-pca-start/--n-pca-stop` (ICASAR PCA
  range, default 6/7); `--mask-type licsbas|dem`; `--filtered` (read `cum_filt.h5`);
  `--sources-to-discard` (default automatic); `--downsample-run` (default `1.0` = no
  in-place downsampling, required to avoid destroying the input); `--out-name`
  (default `cum_filt_licsatmo.h5`). Non-blocking: no `plt.show()`; figures saved to PNG.
- **Docs:** `SKILL.md` gained a dedicated "Step 15op — LiCSAtmo" section; the `licsatmo`
  extra is listed under the optional-deps rule; `batch_LiCSBAS.sh` header lists the new
  optional step.

### 2026-12-12 (tophu unwrapper; `--auto_spatial_cum` removed)
- **Tophu integration** (optional `--tophu` in step `LiCSBAS02to05_unwrap.py`):
  tophu (Caltech multi-scale 2-D unwrapper, https://tophu.readthedocs.io) becomes the
  primary unwrapper instead of a direct SNAPHU call, operating on the prepared phase
  (after optional clipping, GACOS correction/removal, Goldstein/ADF filtering, gap-filling).
  - guarded: the step checks tophu is installed FIRST; if missing it CANCELS (exit 2) with
    installation instructions (`git clone https://github.com/opera-adt/tophu` + `conda install
    --file requirements.txt --channel conda-forge` + `pip install --no-deps .`).
  - tophu is an **alternative to `--cascade`**: if both are given, tophu takes precedence and
    cascade is disabled (loud WARNING; double cascading is not recommended/tested).
    Resolution lives in licsar_extra `process_frame`, so all callers behave consistently.
  - requires the goldstein/ADF path; with `--filter gauss` it falls back to SNAPHU with a warning.
  licsar_extra (`python/lics_unwrap.py`): `process_frame(..., use_tophu=False)` threaded through
  `check_and_process_ifg` → `process_ifg[_pair]` → `process_ifg_core`; the direct SNAPHU call is
  replaced by `unwrap_with_tophu(...)`, and the post-unwrap SNAPHU residual pass is suppressed
  (tophu refines coarse→fine itself). New helpers: `check_tophu()` and `unwrap_with_tophu()`.
  Per-tile engine: `isce3.unwrap.SnaphuUnwrap` (unless ICU/PHASS is selected).
  Batch (Rule 9 — both maintained): `batch_LiCSBAS.sh` `p02to05_tophu="y"`; `licsbas/batch.py`
  `BatchConfig.p02to05_tophu=True` + CLI `licsbas-batch --tophu`. Smoke-tested: `-h` OK, and
  `--tophu` without tophu → clean cancel + instructions (end-to-end run pending tophu install).
- **`--auto_spatial_cum` deprecated/REMOVED** (user approval): the cum-epoch semivariogram
  option is gone from step 16 (flag, parse, estimation, usage/help), `batch_LiCSBAS.sh`, and
  `licsbas/batch.py` (`p16_auto_spatial` bool → `--auto_spatial`). `--auto_spatial` (vstd-based,
  σ = R/3 clipped 0.3-5 km) is now the only auto `-s` option. `variogram_lib.
  estimate_spatial_sigma_km` remains as a general semivariogram utility (still tested).
- Tests: 125 passed, 2 skipped (`tests/test_vstd_ref_scale.py` updated to assert the
  removed flag is no longer advertised).

### 2026-12-07 (disabling n_unw_r_thre if nullify_noloops)
- Step 13: when `--nullify_noloops` is active, `n_unw_r_thre` is disabled (so loop-closure
  based nullification does not fight with noloop nullification) (see commit c77187b).

### 2026-07-24 (ref-area robustness, docs, step 16 `--auto_spatial`)
- **Step 14 `--vstd_ref_scale` fixed** (`licsbas/steps/_14_vel_std.py`): the
  block crashed with `NameError: name 'infodir' is not defined` (a latent
  pre-existing bug — `infodir` was never assigned in that module) and the
  exception was swallowed by the block's `except`, so the flag silently did
  nothing. `infodir` is now defined; the pixel size is resolved via
  `_ts_pixel_spacing_m()` (13parameters → adjacent GEOC*/EQA.dem_par fallback,
  loud error otherwise); a `0:0/0:0` ref area now means "no specific ref
  pixel" (auto: median of the lowest 1 %). Verified on the W_LEEDS real-campaign
  TS (`TS_GEOCml1`): spherical fit, range 19.1 km, vstd mean 1.23 → 2.20 mm/yr.
  Regression tests: `tests/test_vstd_ref_scale.py`.
- **Whole-scene ref token `0:0/0:0`** is now accepted by every ref-area reader
  (step 12 `120ref`, step 13 prelim ref, step 16 `read_refarea`, the standalone
  vstd-scaling `parse_refarea`). Previously `0:0/0:0` produced an empty `[0:0]` slice,
  i.e. `All nan in ref area` + ifg removal (the user-reported failure).
- **Step 12 `--nullify_fix_ref` edge case:** if the prelim ref area ends up fully
  nulled in any used ifg, step 12 now prints a prominent `*** WARNING ***` and
  rewrites `info/12ref.txt` to `0:0/0:0` so step 13 searches for its own stable
  point over the whole scene instead of dropping the ifgs.
- **Docs:** `steps/_12_loop_closure.py` and `steps/_13_sb_inv.py` `-h` now carry
  expanded parameter blocks for all nullify/noloop/ref flags (defaults, units,
  `-l` vs `--nullify_threshold`, ori-backup interplay, loud-cancellation wording,
  ref-area precedence + `0:0/0:0`).
- **Step 16 new `--auto_spatial`**: estimate `-s` from the **vstd** layer
  (results/vstd_scaled if present, else vstd): semivariogram range R → σ = R/3,
  clipped 0.3-5 km. Precedence: `-s` explicit > `--auto_spatial` >
  `--auto_spatial_cum` (kept, NOT deprecated). W_LEEDS check: vstd range 19.1 km
  vs cum-5 median 16.9 km (12% diff) → both give σ = 5.00 km; the vstd path is
  deterministic (single 2-D map) and is now the preferred default.
- Tests: `tests/test_refarea_whole_scene.py` (reader expansion + real step 13 run
  with a `0:0/0:0` ref), step 16 `--help` + pipeline tests; full suite
  125 passed, 2 skipped.

### 2026-07-24 (step 13 `--nullify_noloops` bug fix + loud cancellation)
- **BUG FIX (behavior-affecting):** `--nullify_noloops` in step 13 (
  `licsbas/steps/_13_sb_inv.py`) was **silently a no-op**: the per-patch
  noloop nullification was applied with in-place numpy writes inside the
  multiprocessing workers (`q.Pool.map(nullify_noloops_wrapper, ...)`), whose
  modifications are not visible to the parent process. The step printed its
  normal summary while the inversion used the **un-nullified** data
  (inflating `resid_rms`, `vel`, `cum`). Fix: workers now compute their
  row-block, return it, and the parent writes it back.
- **Action for users:** if you ran v3 step 13 with `--nullify_noloops` before
  this fix, re-run step 13 (and downstream steps 14–16) — `resid_rms` and
  friends change.
- `--nullify_noloops` cancellation is no longer silent: the two failure paths
  (oloop-identification data load error; nullify pool error) now print the
  exception + a prominent `***` warning that nullification was skipped, and a
  final summary warning is printed if the step finished with the option
  requested but cancelled (
  "`--nullify_noloops was REQUESTED but CANCELLED` — results computed WITHOUT
  noloop nullification").
- New regression test
  `tests/test_step13_nullify_noloops.py`: synthetic 6-ifg network (3 noloop
  ifgs, spike injected on one); runs step 13 with/without `--nullify_noloops`:
  asserts a non-zero "values dropped" count, noloop ifgs' residual RMS become
  NaN, and the `resid_rms` map differs between the two runs. Full suite:
  121 passed, 2 skipped.

### 2026-12-19 (post-merge cleanups — phase bias + NISAR/python-batch merge)
- Merged upstream `towards-v3` (NISAR data-access, python `licsbas/batch.py`,
  `licsbas/steps`+`licsbas/scripts` split, 59 single-named entry points, new
  tutorials/flowcharts) with the 02op phase bias addition; conflicts resolved
  in `pyproject.toml` (upstream entry points + `licsbas-02op-phasebias`),
  `batch_LiCSBAS.sh` (upstream thin wrapper), `CHANGELOG.md`, `TODONEXT.md`.
  Phase bias now integrated in `licsbas/batch.py` (`--phasebias`), not the
  bash batch script.
- Fixed two latent bugs found by the post-merge mypy/test run: `extras.py`
  error message used `% e` formatting on a string containing `` `%matplotlib` ``
  (would crash with `ValueError` instead of reporting the real error) — now an
  f-string; `batch.py` re-annotated `argv` in the NISAR branch (mypy
  `no-redef` error). `licsbas.extras` (optional `viewer` extras) is now
  tolerated by `test_imports.py` when pygmt is absent.

## [unreleased] — branch `towards-v3`

### 2026-12-04 (bugfix: step 16 standard-path crash)
- **Step 16 (`_16_filt_ts.py`)**: fixed a regression (introduced by the
  semivariogram/interactive-ref commit `aba7a17`) where the standard (non-sbovl)
  run crashed in the “Find stable reference point” block with
  `UnboundLocalError: cannot access local variable 'use_ref15'`. That flag was
  only set inside the `if sbovl:` branch, so the common non-sbovl path never
  defined it. The stable-ref selection now resolves `info/15ref.txt` (chosen via
  step 15 `--interactive`) directly and self-containedly, falling back to the
  min-RMS pixel — so it works for both the sbovl and standard paths. Verified
  with a minimal TS dataset (standard run + `15ref.txt` run both succeed) and
  mypy-clean.

### 2026-12-21 (semivariogram ref-chain + interactive ref + auto spatial)
- **`licsbas/variogram_lib.py`** (new): shared semivariogram core (scipy-only,
  no utm/pyproj) with `scale_ref_effect()` (remove the reference effect from a
  2-D uncertainty map) and `estimate_range_km()` (spatial correlation length of
  a 2-D field).
- `licsbas/scripts/_remove_reference_effect_from_vstd.py` (v1.4): can now start
  from a native TS (``-t TS_GEOCml*``: reads `results/vstd`, grid from
  `13parameters.txt`, ref from `ref_area`); writes `results/vstd_scaled`,
  `vstd_scaled.png` and `info/vstd_scaled_params.txt`; new `--ref x1:x2/y1:y2`,
  `--no-plot`; legacy GeoTIFF path intact.
- Step 14 `--vstd_ref_scale` → `results/vstd_scaled{,_abs}` + params;
  batch: `p14_vstd_ref_scale`.
- Step 15 `--vstd_scaled` → uses `results/vstd_scaled` if present (via
  `swap_to_vstd_scaled`); batch: `p15_vstd_scaled`.
- Step 15 `--interactive`: **left-drag a box on the vel/vel.mskd panel to pick
  the TS ref area** (plain left-mouse drag, same idea as `_plot_ts.py`); live
  black ref box; on Apply → `info/15ref.txt` (`save_refarea_15`).
- Step 16: ref precedence **`15ref.txt > 13ref.txt > 12ref.txt`** (via
  `read_refarea`); the stable point is the 15ref centre (else min-RMS pixel)
  and the area used is written to `16ref.txt`; new `--auto_spatial_cum NUM`
  samples NUM random **cum-layer** epochs, fits a semivariogram to each and
  converts the **median range R** to a Gaussian sigma `= R/3` (clipped 0.3-5
  km) for `-s` (batch: `p16_auto_spatial_cum`).
- All four options mirrored in BOTH batch mechanisms (rule 9). New tests
  `tests/test_vstd_ref_scale.py` (core + script + picker + ref-area parsing +
  range estimate).

### 2026-12-20 (LiCSBAS2-upstream tracking routine - report phase)
NEW (no InSAR code changes this pass): a controlled routine to review the
separate upstream project **LiCSBAS2** (yumorishita/LiCSBAS2) without letting
already-incorporated fixes be forgotten:
- `licsbas/tools/licsbas2_track.py` (read-only; never merges code): caches the
  upstream (shallow clone in `_licsbas2_cache/`), lists commits since the tracked
  baseline, shows diffs, hints the likely v3 file per changed file (case-insensitive),
  records reviews in a local `licsbas2_state.json`.
- `track_licsbas2.sh` wrapper; `LICSBAS2_UPDATES.md` = committed decision log
  (one row per reviewed commit; decisions: already-in-v3 / incorporated / pending /
  skipped); gitignore for the local artifacts.
- NEW skill `.agents/skills/licsbas2-track/SKILL.md`: the protocol - verify each
  upstream commit against v3, **report + recommend before any code change**, user
  approves, then port in v3 style (argparse, tests, both batch files, cite upstream
  sha), record the decision.
- **Round 1 findings** (LiCSBAS2 up to `f0bbc8b`, 2026-11-26): 6 commits already
  in v3 (incl. `2627e50`, `51f09b6`, `98cd3a8`, `fcd0b6d` — the "LiCSBAS2
  backports"), 2 test-only (skipped), and **5 pending user decision**:
  `caf29de` (#185 step-16 unfiltered-cum referencing - real v3 bug, recommend
  adopt) · `ab3f6e5` (#182 step-12 `--keep_ifg_list`) · `f0bbc8b` (#186 atomic
  downloads) · `be6a95f` (#180 step-14 vstd off by default) · `f0bd592`
  (#184 step-16 LSQ time filter) — see LICSBAS2_UPDATES.md.
- Tests: `tests/test_licsbas2_track.py` (6, pure helpers, no network).

### 2026-12-20 (step 15: `--interactive` threshold selection)
`licsbas-15-mask-ts` gains an **optional, experimental `--interactive` mode**:
instead of applying the fixed thresholds, it opens the *mask_ts.png* layout
(`vel.mskd` / `vel` / `mask` + one panel per noise index) in a **live matplotlib
window** with a **threshold slider + live value** per noise index; every change
re-plots the mask, the masked velocity and the index panels. **Apply** continues
with the chosen thresholds, **Cancel** aborts (nothing written). Works in a
terminal with a GUI or in a Jupyter notebook with an event-capable backend
(e.g. `%matplotlib qt`; the module no longer force-overrides the kernel
backend). Not wired into the batch chains (interactive use only). Internals:
mask computation extracted to `make_mask()`; new
`interactive_threshold_picker()` + `_ensure_interactive_backend()` (clear error
when no usable backend). New tests: `tests/test_step15_interactive.py` (5).
Also: SKILL.md now states explicitly that **both batch mechanisms
(`batch_LiCSBAS.sh` + `licsbas/batch.py`) are maintained in parallel**; and the
TS tutorial (`tutorial/tutorial_1.ipynb`, via the master) gets the optional
"interactive mask" cell right after the step-1-5 (mask) cells.
Full suite: **104 passed, 2 skipped**.

### 2026-12-20 (step 12 loop closure: `--sbovl`)
`licsbas-12-loop-closure` now accepts `--sbovl` to run the loop-closure check
on an **SBOVL stack** (`yyyymmdd_yyyymmdd.sbovldiff.adf.mm`, unit **mm**):
- thresholds default to **mm** in that mode (unless the user sets them):
  `-l` -> **50 mm** (was 1.5 rad), `--nullify_threshold` -> **100 mm** (was pi rad);
- no 2pi*n / median debias, no ref-area compensation (only meaningful for rad):
  `loop_ph_avg` / `loop_ph_avg_abs` are the plain (average) absolute loop closure
  error **in mm** (no phase wrapping);
- previews and color bar labels use `mm`; `loop_lib.make_loop_png` gained
  `is_rad=False` (no wrapping, data-based limits); `loop_lib.read_unw_loop_ph`
  gained `suffix=` (default `.unw`);
- with `--nullify_aggressive` the (preliminary) ref area is never nullified.
New tests: `tests/test_step12_sbovl.py` (3). Full suite: **99 passed, 2 skipped**.

### 2026-12-20 (02op_phasebias: start/end from the pair list)
`licsbas-02op-phasebias` now **derives the `start`/`end` acquisition dates
in the generated `config.txt` from the dataset**: the first date of the
*first* pair in `-i` (e.g. first pair `20200505_20210101` → `start=20200505`)
and the last date of the *last* pair (e.g. `20241230_20250120` →
`end=20250120`). Explicit `--start`/`--end` still override; if no
`yyyymmdd_yyyymmdd` entries are found it errors and asks for `--start/--end`.
`main(argv)` now accepts both `["prog", ...]` and `["-i", ...]` calling
conventions. New tests: `tests/test_02op_phasebias.py` (4, stubbed — no
`phasebias` install needed). Full suite: **96 passed, 2 skipped**.

### 2026-12-20 (NISAR step rename + slc.mli.par + “Output files” in -h)
- The NISAR download step is renamed to follow the “01 get geotiff” family
  convention: `licsbas/steps/_01_get_geotiff_nisar.py`, entry point
  `licsbas-01-get-geotiff-nisar`, wrapper `bin/LiCSBAS01_get_geotiff_NISAR.py`
  (next to `LiCSBAS01_get_geotiff.py` / `LiCSBAS01_get_geotiff_ALOS.py`).
  All references (batch, docs, tutorial, examples, tests, SKILL) updated.
- The step now documents the **output data structure** in its docstring
  (`NISAR_GUNW/<frame>/*.h5` + the `GEOC/` GeoTIFF layout of
  `nisar2geoc`), and prints it as an “Output files” section in `-h`
  (RawDescription epilog), like the other step-01 scripts.
- **`licsbas-nisar2geoc` now writes `slc.mli.par`** into `GEOC/`
  (`radar_frequency: <Hz>` for band A/B from `-f`; `center_time` when the
  product provides it). Previously the NISAR route produced no `slc.mli.par`,
  but downstream steps (03 GACOS, 130/132) derive the wavelength from
  `radar_frequency` there — this closes that gap.
- Step rewritten against the real `lisar_extra` API (`lisar_extra` top-level
  `nisar_data` + `lics_proc_tools`, `get_asf_session().get(..., stream=True)`
  streaming, `sizeMB` filter with `--max`); re-runs skip existing products;
  `--dry_run` only reports. Tests stub this API exactly (`tests/test_nisar_step.py`).

### 2026-12-20 (NISAR: GUNW-only + frame handling; portrait flowcharts)
**NISAR data access is now GUNW-only.** LiCSBAS does not use GSLC products, so
GSLC support was **removed entirely** from the NISAR chain: `nisar2geoc -E`
(GSLC for E/N/U + mli), the download step's `-t GUNW|GSLC` / `--gslc` options,
`batch.py`'s `pNISAR_type`/`pNISAR_gslc` and `--nisar-type/--nisar-gslc`, and
`example_4_nisar.py`'s `--type/--gslc`. `licsbas-nisar2geoc` no longer writes an
mli amplitude at all. (`licsbas-asf2geoc` still maps ASF's `*_amp.tif` to
`X.geo.mli.tif` — that is a GeoTIFF product, not a GSLC.)

**NISAR frames (tracks).** A region is covered by several NISAR frames, and each
frame is a self-contained time series (frame id `<line><pass>_<beam>`, e.g.
`018A_01234`, via `nisar_data.get_frameid`). New behaviour:
- `licsbas-01-get-nisar-data` gained **`--list-frames`** (lists the available
  frames + GUNW count per frame, then exits — no download) and **`--frame
  FID[,FID2,...]`** (download only the selected frame(s); unknown ids are
  rejected with the available list).
- `licsbas-nisar2geoc` **warns if the input GUNWs span more than one frame**
  (frames cannot be combined into one time series); help/`-i` doc now say
  explicitly: **one frame per `GEOC/`**.
- `batch.py`: `nisar2geoc` now gets an explicit **`-i`** (it was missing — it
  would have searched CWD); with exactly one selected frame
  (`--nisar-frames` / `pNISAR_frames`) `-i` points at that frame's subfolder.
- **E/N/U are written once**, derived from the **first GUNW's own `radarGrid`**
  metadata (the `earthquake_responder.py` approach — no GSLC needed);
  best-effort (skipped, with a note, if unavailable).

**Flowcharts are portrait now.** `tutorial/make_flowchart.py` defaults to
`rankdir=TB` (top-to-bottom) and `licsbas-batch --flowchart-landscape` was
removed; all four tutorial PNGs were regenerated vertically (`0_licsar.png`,
`0_nisar.png`, `0_sbovl.png`, `1_ts.png`). `licsbas/flowchart.py` still accepts
`rankdir` for opt-in LR layouts.

**Tutorial/docs/tests** — the NISAR tutorial cells now teach the per-frame
workflow (`--list-frames` then `--frame` then `nisar2geoc -i NISAR_GUNW/<frame>`);
`docs/05_nisar.md`, the NISAR flowchart config, `examples/example_4_nisar.py`
(`--frames`/`--outdir`) and the README row were updated accordingly. New tests:
`tests/test_nisar_step.py::test_list_frames_only` and `::test_frame_filter`
(stubbed, no network); `test_nisar_chain` now checks `-i NISAR_GUNW[/<frame>]`
and the `--frame` passthrough. Full suite: **90 passed, 2 skipped**.

**Color bars with units on step-0X/1X preview PNGs.** `plot_lib.make_im_png`
and `make_3im_png` accept a `cbar_label` argument now, and the per-IFG
previews that were colour-blind before (wrapped phase, e.g. the 02/02to05/
03/04/05/12/13/16 `*.png` previews) now render a color bar labelled **`rad`**;
quantity previews got units too (`mm/yr` for velocity, `mm` for intercept/
residual/DEM-err, `mm` for DEM/STC, `coherence` for the coherence maps of
steps 04/12). The step-15 `mask.png` was **not** touched (as requested). Full
suite still green (92 passed, 2 skipped incl. the merged 02op tests).

**Original `batch_LiCSBAS.sh` restored from `main`.** The python thin wrapper
was replaced by the full 856-line shell batch (settings block + step chain),
so **both** batch systems work: the traditional `./batch_LiCSBAS.sh` (calls the
`bin/LiCSBAS*.py` wrappers on PATH) and the v3 python engine
(`licsbas-batch` / `examples/example_*.py`).
### 2026-12-19 (phase bias correction operator — optional 02op step)
- New optional step `LiCSBAS02op_phasebias` (entry point
  `licsbas-02op-phasebias`, `licsbas/steps/_02op_phasebias.py`,
  `bin/LiCSBAS02op_phasebias.py` wrapper): runs the standalone `phasebias`
  package (https://github.com/comet-licsar/InSAR_PhaseBias_Correction,
  tag v1.1.0) — all 5 steps, sequential, with `--dry-run`, `--steps` resume,
  and auto-generated `config.txt`. Clear install guidance when the package
  is missing.
- Python batch: `BatchConfig(do02op_phasebias=True)` (+ `p02op_phasebias_out`,
  `p02op_phasebias_options`) / `licsbas-batch --phasebias`; step 02 then
  reads the corrected stack (`$p02op_phasebias_out/GEOC`).
- Companion repo work (tag v1.1.0): restructured into a pip-installable
  `phasebias` package (`phasebias-01..05` console entry points);
  `updated_previous` merged into `main` (old main preserved as
  `archive/chunk-based-main`); fixes: `np.VisibleDeprecationWarning` removed
  in numpy >= 1.25, unsorted `os.walk` order misaligning coherence/phase
  lists (root cause of step-03 `NoneType` crash), step-03 blocking
  `plt.show()` -> saved PNGs, step-05 no longer requires the
  `.geo.hgt.tif` DEM (falls back to any metadata raster as georeferencing
  template).
- Validated end-to-end on the 082D_05125_020000 test dataset (2017-2021,
  12407 ifgs): 1190 corrected interferograms written (a1=0.537, a2=0.350).

### 2026-12-19 (tutorial & documentation restructure; flowcharts; NISAR batch template)
**Tutorial** — the monolithic `tutorial/tutorial.ipynb` is kept as the *master single-file template*, and four composed tutorials are published from it (`tutorial/build_notebooks.py` re-generates them):
- `tutorial_0.ipynb` — **Module 0, LiCSAR data** (steps `0-1` → `0-5`), **plus a new ``02to05_unwrap`` alternative-route cell** that explains the *re-unwrapping* option (starts from the **wrapped** phase, does the unwrapping itself, and **substitutes steps `0-2` → `0-5`**).
- `tutorial_0_nisar.ipynb` — **Module 0, NISAR data** (experimental): `licsbas-01-get-nisar-data` (ASF search + GUNW/GSLC download) → `licsbas-nisar2geoc` (→ `GEOC/`, shared WGS-84 grid, `baselines`, `metadata.txt`; `--no_iono`/`--no_offsets`/`-D`) → the *same* steps `0-2` → `0-5`. The `licsbas-asf2geoc` (GeoTIFF) alternative is called out.
- `tutorial_0_sbovl.ipynb` — **SBOVNL (SBOI)** chain: steps `0-1` → `1-6` all with `--sbovl` (and the `--sbovl_abs` flavour), incl. the forced `120_choose_reference` and the skipped classic loop-closure `12`.
- `tutorial_1.ipynb` — **Module 1: time series**, steps `11` → `16` + viewers/exports (data-source agnostic; works on any Module-0 output). All four are cross-linked so a Binder session can jump between them in the same session, and each has fresh Binder + Colab badges.
- All four are `nbformat` 4.5 valid and their shared setup cell was smoke-tested on `nbconvert --execute` (idempotent, no hard GDAL/pip install on a ready env).

**Flowcharts** — new **PNG flowcharts**, rendered with Graphviz `dot` (landscape `LR` by default, portrait `TB` for the long SBOVNL chain), shown **just before the first script** of each notebook: `tutorial/0_licsar.png`, `0_nisar.png`, `0_sbovl.png`, `1_ts.png`. Configs live in `tutorial/tutorial_cfg/*.json`; regenerate with `python3 tutorial/make_flowchart.py` (no new Python dep — shells out to `dot`). `licsbas/flowchart.py` gained a `rankdir` argument, **alternative-route styling** (amber node + dashed edge from the divergence point + “(alternative route)” tag) and a `--flowchart-landscape` flag on `licsbas-batch`.

**Batch / docs** — added `examples/example_4_nisar.py`, a ready-to-adapt **NISAR GUNW** batch template (dry-run by default; `--execute` to run; `--gslc`, `--bbox`, `--no-iono/--no-offsets`, `--dem`, `--cc-thre`, …), completing the `standard` / `reunw_02to05` / `sbovl` / `nisar` template set. `README.md` is now minimal (installation detail moved to `docs/01_installation.md`) with a tutorials table (Binder + Colab per notebook); Badge/links point at the `towards-v3` branch until v3 lands on `main`.

**`bin/` wrappers** — the `"DEPRECATED wrapper …"` banner was removed from all 55 `bin/*.py` legacy wrappers (reworded to `"Legacy wrapper for the console entry point …"`); they remain the supported traditional PATH-based CLI.

### 2026-12-19 (backport of 4 LiCSBAS2 bug fixes into the v3 step-02/03 route)
Backported four concrete, low-risk fixes from the `LiCSBAS2` repo (each cited
inline in the code). The 02to05 reunw route was audited and needs **none** of
them (see below). Full suite still green (87 passed, 2 skipped).
- **`_02_ml_prep.py`: uint8 cast of coherence (`2627e50` #169)** — `cc.astype(
  np.uint8)` cast a residual NaN to an integer (undefined behaviour; a
  `RuntimeWarning` on numpy≥1.24). Now `np.clip(np.nan_to_num(cc), 0, 255)
  .astype(np.uint8)`.
- **`_02_ml_prep.py`: `EQA.dem_par` corner (`98cd3a8` #174)** — the grid corner
  `lon_w_g = lon_w_p + dlon/2` used the **unscaled** pixel and got scaled only
  `dlon` afterwards, so for `nlook>1` the corner was off by `(nlook−1)/2`
  original pixels (a `GEOCml{n*}` grid that didn't tile under it). The corner is
  now computed **after** `dlon/dlat` are scaled by `nlook`, at all four sites
  (ifg / sbovl / else / fallback). `EQA.dem_par` is only written when missing,
  so existing `GEOCml*` should be regenerated.
- **`_02_ml_prep.py`: radar frequency (`51f09b6` #173)** — precedence is now
  `--freq` > `radar_freq` in `GEOC/metadata.txt` > Sentinel-1 default, with a
  warning on `--freq`/metadata mismatch and an Hz-range sanity check; an
  existing `slc.mli.par` with a stale `radar_frequency` is updated when `--freq`
  is given. (For Sentinel-1 `5.405e9` the behaviour is unchanged; for L-band
  datasets the frequency is no longer silently wrong.)
- **`_03op_gacos.py`: GACOS resampled grid (`fcd0b6d` #178)** — `gdal.Warp(
  outputBounds=...)` was given the pixel **corners** instead of the **outer
  edges**, shrinking the output grid by one pixel (delays ±0.5 px off at the
  edges, and `no_gacos_ifg.txt` could drop the first image in one pass). Now
  expands by half a pixel. `licsbas-03op-ERA5`'s `gdal.Warp` call already
  passes outer edges and was left unchanged. A `sltd_grid.txt` grid record is
  written so that outputs made on a different grid (by a build with the shrunk
  grid, or before `EQA.dem_par` was fixed) are caught and the user is told to
  remove them, since existing outputs are not re-created — this matters because
  `03op` and `04` leave existing `unw`/`corr` files in place.
- **Audited `_02to05_unwrap.py`**: it needs **none** of the four fixes — it has no
  uint8 `cc` cast, writes no `slc.mli.par`/`EQA.dem_par` corner (those come from
  step 02, now fixed), does no `gdal.Warp` GACOS resampling, and its `--freq` is
  only ever set by the flag (no overwrite bug, unlike step 02). No changes made there.

> **LiCSBAS2 backport status:** the four concrete bug fixes above are now in v3.
> Deferred (features, not bug fixes, to be taken on their own merits): `--keep_ifg_list`,
> optional `04 vstd`/`vstd`/`vel`, 04 LP linear-fit, NISAR sign flip, `sweets2geoc`
> / `align_geoc`.

### 2026-11-12 (NISAR data access — new, optional)
- **Fix `licsar_extra` imports** (so NISAR modules actually load): removed the
  unused `from LiCSAR_misc import *` from `python/nisar_data.py` and made the
  `lics_proc_tools` import fall back to the `licsar_extra` package; added the
  NISAR-only deps (`asf_search, geopandas, shapely, pyproj, h5py, dask, rasterio,
  requests`) to `requirements.txt` and a `licsar_extra[nisar]` extra in `setup.py`.
- **New step `licsbas-01-get-nisar-data`** (`licsbas/steps/_01_get_nisar_data.py`):
  search ASF for NISAR GUNW/GSLC in a LiCSBAS bbox (`-g lon1/lon2/lat1/lat2`) and
  download the `.h5` into per-frame subfolders (via `get_frameid`). Uses the
  `asf_search` session for the download (streamed HTTP, optional ASF
  credentials) — **no shell `wget`**. Supports `--dry_run`; existing files are
  skipped. The classic LiCSAR step `licsbas-get-geotiff` is untouched. Covered by
  `tests/test_nisar_step.py` (stubbed, no network).
- **New tool `licsbas-asf2geoc`** (`licsbas/scripts/_asf2geoc.py`): ported from
  LiCSBAS2 — converts ASF/NIISAR pre-processed GeoTIFF product dirs into a LiCSBAS
  `GEOC/` layout. Only the `LiCSBAS_tools_lib` import was re-targeted to
  `licsbas.tools_lib` (graceful fallback preserved); now exposed as an entry point.
- **New tool `licsbas-nisar2geoc`** (`licsbas/scripts/_nisar2geoc.py`): the NISAR
  analog of `asf2geoc` but for raw NISAR GUNW `.h5`. Applies the
  `earthquake_responder.py` corrections (removes the smooth ionospheric +
  range-offset ramps, a 2-D quadratic ramp unless range-offsets were used, then a
  coherence mask). Uses the **rasterio (`rio`)** WGS-84 conversion of
  `licsar_data.py` (`rio.write_crs` → `rio.to_raster` → `gdalwarp -t_srs EPSG:4326`
  with `COMPRESS=DEFLATE -co PREDICTOR=2 -co TILED=YES`) — not the pure-GDAL warp of
  `asf2geoc`. **All** exported GeoTIFFs (unw/cc of every IFG + top-level E/N/U,
  hgt, mli) are written onto a **single shared WGS-84 grid** (first product defines
  it). Writes a LiCSBAS-standard `baselines` file (per-pair `bperp`, read by
  `io_lib.read_bperp_file`) plus `metadata.txt` (center_time, radar_freq) in the
  `asf2geoc` style. `-E <GSLC.h5>` for E/N/U + mli, `-D` for a DEM; `bin/LiCSBAS_nisar2geoc.py`
  wrapper. Covered by `tests/test_nisar2geoc.py` (stubbed, no HDF5).
- Docs: new `docs/05_nisar.md`; NISAR note + doc-table row in `README.md`.
- Entry points: 79 (added `licsbas-01-get-nisar-data`, `licsbas-asf2geoc`, `licsbas-nisar2geoc`).

### 2026-11-21 (test-suite health + matplotlib 3.10 fix)
- **`tools_lib.get_cmap`**: the legacy `plt.cm.register_cmap('cmocean.ice', ...)`
  rejects dotted names on matplotlib ≥ 3.5 (silently), so `plt.get_cmap()` then
  raised. Now registers via the modern `matplotlib.colormaps.register(..., force=True)`
  (with a legacy fallback) — cmocean / SCM / GMT / colorcet cmaps work again on
  modern matplotlib (fixes `test_colomaps_bundled`).
- **Test-isolation fix** (`tests/test_02to05_plots.py`): the `_deps` fixture
  injected fake `pandas`/`statsmodels`/... into `sys.modules` and never removed them,
  which poisoned xarray (`from pandas.errors import ...`) for every later test. It now
  stubs only genuinely-missing deps and cleans up on teardown.
- **Test-logic fix** (`tests/test_imports.py`): `test_entry_points_exist_and_resolve`
  now guards `returncode != 0` before expecting a “missing optional tool” message
  (so modules that import fine — `EP_OK` — pass even when `licsar_extra` is present).
- Fixed a duplicate-file bug in `lisar2geoc`/download dedup (iterating over the list
  it was just cleared) so product discovery actually works.
- **`tutorial/tutorial.ipynb` first cell**: made it a self-contained, idempotent
  setup cell that detects a missing **GDAL binary stack (`osgeo`, not on PyPI)** and
  installs it from conda-forge (Colab/Binder), then `pip install licsbas[viewer]`,
  and prompts a kernel restart if anything was installed. Previously it only
  `import licsbas` and raised a “please pip install” message, so it failed on
  Google Colab (the Binder equivalent was the `gdal`/`gdal-wheel` environment.yml fix).

### 2026-07-24 (steps/scripts split + entry points)
- **Package layout**: unnumbered utility scripts (cum2vel, disp_img, plot_ts, out2nc,
  profile, contour, ...) moved from `licsbas/steps/` to a new `licsbas/scripts/`
  sub-package; `licsbas/steps/` now holds only the numbered pipeline steps (01-17).
  `bin/` wrappers, `licsbas.batch`, `tests/`, `docs/` and `pyproject.toml` updated.
- **Entry points completed**: previously missing `licsbas-*` console commands added
  (`licsbas-cum2tif`, `licsbas-cum2flt`, `licsbas-cum-clip`, `licsbas-cum-interpolate`,
  `licsbas-cum-plate-motion`, `licsbas-decompose-los`, `licsbas-detect-coreg-error`,
  `licsbas-mask-flt`, `licsbas-profile`, `licsbas-remove-reffx-vstd`, `licsbas-reset-nulls`,
  `licsbas-resid-check`, `licsbas-vel-plate-motion`, `licsbas-check-install`,
  `licsbas-13-sb-inv`, `licsbas-130-remove-noloops`, `licsbas-remove-noloops`).
  Total console entry points: 76.

### 2026-07-24 (batch usability, docs, typo fixes)
- **Workflow templates**: `licsbas.batch` now ships named `BatchConfig` factories
  (`standard`, `reunw_5`, `reunw_10`, `reunw_20`, `sbovl`, `sbovl_abs`) via
  `make_config()` / `list_workflows()`, extensible with `@register_workflow()`;
  CLI: `licsbas-batch --workflow reunw_5 [--nlook ...]` and `--list-workflows`.
- **ERA5 step** (`licsbas/steps/_03op_era5.py`): the STD before/after panel of
  `ERA5_info2.png` no longer requires `seaborn` — new `plot_lib.plot_gacos_info2`
  (matplotlib-native hexbin correlation diagram, shared with the GACOS step).
- **02to05 GACOS correction plots** (`licsbas/steps/_02to05_unwrap.py`): with `--gacos`, the
  chain now also writes the standard LiCSBAS-style per-ifg correction plots
  (`pair.gacos.png` before/after/difference, same `make_3im_png` style as
  `LiCSBAS03op_GACOS.py`) plus `GACOS_info2.png` (STD before/after), built
  post-hoc from the exported `pair.unw` using the same `lics_unwrap` helpers —
  no change to licsar_extra needed. Covered by `tests/test_02to05_plots.py`.
- `tutorial/tutorial_batch.ipynb` restructured around the workflow templates
  (all chains, incl. `reunw_5`, generated via `make_config`, with PNG flowcharts
  and the template registry).
- README: new **Tutorials** section with Binder (logo-badge) + Google Colab
  links for every tutorial notebook; **Documentation** section presents the
  `docs/` pages as a table; `licbas-*` → `licsbas-*` typo fixed in
  `docs/*.md` and `TODONEXT.md`.
- `tests`: entry-point smoke test now reads the repo `pyproject.toml` (single
  source of truth, robust to stale dev installs); tide/iono tests now verify the
  standard `LiCSBAS131_corrections.py` step receives `--tide`/`--iono`.

### Python batch processor (replaces batch_LiCSBAS.sh)
- New `licsbas/batch.py` (CLI: `licsbas-batch`): all settings/flags of
  `batch_LiCSBAS.sh` (standard chain, 02to05 re-unwrapping, sbovl/sbovl_abs,
  optional steps 03-06, eqoffsets, tide/iono/gacos corrections, 120 re-run
  after nullification, ...) are now a python `BatchConfig`;
  steps are executed **in-process** through `licsbas.steps.*` (v3 layout).
- New `licsbas/flowchart.py`: renders any processing chain to a PNG via the
  Graphviz `dot` binary (no new python dependency).
- `batch_LiCSBAS.sh` is now a thin wrapper around `python -m licsbas.batch`.
- New `examples/`: `example_1_standard.py`, `example_2_reunw_02to05.py`,
  `example_3_sbovl.py` — three ready-to-adapt chains, each also writing a
  PNG flowchart of the performed steps.

### Naming fix & tutorial
- The `licbas-*` console aliases (a "licbas" typo in the v3 name set) are now
  unified under `licsbas-*` (e.g. `licsbas-unwrap`, `licsbas-get-geotiff`);
  duplicate aliases dropped → 59 entry points, all `licsbas.*`; smoke test and
  skills/TODO docs updated accordingly.
- New `tutorial/tutorial_batch.ipynb`: walkthrough of **both** batch workflows —
  the python batch (`licsbas.batch.BatchConfig` / `run_batch` / `save_flowchart`)
  and the shell batch (`./batch_LiCSBAS.sh` / `licsbas-batch`), incl. the three
  example chains and PNG flowcharts.
## [3.0.0] — 2026-11-26 (branch `towards-v3`)

**First stable v3 release**: `pip install licsbas` (or from this repo) now works
end-to-end on Python 3.10–3.13. Changes on top of 3.0.0rc1:

### Packaging finalisation
- `LiCSBAS_lib/` shim layer **removed**: legacy *imports* (`import LiCSBAS_meta`)
  are no longer emulated — use `licsbas.meta` etc. Legacy *commands* keep working:
  `bin/` wrappers + `licsbas-*` console entry points (incl. short aliases like
  `licsbas-unwrap`, `licsbas-filt-ts`) + `python -m licsbas.steps.*`.
  `bashrc_LiCSBAS.sh` / `start` now only put `bin/` on `PATH`.
- Dependency audit (AST-based) finalised the hard-dependency list:
  added `beautifulsoup4`, `psutil`, `cmcrameri`, `python-dateutil`, `utm`;
  removed unused pins (`opendata`, `python-snappy`, `tqdm`, `numexpr`…);
  `gdal-wheel` is pulled in automatically on x86_64/aarch64.
- Everything optional now lives in extras: `.[unwrap]` (licsar_extra @ v1.6),
  `.[plot]` (networkx, seaborn), `.[ml]` (scikit-learn), `.[viewer]`
  (pygmt, ipympl, contextily, Pillow), `.[all]`.
  `usgs-libcomcat` (eqoffsets step) is deliberately *not* an extra — its
  dependency chain pulls in `openquake` and a source GDAL build.
  Steps import these lazily and print install guidance when actually needed.
- License declared in PEP 639 form (`license = "GPL-3.0-or-later"`, no more
  build warning); classifiers cleaned.
- Entry points cleaned: 14 broken/stale entries removed (plot-tile, plot-velocity*,
  plot-network-multipolygon, extras, extras-light, meta-as-step), ALOS case fixed.

### Robustness
- Optional imports guarded everywhere: `pygmt` (viewer-only), `sklearn`
  (`131_boi_absolute`, `131_bovl2abs`), `licsar_extra` (`02to05`, `17`),
  `contextily`, `libcomcat` (`get_eqoffsets`); SNAPHU presence is checked at
  run-time in `02to05` only (clear message, no module-level abort).
- `licsbas.extras` (pygmt viewer) raises a helpful ImportError with install
  instructions when viewer extras / system GMT are missing.
- Bugfixes found during finalization: `130_remove_noloops` had two broken
  `.format()` calls (one crashed at runtime with a `TypeError`); four
  `colormaps/*/__init__.py` declared `__all__` as a `set` (now `list`).
- `mypy` baseline: `[tool.mypy]` config + CI job; `mypy licsbas/` passes
  on all 68 source files.

### Testing & CI
- New `tests/test_smoke.py` (29 tests): package imports, all step modules import
  without optional deps, all declared entry points resolve to a callable `main()`.
- New `.github/workflows/ci.yml`: smoke job (py3.10–3.13 matrix) + viewer job
  (installs system `gmt`, verifies pygmt extras).

### Tutorial & Binder
- Two notebooks in `tutorial/`: `tutorial.ipynb` (pygmt viewer via
  `licsbas.extras`) and `tutorial_bash-compatible.ipynb`
  (`licsbas-*` CLI + pygmt-free `pylight_plot_interactive`), plus an
  alternative viewer cell in both; `%matplotlib widget` (ipympl) for
  interactive plots.
- Binder: `postBuild` unchanged (downloads tutorial data);
  `apt.txt` now includes `gmt`; `install_complete.sh` rewritten for v3.
- README updated (install, extras table, new binder/colab links).

## [3.0.0rc1] — 2026-11-16 (branch `towards-v3`)

First **v3 release candidate**: LiCSBAS is now a proper, pip-installable Python package.

### Packaging (big news)
- New `licsbas` package: `licsbas.{meta, tools_lib, io_lib, loop_lib, inv_lib,
  plot_lib, extras, extras_light}`, `licsbas.steps` (all 53 steps),
  `licsbas.colormaps` (bundled cmocean / GMT / SCM / colorcet fallback data +
  `extract_cmaps_*.sh`).
- `pip install .` installs the package **and** the whole backwards-compatibility
  layer, so the traditional workflow keeps working:
  - legacy top-level imports: `import LiCSBAS_meta`, `LiCSBAS_tools_lib`,
    `LiCSBAS_extras_light`, ... now resolve to the real `licsbas.*` modules
    (61 shims under `LiCSBAS_lib/_shims/`);
  - 53 console entry points: `licsbas-01-get-geotiff` … `licsbas-14-vel-std`,
    `licsbas-check-install`, `licsbas-plot-ts`, ...;
  - legacy `LiCSBAS*.py` commands stay available as thin `bin/` wrappers, and
    `bashrc_LiCSBAS.sh` + `batch_LiCSBAS.sh` continue to work unchanged.
- Single source of truth for dependencies: `pyproject.toml`
  (required: astropy, beautifulsoup4, h5py, matplotlib, networkx, numpy,
  pandas, Pillow, psutil, requests, rioxarray, scikit-learn, seaborn, scipy,
  shapely, statsmodels, utm, xarray, cmcrameri, ipympl, pygmt).
  Conda-only / system packages (gdal, snaphu, contextily, ...) are **not**
  pip dependencies.
- Optional extras: `pip install .[unwrap]` (licsar_extra: GPU unwrapping in
  `02to05`, corrections in `131_corrections`, absolute azimuth-offset steps),
  `.[comcat]` (usgs-libcomcat, `LiCSBAS_get_eqoffsets` only), `.[all]`.

### Robustness / maintenance
- `LiCSBAS131_bovl2abs` (and its WIP companion `_131_boi_absolute`): guarded
  the optional `daz_lib_licsar` import; fixed a pre-existing syntax error.
- `_17_plot_corrections`, `_02to05_unwrap`, `_131_corrections`, `_131_bo*`:
  optional `licsar_extra` imports are now guarded with clear install guidance.
- All 9 interactive steps got a proper `def main()` (console-script friendly);
  removed a buggy double-`__main__` guard that broke entry-point invocations.
- `tools_lib.plot_vel_tif`: fixed invalid regex escapes (`invalid escape
  sequence '\d'` warnings) and added a `cum_abs` fallback lookup.
- Matplotlib now uses `Agg` unless interactive drawing is requested
  (fixes `libpng error: Invalid WIL2 chunk` / missing-display errors in
  headless batch runs).
- Versioning: `licsbas.__version__` (3.0.0rc1) is the single source
  (`LiCSBAS_meta.ver` stays in sync); scripts report `ver{version}` in `--help`.
- Repository hygiene: `.gitignore` cleaned, `.idea/` untracked,
  `LiCSBAS_lib/` now contains only the compatibility shims.

### Compatibility
- Everything from 1.x continues to work: old import names, `bin/*.py` scripts,
  `batch_LiCSBAS.sh`, `bashrc_LiCSBAS.sh`, matplotlib `cm_*` color maps.
- Shims are transitional and will be removed in a future major release
  (importing them is safe for now; no DeprecationWarning spam added on purpose).

### Known limitations
- GDAL must come from conda/OS (not pip-installable); documented in README.
- `LiCSBAS_get_eqoffsets` still hard-exits without `usgs-libcomcat` by design.
- A few optional dependencies (e.g. `sklearn` for RANSAC paths) are detected at
  import time per step; install the extras if you use those steps.

History of 1.x releases: see git history and the `dev` branch tags
(v1.15 → 2024/11).
