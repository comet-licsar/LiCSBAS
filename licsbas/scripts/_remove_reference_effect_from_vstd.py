#!/usr/bin/env python3
"""
========
Overview
========
This script removes the reference effect from a line-of-sight uncertainty map
(e.g. vstd) by fitting a spherical, exponential or linear model to the scatter
between uncertainty and distance away from the reference center, and scaling
each pixel by the ratio of the model sill and its value at the pixel distance.
(The core is in `licsbas/variogram_lib.py`, shared with step 14
`--vstd_ref_scale` and step 16 `--auto_spatial`.)

It can start from:
 - a GeoTIFF (e.g. vstd.tif) - legacy mode, OR
 - a native LiCSBAS TS: `-t TS_GEOCml*` (reads `results/vstd`, grid parameters
   from `info/13parameters.txt`, reference area from `ref_area` there)

Input:
    vstd.tif   OR   TS*/results/vstd
Output:
    vstd_scaled.tif / vstd_scaled     (depending on input type)
    vstd_scaled.png
    vstd_rescaling_parameters.txt (or TS*/info/vstd_scaled_params.txt with -t)

======================
Usage
======================
licsbas-remove-reference-effect-from-vstd [-i vstd.tif] [-o vstd_scaled.tif] [-p vstd_scaled.png]
licsbas-remove-reference-effect-from-vstd -t TS_GEOCml* [--ref x1:x2/y1:y2] [--no-plot]
"""
####################

import argparse
import os
import random
import sys
import time
import numpy as np

import matplotlib
import matplotlib.pyplot as plt
from mpl_toolkits.axes_grid1 import make_axes_locatable

# changelog
ver = "1.4"; date = 20261221; author = "LiCSBAS v3"
    # -1.3: remove lmfit dependency; use scipy.optimize.curve_fit; fix escape warnings
#   1.4: can start from a native TS (TS*/results/vstd, grid from 13parameters.txt);
    #     ref area from ref_area or --ref; core moved to licsbas/variogram_lib.py
    #     (shared with step 14 --vstd_ref_scale and step 16 --auto_spatial);
    #     no utm/pyproj dependency (on-the-ground pixel size in meters instead)


class CustomFormatter(argparse.ArgumentDefaultsHelpFormatter, argparse.RawDescriptionHelpFormatter):
    pass


def init_args(argv=None):
    global args
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=CustomFormatter)
    parser.add_argument('-i', dest='infile', default=None, type=str,
                        help="input file: vstd.tif (GeoTIFF) or native float32 (e.g. TS*/results/vstd)")
    parser.add_argument('-t', dest='tsad', default=None, type=str,
                        help="LiCSBAS TS dir (TS_GEOCml*); reads results/vstd, grid from info/13parameters.txt, "
                             "writes results/vstd_scaled[, .png] and info/vstd_scaled_params.txt")
    parser.add_argument('-o', dest='outfile', default="vstd_scaled.tif", type=str, help="output scaled data file")
    parser.add_argument('-p', dest='png', default="vstd_scaled.png", type=str, help="output .png file")
    parser.add_argument('-w', dest='width', type=int, default=None, help="image width (native input only, if no -t)")
    parser.add_argument('-l', dest='length', type=int, default=None, help="image length (native input only, if no -t)")
    parser.add_argument('--ref', dest='ref', default=None, type=str,
                        help="reference area in pixels, x1:x2/y1:y2 (default: median of the lowest 1%%)")
    parser.add_argument('--xres_m', dest='xres_m', type=float, default=None, help="pixel size in range, meters (native, no -t)")
    parser.add_argument('--yres_m', dest='yres_m', type=float, default=None, help="pixel size in azimuth, meters (native, no -t)")
    parser.add_argument('--no-plot', dest='no_plot', action='store_true', help="skip the plot")
    if argv is not None:
        args = parser.parse_args(argv[1:] if argv and argv[0] == "prog" else argv)
    else:
        args = parser.parse_args()


def parse_refarea(s, h=None, w=None):
    """'x1:x2/y1:y2' -> ref_px (row, col) = box center.

    The '0:0/0:0' token means the WHOLE scene: with the image shape (h, w)
    given, its center is used (row h/2, col w/2); without a shape only
    (0, 0) is returned (caller can fall back to 'auto').
    """
    import re
    x1, x2, y1, y2 = [int(v) for v in re.split('[:/]', s.split()[0])]
    if (x1, x2, y1, y2) == (0, 0, 0, 0) and h is not None and w is not None:
        return h // 2, w // 2
    return int(round((y1 + y2) / 2)), int(round((x1 + x2) / 2))


def start():
    print("\n{} ver{} {} {}".format(os.path.basename(sys.argv[0]), ver, date, author), flush=True)
    print("{} {}".format(os.path.basename(sys.argv[0]), ' '.join(sys.argv[1:])), flush=True)


def finish():
    elapsed_time = time.time() - start_time
    hour = int(elapsed_time / 3600)
    minute = int(np.mod((elapsed_time / 60), 60))
    sec = int(np.mod(elapsed_time, 60))
    print("\nElapsed time: {0:02}h {1:02}m {2:02}s".format(hour, minute, sec))
    print("\n{} {}".format(os.path.basename(sys.argv[0]), ' '.join(sys.argv[1:])), flush=True)
    print('Output: \n{}\n{}\n{}'.format(
        os.path.relpath(args.outfile),
        os.path.relpath(args.png),
        os.path.relpath(paramsfile)))


class OpenTif:
    """A class that stores the band array and metadata of a GeoTIFF file."""
    def __init__(self, filename):
        from osgeo import gdal
        self.ds = gdal.Open(filename)
        if self.ds is None:
            raise FileNotFoundError(f"Cannot open input file: {filename}")

        self.basename = os.path.splitext(os.path.basename(filename))[0]
        self.band = self.ds.GetRasterBand(1)
        self.data = self.band.ReadAsArray().astype(np.float64)
        self.xsize = self.ds.RasterXSize
        self.ysize = self.ds.RasterYSize
        self.left = self.ds.GetGeoTransform()[0]
        self.top = self.ds.GetGeoTransform()[3]
        self.xres = self.ds.GetGeoTransform()[1]
        self.yres = self.ds.GetGeoTransform()[5]
        self.right = self.left + self.xsize * self.xres
        self.bottom = self.top + self.ysize * self.yres
        self.projection = self.ds.GetProjection()

        pix_lin, pix_col = np.indices((self.ds.RasterYSize, self.ds.RasterXSize))
        self.lat = self.top + self.yres * pix_lin
        self.lon = self.left + self.xres * pix_col

        # convert 0 to NaN (nodata of the float->uint geotiffs)
        self.data[self.data == 0.] = np.nan


def write_output_tif(outfile, tif, new_map):
    """Export scaled uncertainty map to GeoTIFF format."""
    from osgeo import gdal
    driver = gdal.GetDriverByName("GTiff")
    outdata = driver.Create(outfile, tif.xsize, tif.ysize, 1, gdal.GDT_Float32)
    outdata.SetGeoTransform([tif.left, tif.xres, 0, tif.top, 0, tif.yres])
    outdata.SetProjection(tif.projection)
    outband = outdata.GetRasterBand(1)
    outband.WriteArray(new_map.astype(np.float32))
    outband.SetNoDataValue(np.nan)
    outband.FlushCache()
    outdata.FlushCache()
    outdata = None


def safe_random_subset(n, max_points=50000):
    """Return a random subset of indices for plotting."""
    if n <= 1:
        return np.array([0], dtype=int)
    k = min(max(n // 2, 1), max_points)
    idx = random.sample(range(n), k)
    return np.array(idx, dtype=int)


def make_plot(data, new_map, res, title_base, basename):
    """2x2 figure: uncertainty profile, maps, scaled profile, scaled map."""
    from licsbas import variogram_lib as vg

    fig, [[ax1, ax2], [ax3, ax4]] = plt.subplots(2, 2, figsize=(6.4, 4.8))
    subset = safe_random_subset(len(res['dist']), max_points=50000)

    vmax1 = np.percentile(res['values'][subset], 95) if len(subset) > 0 else np.nanpercentile(res['values'], 95)
    vmax1 = max(vmax1, 1e-6)

    ax1.scatter(res['dist'][subset], res['values'][subset],
                c=res['values'][subset], s=0.1, vmin=0, vmax=vmax1)
    ax1.plot(res['bc_used'], res['md_used'], linewidth=2, c="gold")
    ax1.plot(res['bc_used'], res['md_used'] + res['sd_used'], linewidth=1, c="gold")
    ax1.plot(res['bc_used'], res['md_used'] - res['sd_used'], linewidth=1, c="gold")
    fit_scaled = vg.scale_value_by_variogram_ratio(res['result']['best_fit'], res['bc_used'], res['result'], res['model'])
    ax1.plot(res['bc_used'], fit_scaled, linewidth=2, c="red",
             label='n={:.2f}, s={:.2f}, r={:.1f}'.format(
                 res['result']['best_values']['n'],
                 res['result']['best_values']['p'] + res['result']['best_values']['n'],
                 res['result']['best_values']['r']))
    ax1.set_xlim((0, res['bc_used'][-1]))
    ax1.set_ylim((0, min(2, np.nanmax(res['md_used'] + 3 * res['sd_used']))))
    ax1.tick_params(labelbottom=False)
    ax1.set_ylabel(r"$\sigma$(LOS), mm/yr")
    ax1.set_title("Uncertainty Profile")
    ax1.legend(loc=4)

    vmax3 = np.percentile(new_map[np.isfinite(new_map)][subset] if np.isfinite(new_map).sum() > len(subset) else new_map[~np.isnan(new_map)], 95)
    vmax3 = max(vmax3, 1e-6)

    scaled_vals = res['values'] * vg.scale_value_by_variogram_ratio(1.0, res['dist'], res['result'], res['model'])
    ax3.scatter(res['dist'][subset], scaled_vals[subset], c=scaled_vals[subset], s=0.1, vmin=0, vmax=vmax3)
    ax3.plot(res['bc_used'], fit_scaled, linewidth=2, c="red")
    ax3.set_ylim((0, vmax3))
    ax3.set_xlabel("Distance to reference, km")
    ax3.set_ylabel(r"$\sigma$(LOS), mm/yr")
    ax3.set_title("Scaled Uncertainty Profile")
    ax3.set_xlim((0, res['bc_used'][-1]))

    im = ax2.imshow(data, vmin=0, vmax=vmax1, interpolation='nearest')
    ax2.plot(res['ref_px'][1], res['ref_px'][0], marker="o", markersize=5, c='gold')
    divider = make_axes_locatable(ax2)
    cax = divider.append_axes('right', size='5%', pad=0.05)
    fig.colorbar(im, cax=cax, label="mm/yr")
    ax2.set_title("Uncertainty Map")

    im = ax4.imshow(new_map, vmin=0, vmax=vmax3, interpolation='nearest')
    ax4.plot(res['ref_px'][1], res['ref_px'][0], marker="o", markersize=5, c='gold')
    divider = make_axes_locatable(ax4)
    cax = divider.append_axes('right', size='5%', pad=0.05)
    fig.colorbar(im, cax=cax, label="mm/yr")
    ax4.set_title("Scaled Uncertainty Map")
    ax4.set_xlabel(basename[:17], labelpad=15)

    for ax in [ax2, ax4]:
        ax.set_xticks([])
        ax.set_yticks([])

    plt.tight_layout()
    fig.savefig(args.png, format='PNG', dpi=150, bbox_inches='tight')


def make_fallback_plot(data, res, basename):
    """Plot up to (but not including) scaling, if a fit fails."""
    fig, [[ax1, ax2], [ax3, ax4]] = plt.subplots(2, 2, figsize=(6.4, 4.8))

    subset = safe_random_subset(len(res['dist']), max_points=50000)
    vmax = np.percentile(res['values'][subset], 95) if len(subset) > 0 else np.nanpercentile(res['values'], 95)
    vmax = max(vmax, 1e-6)

    ax1.scatter(res['dist'][subset], res['values'][subset], c=res['values'][subset], s=0.1, vmin=0, vmax=vmax)
    mask = np.isfinite(res['median']) & np.isfinite(res['std']) & np.isfinite(res['bincenters'])
    if mask.sum() > 0:
        ax1.plot(res['bincenters'][mask], res['median'][mask], linewidth=2, c="gold")
        ax1.set_xlim((0, res['bincenters'][mask][-1]))
        ax1.set_ylim((0, min(2, np.nanmax(res['median'][mask] + 3 * res['std'][mask]))))

    ax1.tick_params(labelbottom=False)
    ax1.set_ylabel(r"$\sigma$(LOS), mm/yr")
    ax1.set_title("Uncertainty Profile")

    im = ax2.imshow(data, vmin=0, vmax=vmax, interpolation='nearest')
    fig.colorbar(im, ax=ax2)
    ax2.set_title("Uncertainty Map")

    ax3.axis('off')
    ax4.axis('off')

    ax2.set_xticks([])
    ax2.set_yticks([])

    plt.tight_layout()
    fig.savefig(args.png, format='PNG', dpi=150, bbox_inches='tight')


# module-level, set in main() before finish()
start_time = None
paramsfile = "vstd_rescaling_parameters.txt"


def main(argv=None):
    global start_time, paramsfile
    if argv is None:
        argv = sys.argv
    start_time = time.time()
    start()
    init_args(argv if argv is not sys.argv else None)

    plt.rcParams["font.family"] = "sans-serif"
    plt.rcParams["font.sans-serif"] = ["Nimbus Sans"]

    from licsbas import variogram_lib as vg

    if args.tsad:
        ### TS-native mode
        infile = args.infile or os.path.join(args.tsad, 'results', 'vstd')
        paramsfile = os.path.join(args.tsad, 'info', 'vstd_scaled_params.txt')
        if not os.path.isdir(os.path.join(args.tsad, 'results')):
            raise SystemExit('Not a TS dir (no results/): {}'.format(args.tsad))

        from licsbas import io_lib
        par13 = os.path.join(args.tsad, 'info', '13parameters.txt')
        if not os.path.exists(par13):
            raise SystemExit('No info/13parameters.txt in {} (run step 13 first)'.format(args.tsad))
        width = int(io_lib.get_param_par(par13, 'range_samples'))
        length = int(io_lib.get_param_par(par13, 'azimuth_lines'))
        xres_m = float(io_lib.get_param_par(par13, 'pixel_spacing_r'))
        yres_m = float(io_lib.get_param_par(par13, 'pixel_spacing_a'))

        ref_px = None
        if args.ref:
            ref_px = parse_refarea(args.ref, h=length, w=width)
        else:
            try:
                ref_s = io_lib.get_param_par(par13, 'ref_area')
                r = [int(v) for v in ref_s.split()[0].replace(':', '/').split('/')]
                # 13parameters' ref_area is x1:x2/y1:y2 ('0:0/0:0' = whole scene -> auto)
                x1, x2, y1, y2 = r
                if (x1, x2, y1, y2) != (0, 0, 0, 0):
                    ref_px = (int(round((y1 + y2) / 2)), int(round((x1 + x2) / 2)))
            except Exception:
                ref_px = None  # auto (median of lowest 1 %)

        ifgdata = np.fromfile(infile, dtype=np.float32).reshape((length, width))
        basename = os.path.basename(os.path.dirname(os.path.dirname(os.path.abspath(infile))))
        if args.outfile == "vstd_scaled.tif":  # default -> put it in the TS dir
            args.outfile = os.path.join(args.tsad, 'results', 'vstd_scaled')
        if args.png == "vstd_scaled.png":  # default -> next to the input
            args.png = os.path.join(args.tsad, 'results', 'vstd_scaled.png')
        is_tif = False

    else:
        ### Legacy file mode (GeoTIFF or explicit native file)
        if args.infile is None:
            if os.path.exists("vstd.tif"):
                args.infile = "vstd.tif"
            else:
                raise SystemExit("No input given: -i <vstd.tif|native vstd> or -t <TS dir>")
        infile = args.infile
        ifgdata = None
        is_tif = infile.lower().endswith(('.tif', '.tiff'))
        if is_tif:
            tif = OpenTif(infile)
            ifgdata = tif.data
            basename = tif.basename
            xres_m = abs(float(args.xres_m)) if args.xres_m else abs(float(tif.xres))
            yres_m = abs(float(args.yres_m)) if args.yres_m else abs(float(tif.yres))
        else:
            if args.width is None or args.length is None:
                raise SystemExit("Native input without -t: give -w <width> -l <length> (or use -t <TS dir>)")
            width, length = args.width, args.length
            xres_m = args.xres_m if args.xres_m else 30.0
            yres_m = args.yres_m if args.yres_m else 30.0
            if args.xres_m is None or args.yres_m is None:
                print('WARNING: pixel size not given (--xres_m/--yres_m); assuming 30 m', file=sys.stderr)
            ifgdata = np.fromfile(infile, dtype=np.float32).reshape((length, width))
            basename = os.path.splitext(os.path.basename(infile))[0]
        ref_px = parse_refarea(args.ref, h=length, w=width) if args.ref else None

    res = None
    fitted = False
    try:
        res = vg.scale_ref_effect(ifgdata, xres_m, yres_m, ref_px=ref_px)
        fitted = True
        new_map = res['scaled']
        with open(paramsfile, 'w') as f:
            print(vg.params_str(res['result'], res['model']), file=f)
    except Exception as e:
        print("entering exception, plot till before scaling only: {}".format(e), file=sys.stderr)
        # still get the profile for the fallback plot (dist/values + binned stats)
        valid = np.isfinite(ifgdata)
        if valid.sum() < 10:
            raise SystemExit("Too few valid pixels in input raster: {}".format(infile))
        if ref_px is None:
            ref_px = tuple(int(v) for v in vg.find_ref_median_lowest(ifgdata))
        dist, vals, _mask, ref_px = vg.dist_and_profile(ifgdata, xres_m, yres_m, ref_px=ref_px)
        median, std, bincenters = vg.calc_median_std(dist, vals)
        res = {'dist': dist, 'values': vals, 'median': median, 'std': std,
               'bincenters': bincenters, 'ref_px': ref_px,
               'md_used': None, 'sd_used': None, 'bc_used': None, 'result': None, 'model': None}

    if not args.no_plot:
        if fitted:
            make_plot(ifgdata, new_map, res, "vstd", basename)
        else:
            make_fallback_plot(ifgdata, res, basename)

    if fitted:
        if is_tif:
            write_output_tif(args.outfile, tif, new_map)
        else:
            new_map.astype(np.float32).tofile(args.outfile)

    finish()
    return 0


if __name__ == "__main__":
    sys.exit(main())
