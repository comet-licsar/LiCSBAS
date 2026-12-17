#!/usr/bin/env python3
"""
LiCSAtmo atmospheric correction (step 15op, optional, EXPERIMENTAL)
====================================================================

Separates volcanic deformation from the tropospheric (APS) signal in a
LiCSBAS cumulative displacement time series, using the LiCSAtmo pipeline
(https://github.com/comet-licsar/LiCSAtmo), which is built on the ICASAR
independent-component analysis engine (a sub-package of LiCSAlert).

Pipeline (replicated here so the corrected series can be written to HDF5,
which the standalone LiCSAtmo script does not do):

  1. Import the LiCSBAS time series (``TS_*/cum.h5`` or ``cum_filt.h5``)
     via LiCSAlert's ``LiCSBAS_to_LiCSAlert`` (mm -> m, referenced to the
     LiCSBAS ``refarea``, masks from ``results/mask`` + ``results/hgt``).
  2. Apply the consistent spatial mask to the masked time series.
  3. Mean-centre in time and space (``licsatmo_preprocessing``).
  4. Run ICASAR to find independent spatial sources and time courses.
  5. Discard the source(s) correlated with the topography/atmosphere.
  6. Reconstruct the deformation-only ("corrected") cumulative series.
  7. Estimate the atmosphere = original - corrected.
  8. Write both, plus metadata (and optionally the independent components),
     to an HDF5 file in LiCSBAS cum.h5 schema.

Output (default ``<TSdir>/cum_filt_licsatmo.h5``):

  cum         corrected (deformation-only) cumulative displacement [mm]
  licsatmo    estimated atmosphere (original - corrected)           [mm]
  vel, vconst line-of-sight velocity [mm/yr] and intercept [mm]
  imdates     acquisition dates (yyyymmdd ints, from input cum.h5)
  gap, bperp  copied from input cum.h5 (if present)
  corner_lat/lon, post_lat/lon   georeferencing (from input cum.h5)
  mask        1 = valid pixel, 0 = masked (2D)
  dt_cum      years since first epoch
  IC          (optional, --store-components) spatial independent-component
              maps [mm], shape (n_sources, ny, nx)

The independent components are MULTI-COMPONENT: ICASAR finds N spatial
sources and N time courses.  The reported "atmosphere" is the single
residual series (original minus the deformation-only reconstruction).

Requires (git-only packages, NOT on PyPI; must be importable in this
environment)::

    pip install git+https://github.com/comet-licsar/LiCSAlert.git
    pip install git+https://github.com/comet-licsar/LiCSAtmo.git

The input frame must contain ``TS_*/cum.h5`` (with a ``refarea`` dataset),
``TS_*/results/hgt`` and ``TS_*/results/mask``.  A working GDAL install is
required (LiCSAlert hard dependency).

=====
Usage
=====

    LiCSBAS15op_licsatmo.py -t <TSdir> [options]

 -t TSdir            The TS_ time-series directory (required)

Options:
 --location NAME      Volcano/name label (default: parent dir basename)
 --workdir DIR        Working dir for ICASAR cache (default: <TSdir>/<location>)
 --out-dir DIR        Output dir for the h5 (default: <TSdir>)
 --out-name NAME      Output h5 filename (default: cum_filt_licsatmo.h5)
 --sica-tica {sica,tica}  Inversion mode (default: sica)
 --n-pca-start N      First PCA component evaluated by ICASAR (default: 6)
 --n-pca-stop N       Last PCA component evaluated by ICASAR (default: 7)
 --mask-type {licsbas,dem}  Mask type (default: licsbas)
 --filtered           Read cum_filt.h5 instead of cum.h5
 --sources-to-discard "0,2"  Source indices to discard (default: automatic)
 --store-components   Also write the IC spatial maps dataset
 --downsample-run F   Spatial downsampling factor for the run (default: 1.0)
 --downsample-plot F  Spatial downsampling factor for plots (default: 1.0)
 --date-start DATE    First acquisition date to use (optional)
 --date-end DATE      Last acquisition date to use (optional)
 --crop-pixels "x1:x2/y1:y2"  Optional spatial crop (default: none)
 --no-aux             Skip ICASAR auxiliary figures/data
 --dry-run            Print the configuration, then exit
 --help
"""
import argparse
import os
import pathlib
import sys


def parse_args(argv=None):
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-t", "--tsdir", required=True,
                    help="The TS_ time-series directory (required)")
    ap.add_argument("--location", default=None,
                    help="Volcano/name label (default: parent dir basename)")
    ap.add_argument("--workdir", default=None,
                    help="Working dir for ICASAR cache (default: <TSdir>/<location>)")
    ap.add_argument("--out-dir", default=None,
                    help="Output dir for the h5 (default: <TSdir>)")
    ap.add_argument("--out-name", default="cum_filt_licsatmo.h5",
                    help="Output h5 filename (default: cum_filt_licsatmo.h5)")
    ap.add_argument("--sica-tica", default="sica", choices=["sica", "tica"],
                    help="Inversion mode (default: sica)")
    ap.add_argument("--n-pca-start", type=int, default=6,
                    help="First PCA component evaluated by ICASAR (default: 6)")
    ap.add_argument("--n-pca-stop", type=int, default=7,
                    help="Last PCA component evaluated by ICASAR (default: 7)")
    ap.add_argument("--mask-type", default="licsbas",
                    choices=["licsbas", "dem"], help="Mask type (default: licsbas)")
    ap.add_argument("--filtered", action="store_true",
                    help="Read cum_filt.h5 instead of cum.h5")
    ap.add_argument("--sources-to-discard", dest="sources_to_discard", default=None,
                    help='Source indices to discard, e.g. "0,2" (default: automatic)')
    ap.add_argument("--store-components", action="store_true",
                    help="Also write the IC spatial maps dataset")
    ap.add_argument("--downsample-run", type=float, default=1.0,
                    help="Spatial downsampling factor for the run (default: 1.0)")
    ap.add_argument("--downsample-plot", type=float, default=1.0,
                    help="Spatial downsampling factor for plots (default: 1.0)")
    ap.add_argument("--date-start", default=None, help="First acquisition date (optional)")
    ap.add_argument("--date-end", default=None, help="Last acquisition date (optional)")
    ap.add_argument("--crop-pixels", default=None,
                    help='Optional spatial crop "x1:x2/y1:y2" (default: none)')
    ap.add_argument("--no-aux", dest="no_aux", action="store_true",
                    help="Skip ICASAR auxiliary figures/data")
    ap.add_argument("--dry-run", action="store_true",
                    help="Print the configuration, then exit")
    return ap.parse_args(argv)


def _parse_crop_pixels(s):
    if s is None:
        return None
    x_part, y_part = s.split("/")
    x1, x2 = [int(v) for v in x_part.split(":")]
    y1, y2 = [int(v) for v in y_part.split(":")]
    return (x1, x2, y1, y2)


def _run_pipeline(args):
    """Run the LiCSAtmo pipeline; return corrected/atmosphere arrays (mm,
    nan at masked pixels), the 2D valid mask, and metadata."""
    import copy
    import numpy as np

    # LiCSAlert's LiCSBAS_to_LiCSAlert is called with figures=True, but the
    # figure blocks are gated on crop_pixels.  With no crop (headless-safe)
    # force the Agg backend so any incidental matplotlib import is non-GUI.
    if args.crop_pixels is None:
        os.environ.setdefault("MPLBACKEND", "Agg")

    # --- lazy imports: licsatmo + licsalert are git-only packages ---
    try:
        from licsatmo.data_importing import import_insar_data
        from licsatmo.licsatmo import licsatmo_preprocessing
        from licsatmo.aux import r2_to_r3, r3_to_r2
        from licsalert.licsalert import (
            load_or_create_ICASAR_results,
            licsalert_date_obj,
            bss_components_inversion_per_epoch,
            bss_components_inversion,
        )
        from licsalert.temporal import calculate_all_temporal_info
    except ImportError as e:
        raise ImportError(
            "LiCSAtmo/LiCSAlert are required for step 15op but are not "
            "importable in this environment.  Install them, e.g.:\n"
            "  pip install git+https://github.com/comet-licsar/LiCSAlert.git\n"
            "  pip install git+https://github.com/comet-licsar/LiCSAtmo.git\n"
            f"(original error: {e})"
        ) from e

    tsdir = pathlib.Path(args.tsdir).resolve()
    frame_dir = tsdir.parent
    location = args.location or frame_dir.name
    location_dir = pathlib.Path(args.workdir or (tsdir / location)).resolve()
    location_dir.mkdir(parents=True, exist_ok=True)

    # --- settings ---
    licsalert_settings = {
        "figure_type": "none",
        "downsample_run": args.downsample_run,
        "downsample_plot": args.downsample_plot,
    }
    icasar_settings = {
        "sica_tica": args.sica_tica,
        "n_pca_comp_start": args.n_pca_start,
        "n_pca_comp_stop": args.n_pca_stop,
        "ifgs_format": "inc" if args.sica_tica == "sica" else "cum",
        "bootstrapping_param": (200, 0),
        "hdbscan_param": (35, 10),
        "tsne_param": (30, 12),
        "ica_param": (1e-4, 150),
        "max_n_all_ifgs": 1000,
        "figures": "none",
    }
    licsbas_settings = {
        "mask_type": args.mask_type,
        "filtered": args.filtered,
        "crop_pixels": _parse_crop_pixels(args.crop_pixels),
        "date_start": args.date_start,
        "date_end": args.date_end,
    }

    print(f"LiCSAtmo correction (EXPERIMENTAL)")
    print(f"  TS dir        : {tsdir}")
    print(f"  frame dir     : {frame_dir}")
    print(f"  location      : {location}")
    print(f"  workdir       : {location_dir}")
    print(f"  mode          : {args.sica_tica} "
          f"(n_pca {args.n_pca_start}-{args.n_pca_stop})")
    print(f"  mask_type     : {args.mask_type}, filtered={args.filtered}")

    # --- 1: import LiCSBAS time series (mm -> m, referenced to refarea) ---
    displacement_r3, tbaseline_info = import_insar_data(
        location,
        location_dir,
        location,
        licsalert_settings,
        icasar_settings,
        licsbas_settings,
        None,          # licsbas_jasmin_dir
        frame_dir,     # licsbas_dir (parent containing TS_*)
        None,          # alignsar_dc
        None,          # data_as_arg
    )

    # --- 2: apply the consistent spatial mask to the masked time series ---
    displacement_r3['cum_ma'].mask = np.repeat(
        displacement_r3['mask'][np.newaxis,],
        repeats=displacement_r3['cum_ma'].shape[0],
        axis=0
    )

    # --- 3: mean-centre in time and space ---
    displacement_r3 = licsatmo_preprocessing(
        displacement_r3,
        tbaseline_info,
        icasar_settings["sica_tica"],
        licsalert_settings["downsample_run"],
        licsalert_settings["downsample_plot"],
    )

    # --- 4: temporal baselines + baseline_end ---
    tbaseline_info = calculate_all_temporal_info(tbaseline_info)
    baseline_end = licsalert_date_obj(
        tbaseline_info['acq_dates'][-1],
        tbaseline_info['acq_dates'],
    )

    # --- 5: build the ICASAR input dict ---
    displacement_r2_ica = {
        'lons_mg': displacement_r3['lons_mg'],
        'lats_mg': displacement_r3['lats_mg'],
        'dem': displacement_r3['dem'],
    }
    r2_data = r3_to_r2(displacement_r3['cum_ma'].original)
    ifgs_cum = r2_data['ifgs']
    displacement_r2_ica['mask'] = r2_data['mask']
    displacement_r2_ica['cumulative'] = ifgs_cum
    displacement_r2_ica['incremental'] = np.diff(ifgs_cum, axis=0)
    tbaseline_info_ica = copy.deepcopy(tbaseline_info)

    if icasar_settings["sica_tica"] == "sica" and \
            displacement_r2_ica["incremental"].shape[1] < \
            icasar_settings["n_pca_comp_start"]:
        raise Exception(
            "Fewer valid pixels than principal components requested - "
            "very few coherent pixels in the scene.")

    # --- 6: ICASAR (with cache) ---
    try:
        icasar_files = [f.name for f in os.scandir(
            location_dir / "ICASAR_results")]
    except (FileNotFoundError, OSError):
        icasar_files = []
    if "ICASAR_results.pkl" in icasar_files:
        run_icasar = False
        print("\nExisting ICASAR results found - not recalculating. Delete "
              "ICASAR_results.pkl to force a re-run.\n")
    else:
        run_icasar = True
    print("Running ICASAR (this can be slow)...")
    (icasar_sources, mask_icasar, ics_labels, tcs) = \
        load_or_create_ICASAR_results(
            run_icasar,
            displacement_r2_ica,
            tbaseline_info_ica,
            baseline_end,
            location_dir / "ICASAR_results",
            icasar_settings,
        )

    # --- 7: cumulative time courses + source selection ---
    ctcs = np.vstack((
        np.zeros((1, tcs.shape[1])),
        np.cumsum(tcs, axis=0),
    ))
    if args.sources_to_discard is not None:
        src_ns = [int(x) for x in
                  args.sources_to_discard.replace(",", " ").split()]
    else:
        src_ns = [int(np.where(ics_labels['labels'][:, 1] == 1)[0][0])]
    print("Sources selected to be discarded (atmosphere/topography):", src_ns)

    # --- 8: aux figures/data (non-blocking, optional) ---
    if not args.no_aux:
        try:
            from licsalert.plotting import LiCSAlert_aux_figures
            from licsalert.data_exporting import save_licsalert_aux_data
            LiCSAlert_aux_figures(location_dir, icasar_sources,
                                  displacement_r3['dem'], mask_icasar)
            save_licsalert_aux_data(location_dir, displacement_r3,
                                    tbaseline_info, icasar_settings["sica_tica"])
        except Exception as e:  # non-fatal diagnostics
            print(f"WARNING: ICASAR auxiliary figures/data failed "
                  f"(non-fatal): {e}")

    # --- 9: reconstruction (SICA or TICA) ---
    if icasar_settings["sica_tica"] == "sica":
        tcs_c, d_hat, d_resid = bss_components_inversion_per_epoch(
            icasar_sources,
            mask_icasar,
            displacement_r3['cum_ma'].mean_centered.space,
            cumulative=False,
        )
        A_corrected = tcs_c
        S_corrected = icasar_sources
        for src_n in sorted(src_ns, reverse=True):
            A_corrected = np.delete(A_corrected, src_n, axis=1)
            S_corrected = np.delete(S_corrected, src_n, axis=0)
        X_r2_corrected = A_corrected @ S_corrected
        means = np.repeat(
            displacement_r3['cum_ma'].means.space[:, np.newaxis],
            X_r2_corrected.shape[1],
            axis=1,
        )
        X_r2_corrected += means
    else:  # tica
        ifgs_for_inv_r3 = displacement_r3['cum_ma'].mean_centered.time
        ifgs_for_inv_r2 = r3_to_r2(ifgs_for_inv_r3)
        ctcs_mc = ctcs - np.mean(ctcs, axis=0)
        m, d_hat, d_resid = bss_components_inversion(
            ctcs_mc.T,
            ifgs_for_inv_r2['ifgs'].T,
            cumulative=False,
            mask=None,
        )
        A_corrected = m
        S_corrected = ctcs_mc.T
        for src_n in sorted(src_ns, reverse=True):
            A_corrected = np.delete(A_corrected, src_n, axis=1)
            S_corrected = np.delete(S_corrected, src_n, axis=0)
        X_r2_corrected = A_corrected @ S_corrected
        means_r1 = np.ma.compressed(displacement_r3['cum_ma'].means.time)
        means = np.repeat(
            means_r1[:, np.newaxis],
            X_r2_corrected.shape[1],
            axis=1,
        )
        X_r2_corrected += means
        X_r2_corrected = X_r2_corrected.T

    X_r3_corrected = r2_to_r3(X_r2_corrected, mask_icasar)

    # --- 10: corrected / atmosphere (metres -> mm, nan at masked) ---
    original_ma = displacement_r3['cum_ma'].original       # (n_t, ny, nx) m
    mask_2d = ~np.asarray(mask_icasar, dtype=bool)       # True = valid
    corrected_mm = np.ma.getdata(X_r3_corrected) * 1000.0
    corrected_mm[:, ~mask_2d] = np.nan
    atmosphere_mm = (
        (np.ma.getdata(original_ma) - np.ma.getdata(X_r3_corrected)) * 1000.0)
    atmosphere_mm[:, ~mask_2d] = np.nan

    return {
        "corrected_mm": corrected_mm,
        "atmosphere_mm": atmosphere_mm,
        "mask_2d": mask_2d,
        "displacement_r3": displacement_r3,
        "tbaseline_info": tbaseline_info,
        "icasar_sources": icasar_sources,
        "tcs": tcs,
        "ctcs": ctcs,
        "mask_icasar": mask_icasar,
        "src_ns": src_ns,
        "location_dir": str(location_dir),
    }


def _solve_velocity(cum_mm, dt_yr, mask_2d):
    """Vectorized masked least-squares velocity + intercept per pixel."""
    import numpy as np
    n_times, ny, nx = cum_mm.shape
    valid = mask_2d.ravel()
    if int(valid.sum()) == 0 or n_times < 2:
        return None, None
    cum_2d = cum_mm.reshape(n_times, -1)          # (n_times, n_pixels)
    C = cum_2d[:, valid]
    keep = np.all(np.isfinite(C), axis=0)
    C = C[:, keep]
    if C.shape[1] < 2:
        return None, None
    A = np.column_stack((dt_yr, np.ones_like(dt_yr)))
    try:
        v = np.linalg.solve(A.T @ A, A.T @ C)
    except np.linalg.LinAlgError:
        v = np.linalg.lstsq(A, C, rcond=None)[0]
    vel = np.full((ny, nx), np.nan, dtype=np.float32)
    vconst = np.full((ny, nx), np.nan, dtype=np.float32)
    valid_idx = np.where(valid)[0]
    keep_idx = valid_idx[keep]
    vel.ravel()[keep_idx] = v[0].astype(np.float32)
    vconst.ravel()[keep_idx] = v[1].astype(np.float32)
    return vel, vconst


def _ic_spatial(icasar_sources, mask_icasar):
    """Reshape ICASAR sources (n_sources, n_pixels) to (n_sources, ny, nx)."""
    import numpy as np
    from licsatmo.aux import col_to_ma
    n_sources, n_pixels = icasar_sources.shape
    ny, nx = col_to_ma(icasar_sources[0], mask_icasar).shape
    IC = np.zeros((n_sources, ny, nx), dtype=np.float32)
    for s in range(n_sources):
        IC[s] = col_to_ma(icasar_sources[s], mask_icasar).filled(0.0)
    return IC


def _write_output(out_path, corrected_mm, atmosphere_mm, mask_2d, meta,
                  store_components, icasar_sources=None, mask_icasar=None):
    """Write the LiCSBAS-schema HDF5 output file."""
    import h5py as h5
    import numpy as np

    with h5.File(str(out_path), "w") as f:
        f.create_dataset("cum", data=corrected_mm.astype(np.float32),
                         compression="gzip")
        f.create_dataset("licsatmo", data=atmosphere_mm.astype(np.float32),
                         compression="gzip")
        if meta.get("imdates") is not None:
            f.create_dataset("imdates", data=np.asarray(meta["imdates"]))
        f.create_dataset("mask", data=mask_2d.astype(np.int8))
        if meta.get("dt_cum") is not None:
            f.create_dataset("dt_cum", data=np.asarray(meta["dt_cum"]))
        if meta.get("gap") is not None:
            f.create_dataset("gap", data=np.asarray(meta["gap"]),
                             compression="gzip")
        if meta.get("bperp") is not None:
            f.create_dataset("bperp",
                             data=np.asarray(meta["bperp"], dtype=np.float32))
        for k in ("corner_lat", "corner_lon", "post_lat", "post_lon"):
            if meta.get(k) is not None:
                f.create_dataset(k, data=float(meta[k]))
        if meta.get("vel") is not None:
            f.create_dataset("vel", data=meta["vel"], compression="gzip")
        if meta.get("vconst") is not None:
            f.create_dataset("vconst", data=meta["vconst"], compression="gzip")
        if store_components and icasar_sources is not None:
            IC = _ic_spatial(icasar_sources, mask_icasar)
            f.create_dataset("IC", data=IC, compression="gzip")
        f.attrs["source"] = "LiCSAtmo (step 15op)"
        f.attrs["sica_tica"] = meta["sica_tica"]
        f.attrs["src_ns"] = np.asarray(meta["src_ns"], dtype=np.int32)
        f.attrs["n_sources"] = int(meta["n_sources"])


def _read_input_meta(tsdir, filtered):
    """Read imdates/gap/bperp/geo from the input cum.h5 (or cum_filt.h5)."""
    import numpy as np
    name = "cum_filt.h5" if filtered else "cum.h5"
    meta = {k: None for k in
            ("imdates", "gap", "bperp", "corner_lat", "corner_lon",
             "post_lat", "post_lon", "dt_cum")}
    inpath = tsdir / name
    if not inpath.exists():
        print(f"WARNING: {inpath} not found; input metadata not copied.")
        return meta
    import h5py as h5
    with h5.File(str(inpath), "r") as f:
        if "imdates" in f:
            meta["imdates"] = f["imdates"][()]
        if "gap" in f:
            meta["gap"] = f["gap"][()]
        if "bperp" in f:
            meta["bperp"] = f["bperp"][()]
        for k in ("corner_lat", "corner_lon", "post_lat", "post_lon"):
            if k in f:
                meta[k] = float(f[k][()])
        if meta["imdates"] is not None:
            try:
                import datetime as dt
                imdates = [str(v) for v in meta["imdates"]]
                ords = [dt.datetime.strptime(d, "%Y%m%d").toordinal()
                        for d in imdates]
                meta["dt_cum"] = np.float32((np.array(ords) - ords[0]) / 365.25)
            except Exception:
                pass
    return meta


def main(argv=None):
    if argv is None:
        argv = sys.argv
    args = parse_args(argv[1:])

    tsdir = pathlib.Path(args.tsdir).resolve()
    if not tsdir.exists():
        print(f"ERROR: TS dir does not exist: {tsdir}")
        return 1
    frame_dir = tsdir.parent
    location = args.location or frame_dir.name
    workdir = pathlib.Path(args.workdir or (tsdir / location))
    out_dir = pathlib.Path(args.out_dir or tsdir)
    out_path = out_dir / args.out_name

    if args.dry_run:
        print("DRY RUN - configuration only:")
        print(f"  TS dir   : {tsdir}")
        print(f"  frame dir: {frame_dir}")
        print(f"  location : {location}")
        print(f"  workdir  : {workdir}")
        print(f"  out      : {out_path}")
        print(f"  mode     : {args.sica_tica} "
              f"(n_pca {args.n_pca_start}-{args.n_pca_stop})")
        print(f"  mask     : {args.mask_type}, filtered={args.filtered}")
        print(f"  sources_to_discard={args.sources_to_discard}")
        print(f"  store_components={args.store_components}, "
              f"no_aux={args.no_aux}")
        return 0

    try:
        res = _run_pipeline(args)
    except Exception as e:
        print(f"ERROR: LiCSAtmo pipeline failed: {e}")
        import traceback
        traceback.print_exc()
        return 1

    corrected_mm = res["corrected_mm"]
    atmosphere_mm = res["atmosphere_mm"]
    mask_2d = res["mask_2d"]

    # --- input metadata (imdates, geo, bperp, gap) ---
    meta = _read_input_meta(tsdir, args.filtered)

    # --- velocity solve (guarded) ---
    vel = vconst = None
    if meta.get("dt_cum") is not None:
        try:
            vel, vconst = _solve_velocity(corrected_mm, meta["dt_cum"], mask_2d)
        except Exception as e:
            print(f"WARNING: velocity solve failed (non-fatal): {e}")
    meta["vel"] = vel
    meta["vconst"] = vconst

    meta["sica_tica"] = args.sica_tica
    meta["src_ns"] = res["src_ns"]
    meta["n_sources"] = res["icasar_sources"].shape[0]

    # --- write output ---
    out_dir.mkdir(parents=True, exist_ok=True)
    if out_path.exists():
        out_path.unlink()
    _write_output(
        out_path, corrected_mm, atmosphere_mm, mask_2d, meta,
        store_components=args.store_components,
        icasar_sources=res["icasar_sources"],
        mask_icasar=res["mask_icasar"],
    )

    n_times, ny, nx = corrected_mm.shape
    n_valid = int(mask_2d.sum())
    print(f"\nLiCSBAS15op_licsatmo.py Successfully finished!!")
    print(f"  corrected  : {n_times} epochs x {ny} x {nx} [mm] "
          f"({n_valid} valid pixels)")
    print(f"  atmosphere : {n_times} epochs x {ny} x {nx} [mm]")
    if vel is not None:
        print(f"  velocity   : solved [mm/yr]")
    print(f"  output     : {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
