"""
Semivariogram ("reference effect") core - shared by:
- the `licsbas-remove-reference-effect-from-vstd` script (standalone, GeoTIFF or native)
- step 14 `_14_vel_std.py --vstd_ref_scale` (TS-native)
- (step 16 `--auto_spatial` derives the spatial window from the fitted model)

Idea (Qi Ou et al.): uncertainty (e.g. vstd) of a time series grows with the
distance from the reference point because noise from the reference accumulates.
Fit a semivariogram model (spherical / exponential / linear - best by chi^2) to
the binned median of the uncertainty vs. distance-from-reference profile, and
scale each pixel by the ratio of the model sill and its value at the pixel's
distance: ``scaled = value * sill / model(distance)``.

Only hard dependency is scipy (a licsbas dependency). No utm/pyproj: distances
use the on-the-ground pixel size in meters (equirectangular approximation),
which is accurate to well under 1 % for scenes of a few hundred km.
"""
import numpy as np
from scipy import stats
from scipy.optimize import curve_fit

__all__ = [
    "spherical", "exponential", "linear",
    "find_ref_median_lowest", "dist_and_profile",
    "calc_median_std", "clean_binned_data", "fit_model_scipy",
    "try_fit_all_models", "choose_best_model", "scale_value_by_variogram_ratio",
    "scale_ref_effect", "estimate_range_km", "estimate_spatial_sigma_km", "params_str",
]


def spherical(d, p, n, r):
    """Spherical variogram model (d: distance, p: partial sill, n: nugget, r: range)."""
    d = np.asarray(d, dtype=float)
    r = max(float(r), 1e-6)
    return np.where(d > r, p + n, p * (1.5 * d / r - 0.5 * d**3 / r**3) + n)


def exponential(d, p, n, r):
    """Exponential variogram model."""
    d = np.asarray(d, dtype=float)
    r = max(float(r), 1e-6)
    return n + p * (1 - np.exp(-d * 3.0 / r))


def linear(d, p, n, r):
    """Linear variogram model."""
    d = np.asarray(d, dtype=float)
    r = max(float(r), 1e-6)
    return np.where(d > r, p + n, n + p * (d / r))


def find_ref_median_lowest(data, pct=1):
    """Reference pixel = median of the lowest-`pct` % uncertainty pixels."""
    dat = data
    valid = np.isfinite(dat)
    if not np.any(valid):
        raise ValueError("Input raster contains no valid data.")

    threshold = np.nanpercentile(dat, pct)
    ref_locs = np.nonzero(dat < threshold)

    if len(ref_locs[0]) == 0:
        idx = np.nanargmin(dat)
        ref_loc = np.array(np.unravel_index(idx, dat.shape), dtype=float)
    else:
        ref_loc = np.median(ref_locs, axis=1)
    return ref_loc  # (row, col)


def dist_and_profile(data, xres_m, yres_m, ref_px=None):
    """Distances (km) of valid pixels from the reference + their values.

    xres_m / yres_m: on-the-ground pixel size in meters (e.g. from
    13parameters' pixel_spacing, or a GeoTIFF geotransform).
    ref_px: (row, col); default = median of the lowest 1 % of the map.
    """
    if ref_px is None:
        ref_px = find_ref_median_lowest(data)

    pix_row, pix_col = np.indices(data.shape)
    ref_row, ref_col = ref_px
    dist_m = np.sqrt(((pix_col - ref_col) * xres_m) ** 2 +
                     ((pix_row - ref_row) * yres_m) ** 2)
    dist = dist_m / 1000.0

    mask = np.isfinite(data)
    return dist[mask], data[mask].astype(float), mask, (int(round(ref_row)), int(round(ref_col)))


def calc_median_std(x, y, bin_num=50):
    """Binned statistics (median and std) of y scatter along x axis."""
    median_array, binedges, _ = stats.binned_statistic(x, y, statistic='median', bins=bin_num)
    std_array, _, _ = stats.binned_statistic(x, y, statistic='std', bins=bin_num)
    bincenter_array = (binedges[:-1] + binedges[1:]) / 2.0
    return median_array, std_array, bincenter_array


def clean_binned_data(median, std, bincenters):
    """Remove invalid bins and ensure enough points for fitting."""
    mask = np.isfinite(median) & np.isfinite(std) & np.isfinite(bincenters)
    median = median[mask]
    std = std[mask]
    bincenters = bincenters[mask]

    if len(median) < 5:
        raise ValueError("Too few valid bins for model fitting.")
    return median, std, bincenters


def fit_model_scipy(func, dat, x, sigma, model_name):
    """Fit a variogram model with scipy.optimize.curve_fit."""
    dat = np.asarray(dat, dtype=float)
    x = np.asarray(x, dtype=float)
    sigma = np.asarray(sigma, dtype=float)

    if len(dat) < 5:
        raise ValueError(f"Too few points to fit {model_name} model.")

    n0 = max(float(dat[0]), 1e-6)
    sill0 = max(float(dat[-1]), n0 + 1e-6)
    p0 = max(sill0 - n0, 1e-6)
    dmax = float(np.nanmax(x))
    r0 = max(float(x[len(x)//2]), 0.01)

    lower_bounds = [0.0, 0.0, 0.01]
    upper_bounds = [max(np.nanmax(dat) * 5.0, 10.0), max(np.nanmax(dat) * 5.0, 10.0),
                    max(dmax * 0.95, 1.0)]

    popt, pcov = curve_fit(
        func, x, dat, p0=[p0, n0, r0], sigma=sigma,
        absolute_sigma=False, bounds=(lower_bounds, upper_bounds), maxfev=50000)

    best_fit = func(x, *popt)
    residual = dat - best_fit
    chisqr = np.nansum((residual / sigma) ** 2)

    return {
        'name': model_name,
        'best_values': {'p': popt[0], 'n': popt[1], 'r': popt[2]},
        'best_fit': best_fit,
        'chisqr': chisqr,
        'pcov': pcov,
    }


def try_fit_all_models(median, std, bincenters):
    """Try spherical/exponential/linear; use progressively smaller distance windows.

    Returns (results, md_used, sd_used, bc_used).
    """
    thresholds = [150, 120, 100]
    fitted_results = None
    md_used = sd_used = bc_used = None

    last_error = None
    for th in thresholds:
        try:
            mask = bincenters < th
            bc = bincenters[mask]
            md = median[mask]
            sd = std[mask]

            md, sd, bc = clean_binned_data(md, sd, bc)

            # weight nearer points more heavily
            fit_sigma = sd + np.power(bc / max(bc), 3)
            fit_sigma = np.where(fit_sigma <= 0, np.nanmedian(fit_sigma[fit_sigma > 0]), fit_sigma)
            fit_sigma = np.where(~np.isfinite(fit_sigma), 1.0, fit_sigma)

            fitted_results = [
                fit_model_scipy(spherical, md, bc, fit_sigma, 'spherical'),
                fit_model_scipy(exponential, md, bc, fit_sigma, 'exponential'),
                fit_model_scipy(linear, md, bc, fit_sigma, 'linear'),
            ]
            md_used, sd_used, bc_used = md, sd, bc
            break
        except Exception as e:
            last_error = e
            continue

    if fitted_results is None:
        raise RuntimeError(f"All model fits failed. Last error: {last_error}")
    return fitted_results, md_used, sd_used, bc_used


def choose_best_model(results):
    """Model with the smallest chi-square."""
    best = sorted(results, key=lambda x: x['chisqr'])[0]
    return best, best['name']


def scale_value_by_variogram_ratio(y, x, model_result, model):
    """Scale y by the theoretical ratio of y at x and y at the sill."""
    bv = model_result['best_values']
    if model == 'spherical':
        theoretical_y = spherical(x, bv['p'], bv['n'], bv['r'])
    elif model == 'exponential':
        theoretical_y = exponential(x, bv['p'], bv['n'], bv['r'])
    elif model == 'linear':
        theoretical_y = linear(x, bv['p'], bv['n'], bv['r'])
    else:
        raise ValueError(f"Unknown model: {model}")

    theoretical_y = np.where(theoretical_y <= 0, np.nan, theoretical_y)
    scaling_factor = (bv['p'] + bv['n']) / theoretical_y
    return y * scaling_factor


def params_str(result, model):
    bv = result['best_values']
    return ("{} nugget={:.3f} sill={:.3f} range={:.3f}".format(
        model, bv['n'], bv['p'] + bv['n'], bv['r']))


def scale_ref_effect(data, xres_m, yres_m, ref_px=None, verbose=True):
    """Semivariogram scale of a 2D uncertainty map (nan = invalid).

    Returns a dict with the scaled map (same shape), the chosen model and its
    parameters (nugget/sill/range in km), plus the profile quantities for
    plotting/inspection (dist, median, std, bincenters, best_fit).
    """
    data = np.asarray(data, dtype=float)
    valid = np.isfinite(data)
    if valid.sum() < 10:
        raise ValueError("Too few valid pixels in input map.")

    dist, vals, mask, ref_px = dist_and_profile(data, xres_m, yres_m, ref_px)
    if verbose:
        print("Reference pixel (row, col): ({}, {})".format(*ref_px), flush=True)

    median, std, bincenters = calc_median_std(dist, vals)
    results, md_used, sd_used, bc_used = try_fit_all_models(median, std, bincenters)
    result, model = choose_best_model(results)
    if verbose:
        print("Choosing {} model: {} (km)".format(model, params_str(result, model)), flush=True)

    scaled_vals = scale_value_by_variogram_ratio(vals, dist, result, model)
    scaled = np.ones(data.shape, dtype=float) * np.nan
    scaled[mask] = scaled_vals

    bv = result['best_values']
    return {
        'scaled': scaled,
        'model': model,
        'nugget': float(bv['n']),
        'sill': float(bv['p'] + bv['n']),
        'range_km': float(bv['r']),
        'ref_px': ref_px,
        'dist': dist,
        'values': vals,
        'median': median,
        'std': std,
        'bincenters': bincenters,
        'md_used': md_used,
        'sd_used': sd_used,
        'bc_used': bc_used,
        'result': result,
    }


def estimate_range_km(data, xres_m, yres_m, n_samples=1500, seed=0, max_range_km=None):
    """Estimate the spatial correlation length (range, km) of a 2D field.

    True (approximate) semivariogram: subsample valid pixels, bin the
    half-variance median of pixel-pixel differences by their distance, fit
    spherical/exponential/linear, and return the best model's range.
    Used by step 16 ``--auto_spatial`` on the velocity field.
    """
    data = np.asarray(data, dtype=float)
    valid = np.isfinite(data)
    if valid.sum() < 100:
        raise ValueError("Too few valid pixels to estimate a spatial range.")

    rng = np.random.RandomState(seed)
    flat = np.nonzero(valid)
    if len(flat[0]) > n_samples:
        idx = rng.choice(len(flat[0]), n_samples, replace=False)
        rows, cols, vals = flat[0][idx], flat[1][idx], data[flat[0][idx], flat[1][idx]]
    else:
        rows, cols, vals = flat[0], flat[1], data[flat[0], flat[1]]
    n = len(rows)

    # max lag: min(scene diagonal/2, max_range_km)
    diag_km = np.hypot((rows.max() - rows.min()) * yres_m,
                       (cols.max() - cols.min()) * xres_m) / 1000.0
    dmax = diag_km / 2.0
    if max_range_km:
        dmax = min(dmax, float(max_range_km))
    dmax = max(min(dmax, 25.0), 0.2)

    nb = 30
    binc = np.linspace(0.0, dmax, nb + 1)[:-1] + (dmax / nb) * 0.5  # bin centres
    bwide = dmax / nb
    gamma = np.full(nb, np.nan)
    chunk = 128
    for i in range(0, n, chunk):
        r0, c0, v0 = rows[i:i+chunk], cols[i:i+chunk], vals[i:i+chunk]
        dx = np.abs(c0[:, None] - cols[None, :]) * xres_m / 1000.0
        dy = np.abs(r0[:, None] - rows[None, :]) * yres_m / 1000.0
        d = np.hypot(dx, dy)
        dz2 = 0.5 * (v0[:, None] - vals[None, :]) ** 2
        hi = np.searchsorted(binc + bwide / 2.0, d)
        for bi in range(nb):
            sel = (d > binc[bi] - bwide * 0.5) & (d <= binc[bi] + bwide * 0.5) & (d > 0)
            if sel.sum() >= 20:
                gamma[bi] = np.nanmedian(dz2[sel])

    mask = np.isfinite(gamma)
    if mask.sum() < 5:
        raise ValueError("Not enough lag-pairs to fit a semivariogram.")
    bc, gv = binc[mask], gamma[mask]
    sigma = np.where((gv > 1e-9) & np.isfinite(gv), gv * 0.3 + 1e-9, 1.0)

    results = [
        fit_model_scipy(spherical, gv, bc, sigma, 'spherical'),
        fit_model_scipy(exponential, gv, bc, sigma, 'exponential'),
        fit_model_scipy(linear, gv, bc, sigma, 'linear'),
    ]
    result, model = choose_best_model(results)
    bv = result['best_values']
    return {
        'range_km': float(min(bv['r'], 100.0)),
        'model': model,
        'nugget': float(bv['n']),
        'sill': float(bv['p'] + bv['n']),
        'bincenters': bc,
        'gamma': gv,
        'result': result,
    }


def estimate_spatial_sigma_km(epochs, pix_r_m, pix_a_m, n_epochs=10, seed=0,
                              divisor=3.0, lo_km=0.3, hi_km=5.0):
    """Convert the semivariogram range of 2-D epochs into a spatial filter sigma (km).

    Picks `n_epochs` random epochs (seed=0), fits a semivariogram to each,
    takes the median range R, and returns sigma = R/divisor (default R/3).

    Rationale: the spatial filter of step 16 is a Gaussian with standard
    deviation sigma = -s (km); a wavelength lambda is attenuated by
    exp(-2*pi**2*sigma**2/lambda**2). With sigma = R/3 this is ~90 % at
    lambda = R, ~100 % for lambda <= R/2, while structure sharper than
    ~0.6 R passes essentially unchanged. Using R directly as sigma would
    oversmooth (e.g. a 30 km range is NOT a 30 km sigma).
    sigma is clipped to [lo_km, hi_km] km (0.3-5 by default).
    """
    n = len(epochs)
    if n < 1:
        raise ValueError("no epochs given")
    k = int(min(max(int(n_epochs), 1), n))
    rng = np.random.RandomState(seed)
    idx = np.sort(rng.choice(n, k, replace=False))
    ranges, used = [], []
    for i in idx:
        try:
            ranges.append(float(estimate_range_km(epochs[i], pix_r_m, pix_a_m)['range_km']))
            used.append(int(i))
        except Exception:
            continue
    if not ranges:
        raise RuntimeError("semivariogram fit failed on every sampled epoch")
    R = float(np.median(ranges))
    sigma = float(min(max(R / float(divisor), lo_km), hi_km))
    return {
        'epochs': used,
        'ranges_km': [round(r, 3) for r in ranges],
        'median_range_km': round(R, 3),
        'divisor': float(divisor),
        'lo_km': float(lo_km),
        'hi_km': float(hi_km),
        'sigma_km': round(sigma, 2),
    }
