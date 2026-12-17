---
name: licsbas
description: Work with the LiCSBAS InSAR time-series package (v3, pip package `licsbas`). Use when installing, running, debugging, or extending LiCSBAS steps, writing batch scripts/workflows, adding NISAR data access, or building/editing the tutorial notebooks & flowcharts.
---

# LiCSBAS v3 — agent guide

Branch: `towards-v3` (v3 is NOT on `main` yet — raw.githubusercontent / Colab /
README badge links must use the `towards-v3` branch until the v3 release).

## Repo layout
- `licsbas/` — the Python package:
  - `licsbas/{meta,tools_lib,io_lib,loop_lib,inv_lib,plot_lib,extras,extras_light}.py`
  - `licsbas/steps/_NN_*.py` — ~56 step modules, each `def main()` +
    `if __name__ == "__main__"` guard (runnable via `python -m licsbas.steps.<stem>`)
    + the NISAR access step `licsbas/steps/_01_get_geotiff_nisar.py`.
  - `licsbas/scripts/` — heavy *script* steps (not per-IFG steps):
    `_asf2geoc.py` (ASF GeoTIFF → `GEOC/`), `_nisar2geoc.py` (NISAR GUNW `.h5` →
    `GEOC/`: iono + range-offset removal, coherence mask, rasterio/rioxarray
    WGS-84 export on **one shared grid**, `baselines` + `metadata.txt`).
  - `licsbas/batch.py` — python batch engine: `BatchConfig` (dataclass),
    `build_pipeline()`, `run_batch(cfg, dry_run)`, `save_flowchart(cfg, png,
    rankdir=...)`, workflow registry `@register_workflow(name, desc)` with
    workflows **`standard`, `reunw_5`, `sbovl`, `sbovl_abs`, `nisar`** —
    `licsbas-batch --list-workflows`, `--workflow <name>`, `--check-only`,
    `--flowchart x.png` (portrait PNG by default). CLI convenience flags include
    `--reunw` and **`--tophu`** (02to05 tophu unwrapper; see the tophu section
    below).
  - `licsbas/flowchart.py` — Graphviz `dot` (subprocess; **no python
    `graphviz` dep**): `FlowStep(name,details,active,phase,note,alt)`,
    `render_flowchart(steps, out_png, title=..., rankdir=...)`. `rankdir` is
    `"TB"` (default) or `"LR"` (landscape). `alt=True` → amber node + dashed
    edge from the first node of the previous phase + "(alternative route)" tag.
    In-phase steps cluster into subgraphs; inactive steps render grey with
    "(optional - switched off)".
  - `licsbas/colormaps/` — bundled Scientific Colour Maps.
- `bin/` — thin legacy wrappers (`LiCSBAS*.py`, also `LiCSBAS_asf2geoc.py`,
  `LiCSBAS_nisar2geoc.py`, `LiCSBAS01_get_geotiff_NISAR.py`); import the module and
  call `main()`. **Preserve** `bin/` and `bashrc_LiCSBAS.sh` (user requirement).
- `examples/` — dry-run batch templates that also write a PNG flowchart:
  `example_1_standard.py`, `example_2_reunw_02to05.py`, `example_3_sbovl.py`,
  `example_4_nisar.py` (`--bbox`, `--frames 018A_01234`, `--execute`, …).
- `batch_LiCSBAS.sh` — **original shell batch script (restored from `main`)**;
  the python batch engine is `licsbas-batch` / `examples/*.py`.
  **Both batch mechanisms are maintained in parallel** (user requirement): keep
  BOTH working, and when the chain changes (new step, new flag, renamed step),
  update BOTH the shell script and the python engine (`licsbas/batch.py`) at the
  same time.
- `docs/` — wiki pages ported to local markdown, v3 naming:
  `01_installation.md` (incl. v1→v3), `02_workflow.md`, `03_visualization.md`,
  `04_other_tools.md`, `05_nisar.md` (NISAR access), `file_structure.md`,
  `links.md`. README is the *short* front page: it links to docs/ + tutorials.
- `tutorial/` — see "Tutorials & flowcharts" below.
- `tests/` — pytest; `test_smoke.py` (entry points etc.), `test_batch.py`,
  `test_02to05_plots.py`, `test_nisar_step.py`, `test_nisar2geoc.py`
  (stubbed, no network/HDF5), `test_imports.py`. Env to test in:
  `~/micromamba/envs/insar/bin/python` (py3.12). **Run:
  `~/micromamba/envs/insar/bin/python -m pytest tests/ -q`** (87 passed, 2 skipped
  after the 2026-12-19 backports).

## Hard rules (v3.0.0)
1. **Optional deps are optional.** `licsar_extra` (`unwrap`/`nisar` extras),
   `pygmt`, `ipympl`, `contextily`, `Pillow`, `networkx`, `seaborn`,
   `scikit-learn`, `usgs-libcomcat`, the git-only `licsatmo` + `licsalert`
   packages (`licsatmo` extra), and the NISAR stack
   (`asf_search`, `h5py`, `rasterio`, `rioxarray`, `xarray`, `dask`, `pyproj`,
   `statsmodels`) are extras (`unwrap`, `nisar`, `viewer`, `plot`, `ml`,
   `licsatmo`) or manual installs (libcomcat). Any module-level import of them
   must be inside `try/except` or inside a function, with a helpful error
   (`pip install 'licsbas[<extra>]'`) raised only at runtime use. NISAR modules
   are imported lazily (`_get_nds()` in `_01_get_geotiff_nisar`, `_nd` in
   `_nisar2geoc`) so `-h` works without the extras.
2. **No module-level `sys.exit()`** in step files (breaks `importlib` discovery).
3. **SNAPHU** is a system binary, checked lazily in `_02to05_unwrap` only.
4. **GDAL** (`osgeo`) is a hard dependency — `gdal-wheel` is a pip dep on
   x86_64/aarch64; otherwise from the system/conda.
5. Entry points live only in `pyproject.toml` `[project.scripts]`, all named
   `licsbas-*` (the `licbas-*` spelling was a typo — never reintroduce it).
   Every target must be an existing module with a callable `main()`.
   New NISAR/ASF entry points: `licsbas-01-get-geotiff-nisar`, `licsbas-nisar2geoc`,
   `licsbas-asf2geoc`.
6. License is PEP 639: `license = "GPL-3.0-or-later"` (no `License ::` classifier).
7. `bin/` wrappers are **supported legacy CLI** (user requirement — never remove). The
  `"DEPRECATED"` banner has been removed from all 55 `bin/*.py` (docstring now
  says `"Legacy wrapper for the console entry point \u0060\u0060…\u0060\u0060"`); do not re-add it.
8. GeoTIFF writing uses `TIFF_OPTIONS = ["COMPRESS=DEFLATE","PREDICTOR=2",
   "TILED=YES"]` (see `io_lib`); float32 unw, uint8 cc (clip NaN → 0..255).
9. **Both batch mechanisms are maintained in parallel (user requirement).** The
   original shell script `batch_LiCSBAS.sh` AND the python engine
   (`licsbas/batch.py` / `licsbas-batch` / `examples/*.py`) are both supported
   and must keep working. Any chain change (new step, new flag, rename) must be
   mirrored in BOTH scripts; test the shell one with `bash -n` and a `--help`-style
   run, the python one through the test suite / `--check-only`.

## LiCSBAS2 backports (done 2026-12-19 — do not regress)
Applied to the **standard** step-02/03 route, each cited inline in the code
(see CHANGELOG 2026-12-19): `_02_ml_prep` uint8-cc NaN cast
(`2627e50`), `EQA.dem_par` corner computed *after* dlon/dlat nlook scaling
(`98cd3a8`, 4 sites), radar_freq precedence `--freq` > `metadata.txt` > default
+ Hz sanity + stale-par update (`51f09b6`); `_03op_gacos` `gdal.Warp`
`outputBounds` = outer edges (±½px) + `sltd_grid.txt` grid check & mismatch
detection (`fcd0b6d`). **The 02to05 route was audited and needs none of them.**
`EQA.dem_par` is only written when missing ⇒ stale `GEOCml*` outputs should be
regenerated after an upgrade.
**New upstream activity: use the `licsbas2-track` skill** (routine: `./track_licsbas2.sh` +
decision log `.dev_notes/LICSBAS2_UPDATES.md`) — report/recommend first, code only after the
user approves which LiCSBAS2 commits to incorporate.

## Velocity uncertainty & reference selection (v3, 2026-12)
- **`licsbas/variogram_lib.py`** — semivariogram core (scipy only; no utm/pyproj):
  spherical/exponential/linear fit of "uncertainty vs distance from reference".
  `scale_ref_effect(data, xres_m, yres_m)` removes the reference effect of a 2-D
  uncertainty map; `estimate_range_km(data, xres_m, yres_m)` returns the spatial
  correlation length of a 2-D field (velocity). Distances use the on-the-ground
  pixel size (m); ref defaults to the median of the lowest 1 % of the map.
- `licsbas-remove-reference-effect-from-vstd` — standalone script, works on a
  GeoTIFF **or** a native TS (`-t TS_GEOCml*`: reads `results/vstd`, grid from
  `info/13parameters.txt`, ref from `ref_area` or `--ref x1:x2/y1:y2`; writes
  `results/vstd_scaled[, .png]` + `info/vstd_scaled_params.txt`; `--no-plot`).
- Step 14 `--vstd_ref_scale` → `results/vstd_scaled{,_abs}` + params
  (batch: `p14_vstd_ref_scale` / `p14_vstd_ref_scale="y"`).
- Step 15 `--vstd_scaled` → uses `results/vstd_scaled` if present
- Step 16 `--auto_spatial` (added 2026-12-05; cleaned 2026-12-12): estimate `-s` from **vstd**
  (reference-effect already removed when `results/vstd_scaled` exists, else `results/vstd`):
  semivariogram range R → σ = R/3, clipped 0.3-5 km. Precedence: explicit `-s` >
  `--auto_spatial`. Validated on the W_LEEDS real-campaign TS: vstd range **19.1 km** →
  σ **5.00 km** (the removed cum-epoch variant gave 16.9 km median → the same 5.00 km);
  the vstd path is deterministic (single 2-D map, no random epoch sampling) and is THE
  auto option. **2026-12-12: `--auto_spatial_cum NUM` was deprecated/REMOVED** from step 16
  (flag, parse, estimation, usage/help), from `batch_LiCSBAS.sh` (`p16_auto_spatial` "y")
  and from `licsbas/batch.py` (`p16_auto_spatial=True`). The general utility
  `variogram_lib.estimate_spatial_sigma_km` remains for library users (still tested in
  `tests/test_vstd_ref_scale.py`).
- Step 14 `--vstd_ref_scale` fixed 2026-07-24: `NameError(infodir)` was silently
  swallowed by the block's `except` (the original bug). `infodir` is now defined;
  pixel size is resolved from `13parameters.txt` with a robust fallback
  (`_ts_pixel_spacing_m`: adjacent GEOC*/EQA.dem_par); `0:0/0:0` ref = auto
  ref-pixel (median of lowest 1 %), consistent with the whole-scene token.
  Regression test: `tests/test_vstd_ref_scale.py`.
  (`swap_to_vstd_scaled`); batch `p15_vstd_scaled`.
- **Interactive ref pick (step 15 `--interactive`)**: left-drag a box on the
  vel / vel.mskd panel → live black ref box + ref-area text; on **Apply** the
  chosen area is saved to `info/15ref.txt` (`save_refarea_15`, format
  `x1:x2/y1:y2`).
- Step 16: ref precedence **`15ref.txt > 13ref.txt > 12ref.txt`**
  (`read_refarea`); the stable point is the 15ref centre (or min-RMS pixel
  otherwise) and the area actually used is always written to `16ref.txt`.
  `--auto_spatial_cum NUM` (REMOVED 2026-12-12 — superseded by the vstd-based
  `--auto_spatial`; it sampled NUM random **cum-layer** epochs, fitted a
  semivariogram to each and used median range R → σ = R/3, clipped 0.3-5 km; it
  is no longer exposed in step 16, the batch engine or the shell batch script).
- **Rule 9 applies**: all options exist in `batch_LiCSBAS.sh`
  (`p14_vstd_ref_scale`, `p15_vstd_scaled`, `p16_auto_spatial`)
  AND in `licsbas/batch.py` (`BatchConfig.p14_vstd_ref_scale`, `p15_vstd_scaled`,
  `p16_auto_spatial`). Tests: `tests/test_vstd_ref_scale.py`.

## Tophu unwrapper (02to05 `--tophu`, added 2026-12-12)
- **Purpose:** use the *tophu* multi-scale 2-D phase-unwrapping framework (Caltech,
  https://tophu.readthedocs.io) as the **primary** unwrapper of the `02to05_unwrap`
  step, instead of a direct SNAPHU call. TopHu operates on the fully prepared phase
  (after optional clipping, GACOS correction/removal, Goldstein/ADF filtering and
  gap-filling) and performs its own coarse→fine multi-scale cascade. It is an
  **alternative to `--cascade`**, not an add-on.
- **Optional + guarded:** `--tophu` defaults OFF. The step checks, before any
  processing, that tophu is importable (`unw.check_tophu()`); if it is not, the step
  **cancels (exit code 2)** and prints installation instructions
  (`git clone https://github.com/opera-adt/tophu`; `conda install --file requirements.txt
  --channel conda-forge`; `pip install --no-deps .`). Tophu is NOT on PyPI.
- **Cascade precedence:** `--tophu` and `--cascade` are alternatives. If both are
  given, tophu takes precedence and **cascade is disabled** (a clear WARNING is
  printed); running both would perform *double cascading*, which is not
  recommended/tested. This resolution lives in `licsar_extra` `process_frame`, so all
  callers behave consistently.
- **Filter requirement:** tothu runs in the Goldstein/ADF path (the LiCSBAS default).
  With `--filter gauss` the run **falls back to SNAPHU with a warning** (the ADF/Goldstein
  consistence path that topu builds on is not used).
- **Integration point (licsar_extra):** `python/lics_unwrap.py` `process_frame(...,
  use_tophu=False)` → threaded through `check_and_process_ifg` → `process_ifg` /
  `process_ifg_pair` → `process_ifg_core`. In the core, when `use_tophu` is set the
  direct `unwrap_np(...)` SNAPHU call is replaced by `unwrap_with_tophu(...)` (GeoTIFF via
  rasterio + `tophu.multiscale_unwrap`), and the post-unwrap SNAPHU residual pass is
  suppressed (topu already refines coarse→fine). `check_tophu()`/`unwrap_with_tophu()`
  are new helpers in `licsar_extra`. `unwrap_with_tophu` uses `isce3.unwrap.SnaphuUnwrap`
  as the per-tile engine unless ICU/PHASS is selected.
- **CLI + batch (both maintained, Rule 9):**
  - step `LiCSBAS02to05_unwrap.py --tophu` (see its `-h`);
  - `batch_LiCSBAS.sh`: `p02to05_tophu="y"` (adds `--tophu` when the 02to05 route runs);
  - `licsbas/batch.py`: `BatchConfig.p02to05_tophu=True` (adds `--tophu`) and a CLI
    `licsbas-batch --tophu` convenience flag.

## Step 13 `--nullify_noloops` (bug fix 2026-07-24)
- **BUG (fixed):** v3 step 13 nulled noloop ifgs with in-place numpy writes inside
  multiprocessing workers; those modifications are NOT visible to the parent
  process, so `--nullify_noloops` was **silently a no-op** (`resid_rms`/`vel`/`cum`
  computed on un-nullified data, normal-looking summary). Workers now RETURN their
  nulled row-block and the parent writes it back. **If you ran v3 step 13 with
  `--nullify_noloops` before this fix: re-run step 13 + downstream 14-16.**
- Cancellation is now loud: both failure paths print the exception + a `***` warning
  that nullification was skipped, and a final banner prints
  "`--nullify_noloops was REQUESTED but CANCELLED` — results computed WITHOUT
  noloop nullification" if the step ended in that state.
- Regression test: `tests/test_step13_nullify_noloops.py` (synthetic 6-ifg network,
  3 noloop ifgs incl. a spiking one; asserts non-zero "values dropped", noloop
  ifgs' residual RMS → NaN, `resid_rms` differs between the two runs).

## Whole-scene ref token `0:0/0:0` + step 12 ref-nulled fallback (2026-07-24)
- **Step 12 `--nullify_fix_ref` edge case:** it aligns loop phase to the MAJOR
  connected component. If the prelim ref point is in a minor component its area can
  end up fully nulled → step 13 would then drop those ifgs with 'All nan in ref area'.
  **Fix:** after the nullification section, step 12 checks whether the prelim ref area
  is fully NULLIFIED in any used ifg; if so it prints a prominent `*** WARNING ... ***`
  and **rewrites `info/12ref.txt` to the whole-scene token `0:0/0:0`** (step 13 then
  searches for its own stable point over the whole scene). Skipped if 12ref is already
  that token (idempotent on re-run). `--nullify_aggressive` already protects the ref
  area (never nullified); the new fallback is complementary and independent.
- **`0:0/0:0` = "the whole scene"** is now accepted by every ref-area reader:
  step 12 (120ref), step 13 (prelim ref — previously an empty `[0:0]` slice → 'All nan
  in ref area' + crash), step 16 `read_refarea` (15ref/13ref/12ref precedence), and the
  standalone vstd-scaling script `parse_refarea` (→ scene centre when a shape is known).
- **Docs (Task 3):** `steps/_12_loop_closure.py` and `steps/_13_sb_inv.py` `-h` now carry
  an expanded "Nullification" / "Noloop ifg nullification" / "Reference area" parameter
  block (defaults, unit semantics, `-l` vs `--nullify_threshold`, ori-backup interplay,
  cancellation banner wording, ref-area precedence + `0:0/0:0` token).
- Test: `tests/test_refarea_whole_scene.py` (step16 reader expansion, script centre, real
  step-13 run with a `0:0/0:0` ref file → 'using the WHOLE SCENE', no 'All nan in ref area').

## Step 15op — LiCSAtmo atmospheric correction (EXPERIMENTAL, optional)
- **What it is:** a standalone, ICASAR-based atmospheric correction step that
  runs *between* step 15 and step 16 (optional, off by default). It estimates the
  turbulent/ionospheric (atmospheric) component of the cumulative time series with
  ICASAR (independent-component analysis + HDBSCAN clustering), removes it, and writes
  a corrected cumulative/velocity series out as a **new h5** (default
  `cum_filt_licsatmo.h5`) plus PNGs. It is a *parallel* estimate — it does not modify
  the regular `cum.h5` / `cum_filt.h5`.
- **Entry point:** `licsbas-15op-licsatmo` (module `licsbas.steps._15op_licsatmo`,
  `bin/LiCSBAS15op_licsatmo.py`). CLI uses **argparse** (like `_02op_phasebias`), not
  getopt.
- **Dependencies (EXPERIMENTAL, git-only):** the `licsatmo` + `licsalert` packages are
  NOT on PyPI — install with `pip install "licsbas[licsatmo]"` (pulls them from the
  `comet-licsar` git remotes + `scikit-image`/`scikit-learn`). Both are imported
  **lazily inside functions** so `-h`/`--dry-run` and `import licsbas` work without them
  (rule 1). A working **GDAL** install is a hard requirement (LiCSAlert uses it).
- **Batch wiring (both systems, rule 9):**
  - python: `--licsatmo` (enable), `--licsatmo-tica`, `--licsatmo-filtered`,
    `--licsatmo-sources` → `BatchConfig.p15op_licsatmo` etc.; emitted in
    `build_pipeline` between step 15 and 16 (key `"15op"`), `optional=True`.
  - shell: `p15op_licsatmo="y"` + `p15op_*` vars in `batch_LiCSBAS.sh`; the block
    runs only when `p15op_licsatmo == "y"` and `15` is in `[start_step, end_step]`.
- **Key semantics:** `--sica-tica sica|tica`; `--n-pca-start/--n-pca-stop` (ICASAR PCA
  component range, default 6/7); `--mask-type licsbas|dem`; `--filtered` reads
  `cum_filt.h5` instead of `cum.h5`; `--sources-to-discard` (comma/space list, default
  automatic); `--downsample-run` (default `1.0` = no in-place downsampling, which is
  required to avoid destroying the input); `--out-name` (default
  `cum_filt_licsatmo.h5`). Non-blocking: no `plt.show()`; figures are saved to PNG.
- **Not in `[all]`:** the `licsatmo` extra is deliberately kept out of `all` so the base
  `pip install licsbas[all]` stays pip-friendly (git-only deps + heavy stack).

## NISAR data access (optional, experimental)
- `licsbas-01-get-geotiff-nisar`: ASF bbox search + streamed download of NISAR
  CSL2 **GUNW `.h5`** (LiCSBAS uses GUNW only — **GSLC is not used at all**)
  into per-frame subfolders. **`--frame FID[,FID2,...]`** restricts to selected
  frames; **`--list-frames`** lists the available frames + GUNW count per frame
  and exits (no download). Frame id = `<line><pass>_<beam>` (e.g. `018A_01234`),
  from `nisar_data.get_frameid`. Uses `licsar_extra.nisar_data` (lazy). No shell
  `wget`.
- `licsbas-nisar2geoc`: **one frame per GEOC** (frames/tracks cannot be
  combined; it warns if the input GUNWs span >1 frame). Removes smooth
  ionospheric ramp and the range-offset ramp *before* export (per
  `earthquake_responder.py`), applies coherence mask, writes `unw/cc` per IFG,
  **`X.geo.E/N/U.tif` once, from the first GUNW's own `radarGrid` metadata**,
  `+ hgt` with `-D`, one shared WGS-84 grid (first IFG defines it; later ones
  re-registered), writes **`slc.mli.par`** (`radar_frequency` [Hz] from
  `-f`; `center_time` when the product provides it — downstream 03/130/132
  derive the wavelength from it), standard **`baselines`** (4-col) and
  `metadata.txt`.
  `-i <frame_folder>`, `-t cc_thre`, `-f A|B`, `--no_iono/--no_offsets/
  --no_deramp_quad`, `-D`, `--dry_run`.
- `licsbas-asf2geoc`: ASF pre-exported GeoTIFF (unw/cc/E/N/U/hgt/mli) → `GEOC/`
  (the alternate entry to the same layout).
- Docs: `docs/05_nisar.md`; tutorial: `tutorial/tutorial_0_nisar.ipynb`;
  batch: `nisar` workflow + `examples/example_4_nisar.py`.
- `licsar_extra` (separate repo, `comet-licsar/licsar_extra`, `main` branch —
  keep it in sync with the NISAR extras) provides `nisar_data` + helpers.

## Conventions
- Steps: argparse in `main()`, keep `main()` importable; batch engine calls
  steps in-process via `importlib` (`build_pipeline` → list of
  `(module, argv)`), or run `licsbas-<name>` on `PATH`.
- Error style for missing optional deps:
  `raise RuntimeError(f"Step X needs package Y — install with: pip install 'licsbas[extra]'")`
- Keep `.dev_notes/STATUS.md` / `.dev_notes/TODONEXT.md` / `CHANGELOG.md` updated in long sessions
  (they are the compaction-safe progress log for this repo).
- Release: tag `v3.x.y`, GitHub release, then `pip` users get it via
  `pip install git+https://github.com/comet-licsar/LiCSBAS.git@v3.x.y`.
  **When v3 lands on `main`**, switch all `towards-v3` branch refs in
  README.md + `tutorial/build_notebooks.py` (`BRANCH=`) back to `main`/`HEAD`.

## Tutorials & flowcharts (restructured 2026-12-19)
- `tutorial/tutorial.ipynb` = **master single-file template** (marked as such in
  its title cell). The published tutorials are **composed from it** by
  `python3 tutorial/build_notebooks.py` →
  - `tutorial_0.ipynb` (LiCSAR step-0\*, **incl. the `02to05` alternative-route
    cell** after step 0-2),
  - `tutorial_0_nisar.ipynb`, `tutorial_0_sbovl.ipynb`, `tutorial_1.ipynb`
    (time series 11→16 + viewers).
  All cross-linked (relative links open in the same Binder session) with fresh
  Binder + Colab badges; each is nbformat 4.5 valid.
- **Flowcharts** (`licsbas/flowchart.py` + `tutorial/make_flowchart.py`):
  **portrait (TB)** PNGs from JSON configs in `tutorial/tutorial_cfg/*.json`,
  shown just before the first script. `rankdir` TB (default) / LR (opt-in in a
  config); `alt` styling for the 02to05 route. Regenerate:
  `python3 tutorial/make_flowchart.py [name]`. The four PNGs live in
  `tutorial/` (they are `git add -f`-ed; `*.png` is git-ignored).

## Real campaign test data (W_LEEDS)
Canonical real-data TS for validating steps 12-16 (C-band, Leeds area, 2022-2024):
- **`/home/espi/W_LEEDS/licsbas_test/`** — `GEOC`, `GEOCml1`, `GACOS`,
  **`TS_GEOCml1`** (grid 292 x 348 px, pixel 84.2 x 110.9 m, cum.h5 with 60 ifgs
  at the TS root; `results/` has vel/vstd/mask/etc.), `GEOC.MLI`, logs.
- Established reference results there (for regression sanity): vstd semivariogram
  range 19.1 km; cum-5 median range 16.9 km; both -> `-s` sigma 5.00 km
  (clipped); velocity STD of the ref effect scales ~1.23 -> ~2.20 mm (mm/yr).
- **Handle with care:** this is a live user dataset. Before running any
  state-changing step on it, back up `results/`, `16filt_*`, `info/16parameters.txt`
  and restore afterwards (done with `rsync -a --delete` in the 2026-07-24 session).
- Other real stacks nearby: `/home/espi/W_LEEDS/sbovls/112A_09051_071616/TS_GEOCml20/`
  (sbovl TS with cum.h5).

## Install / test commands
```bash
# clean venv check
python -m venv /tmp/v3test && /tmp/v3test/bin/pip install -U pip
/tmp/v3test/bin/pip install "/path/to/LiCSBAS[all]"
/tmp/v3test/bin/python -m pytest tests/ -q          # must pass w/o optional extras too
/tmp/v3test/bin/python -m build                     # sdist+wheel, no PEP 639 warnings
# in-repo dev env (recommended)
~/micromamba/envs/insar/bin/python -m pytest tests/ -q
~/micromamba/envs/insar/bin/python tutorial/build_notebooks.py
~/micromamba/envs/insar/bin/python tutorial/make_flowchart.py
~/micromamba/envs/insar/bin/licsbas-batch --list-workflows
```
