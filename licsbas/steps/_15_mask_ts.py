#!/usr/bin/env python3
"""

========
Overview
========
This script makes a mask for time series using several noise indices. The pixel is masked if any of the values of the noise indices for a pixel is worse (larger or smaller) than a specified threshold.

===============
Input & output files
===============
Inputs in TS_GEOCml*/ :
 - results/[vel, coh_avg, n_unw, vstd, maxTlen, n_gap, stc,
            n_ifg_noloop, n_loop_err, resid_rms, n_nullify
            coh_avg_XX, n_loop_err_rat, loop_ph_avg_abs, n_gap_merged]
 - info/13parameters.txt
 
Outputs in TS_GEOCml*/
 - mask_ts[_mskd].png : Quick-look image of mask and noise indices
 - results/
   - vel.mskd[.png]   : Masked velocity
   - mask[.png]       : Mask
 - info/15parameters.txt : List of used parameters

=====
Usage
=====
LiCSBAS15_mask_ts.py -t tsadir [-c coh_thre] [-u n_unw_r_thre] [-v vstd_thre] [--vstd_scaled]
  [-T maxTlen_thre] [-g n_gap_thre] [-s stc_thre] [-i n_ifg_noloop_thre]
  [-l n_loop_err_thre] [-r resid_rms_thre] [--vmin float] [--vmax float]
  [--keep_isolated] [--noautoadjust] [--avg_phase_bias float] [--n_gap_use_merged]

 -t  Path to the TS_GEOCml* dir.
 -c  Threshold of coh_avg (average coherence)
 -u  Threshold of n_unw (number of used unwrap data)
     (Note this value is ratio to the number of images; i.e., 1.5*n_im)
 -v  Threshold of vstd (std of the velocity (mm/yr))
 --vstd_scaled  If results/vstd_scaled exists (step 14 --vstd_ref_scale, or the
       `licsbas-remove-reference-effect-from-vstd` script), use it in place of vstd;
       the -v threshold then applies to the scaled values.
 -T  Threshold of maxTlen (max time length of connected network (year))
 -g  Threshold of n_gap (number of gaps in network)
 -s  Threshold of stc (spatio-temporal consistency (mm))
 -i  Threshold of n_ifg_noloop (number of pixels from ifgs with no loop)
 -l  Threshold of n_loop_err (number of loop_err) - in case of nullification in step 12, this will apply the threshold on n_nullify
 NOTE: we now test and will update the -l parameter to be a ratio (<=1 where 1 means all bad). Future: default: 0.7
 -L  Threshold of n_loop_err_ratio (number of loop_err divided by number of loops). Use number 0-1. (preferred solution)
 -r  Threshold of resid_rms (RMS of residuals in inversion (mm))
 --v[min|max]  Min|Max value for output figure of velocity (Default: auto)
 --avg_phase_bias  Threshold of the average absolute loop phase misclosure (phase bias) [rad] to use for masking (Default: not use. --avg_phase_bias 1 can be recommended)
 --n_gap_use_merged   Would use merged n_gaps instead of original (merging neighbouring gaps to one)
 --interactive  OPTIONAL (experimental): instead of applying the given (or default)
     thresholds, show the mask_ts.png panels (vel.mskd / vel / mask + one panel per
     noise index) in a LIVE matplotlib window, with a threshold slider and a live value
     for each noise index; every change re-plots the mask and the masked velocity.
     Click Apply to continue with your thresholds (Cancel aborts, nothing is written).
     Works in a terminal with a GUI, or in a Jupyter notebook with an event-capable
     backend (e.g. %matplotlib qt).
 --keep_isolated  Keep (not mask) isolated pixels
                  (Default: they are masked by stc)
 --noautoadjust  Do not auto adjust threshold when all pixels are masked
                 (Default: do auto adjust)
 --sbovl  use the sbovl masking thresholds and indices
 --sbovl_abs  absolute sense to call boolvel_abs

 Default thresholds:
   C-band : -c 0.05 -u 1.5 -v 100 -T 1 -g 10 -s 5  -i 50 -l 5 -r 2
   L-band : -c 0.01 -u 1   -v 200 -T 1 -g 1  -s 10 -i 50 -l 1 -r 10
   sbovl   : -c 0.05 -u 0.5 -g 50 -s 10 -r 15 -i 1000 -L 0.5   
"""
#%% Change log
'''
20241115 ML, UoL
 - use of n_gaps_merge
 20241103 MNergizci, UoL
 - add sbovl flag
20241107 ML, UoL
 - updated mask_ts.png
20240628 ML, UoL
 - use of avg_phase_bias
20231121 ML, UoL
 - use of n_nullify (with -l) and ratios of both loop_err and n_nullify with -L (should be better, will move to this, but now TO_CHECK status
v1.8.2 20211129 Milan Lazecky, Uni of Leeds
 - Change default -i as global number of no_loop_ifgs + 1
v1.8.1 20200911 Yu Morishita, GSI
 - Change default to -i 50
v1.8 20200902 Yu Morishita, GSI
 - Use nearest interpolation to avoid expanded nan
v1.7 20200224 Yu Morishita, Uni of Leeds and GSI
 - Change color of mask_ts.png
 - Update about parameters.txt
v1.6 20200124 Yu Morishita, Uni of Leeds and GSI
 - Increase default vstd threshold because vstd is not useful
v1.5 20200123 Yu Morishita, Uni of Leeds and GSI
 - Change default n_gap threshold for L-band to 1
v1.4 20200122 Yu Morishita, Uni of Leeds and GSI
 - Remove close fig which can cause error
v1.3 20191128 Yu Morishita, Uni of Leeds and GSI
 - Add noautoadjust option
v1.2 20190918 Yu Morishita, Uni of Leeds and GSI
 - Output mask_ts_mskd.png
v1.1 20190906 Yu Morishita, Uni of Leeds and GSI
 - tight_layout and auto ajust of size for png
v1.0 20190724 Yu Morishita, Uni of Leeds and GSI
 - Original implementation
'''

#%% Import
from licsbas.meta import *
import getopt
import os, glob, re
os.environ['QT_QPA_PLATFORM']='offscreen'
import sys
import time
import numpy as np
import cmcrameri.cm as cmc
from licsbas import io_lib
from licsbas import plot_lib

import warnings
import matplotlib
try:
    get_ipython  # type: ignore[name-defined]  # noqa: F821  (defined when running inside an IPython/Jupyter kernel)
    _IN_IPYTHON = True
except NameError:
    _IN_IPYTHON = False
## headless backend by default, except inside a notebook (where we must not override the
## kernel backend; --interactive keeps whatever the notebook uses, e.g. `%matplotlib qt`)
if not _IN_IPYTHON:
    with warnings.catch_warnings(): ## To silence user warning
        warnings.simplefilter('ignore', UserWarning)
        matplotlib.use('Agg')
from matplotlib import pyplot as plt
from matplotlib.patches import Rectangle
plt.rcParams['axes.titlesize'] = 10

class Usage(Exception):
    """Usage context manager"""
    def __init__(self, msg):
        self.msg = msg


#%%
def add_subplot(fig, i, data, vmin, vmax, cmap, title, refarea = None, refcolor = 'red'):
    ''' refarea should be as tuple, e.g. (refx1, refx2, refy1, refy2)'''
    ax = fig.add_subplot(3, 5, i+1) #index start from 1
    im = ax.imshow(data, vmin=vmin, vmax=vmax, cmap=cmap, interpolation='nearest')
    fig.colorbar(im)
    ax.set_title('{0}'.format(title))
    ax.set_xticklabels([])
    ax.set_yticklabels([])
    if refarea:
        refx1, refx2, refy1, refy2 = refarea
        if refx2-refx1 < 5 and refy2-refy1 < 5:
            linewidth = 2
            refx1-=1
            refx2 += 1
            refy1 -= 1
            refy2 += 1
        else:
            linewidth = 1
        rect = Rectangle((refx1-0.5, refy1-0.5), refx2-refx1, refy2-refy1, fill=False, edgecolor=refcolor, linewidth=linewidth)
        ax.add_patch(rect)
    return ax

#%% ---------------------------------------------------------------------------
#%% Make mask (thresholds -> mask product) - shared by the normal and the
#%% interactive (--interactive) modes
#%% ---------------------------------------------------------------------------
def save_refarea_15(area, infodir):
    """Write the user-chosen TS reference area to info/15ref.txt (x1:x2/y1:y2)."""
    rx1, rx2, ry1, ry2 = [int(v) for v in area]
    ref15file = os.path.join(infodir, '15ref.txt')
    with open(ref15file, 'w') as f:
        print('{}:{}/{}:{}  # chosen interactively in step 15 (LiCSBAS v3)'.format(
            rx1, rx2, ry1, ry2), file=f)
    return ref15file


def swap_to_vstd_scaled(names, resultsdir, opt):
    """If requested and available, replace 'vstd' by 'vstd_scaled' in the load list."""
    if opt and 'vstd' in names:
        vscfile = os.path.join(resultsdir, 'vstd_scaled')
        if os.path.exists(vscfile):
            return [n if n != 'vstd' else 'vstd_scaled' for n in names]
        print('WARNING - --vstd_scaled was given but {} does not exist; using vstd.'.format(vscfile),
              file=sys.stderr, flush=True)
    return list(names)


def make_mask(names, gt_lt, data_dict, vel, bool_nan, n_pt_all, thre_dict, auto_adjust=True, verbose=True):
    """Compute the per-index mask product (1: valid, 0: masked) from the thresholds.

    Returns (mask_pt, mskd_rate). With auto_adjust, a threshold that would mask
    *all* pixels is lifted to the ceil of the minimum value (thre_dict is updated
    in place, as in the original behaviour).
    """
    mask_pt = np.ones_like(vel)[~bool_nan]
    mskd_rate = []
    for i, name in enumerate(names):
        _data = data_dict[name][~bool_nan]
        _thre = thre_dict[name]

        if gt_lt[i] == 'lt': ## coh_avg, n_unw, maxTlen
            ## Multiply -1 to treat as if gt
            _data = -1*_data
            _thre = -1*_thre

        ### First check if the thre masks not all pixels
        ### If all pixels are masked, change thre to the max/min value
        if auto_adjust:
            minvalue = np.nanmin(_data)
            if minvalue > _thre:
                if verbose:
                    print('\nAll pixels would be masked with {} thre of {}'.format(name, thre_dict[name]), flush=True)
                thre_dict[name] = np.ceil(minvalue)
                _thre = thre_dict[name]
                if gt_lt[i] == 'lt':
                    thre_dict[name] = -1*thre_dict[name]
                if verbose:
                    print('Automatically change the thre to {} (ceil of min value)'.format(thre_dict[name]), flush=True)

        ### Make mask for this index
        with warnings.catch_warnings(): ## To silence RuntimeWarning of nan<thre
            warnings.simplefilter('ignore', RuntimeWarning)
            _mask_pt = (_data <= _thre) # nan returns false
        mskd_rate.append((1-_mask_pt.sum()/n_pt_all)*100)
        mask_pt = mask_pt*_mask_pt
    return mask_pt, mskd_rate


#%% ---------------------------------------------------------------------------
#%% Interactive threshold selection (--interactive)
#%% ---------------------------------------------------------------------------
def _ensure_interactive_backend(candidates=None):
    """Make sure an interactive (event-capable) matplotlib backend is active.

    Raises Usage if none can be used (e.g. headless without a display).
    candidates may be given explicitly (used by the tests); otherwise the
    LICSBAS_INTERACTIVE_BACKEND env var - or the usual GUI backends.
    """
    import matplotlib
    try:
        get_ipython()  # noqa: F821
        ## inside a notebook: keep the kernel's backend (inline is display-only;
        ## for working sliders use e.g. %matplotlib qt)
        return
    except NameError:
        pass
    if candidates is None:
        env = os.environ.get('LICSBAS_INTERACTIVE_BACKEND', '').strip()
        candidates = [env] if env else ['TkAgg', 'qt', 'macosx']
    for cand in candidates:
        if not cand:
            continue
        try:
            matplotlib.use(cand, force=True)
            if matplotlib.get_backend().lower() in ('agg', 'pdf', 'svg', 'ps'):
                continue ## not interactive
            fig = plt.figure()
            fig.canvas.draw()
            plt.close(fig)
            return
        except Exception:
            continue
    raise Usage('--interactive needs a working interactive matplotlib backend (an '
                'event-capable window: e.g. "pip install PyQt5" for the Qt backend, or a '
                'python built with Tk; alternatively set LICSBAS_INTERACTIVE_BACKEND=<name>). '
                'None usable was found here - run without --interactive instead.')


_INTEGER_THRESHOLD_NAMES = {'n_unw', 'n_ifg_noloop', 'n_gap', 'n_gap_merged'}


def _normalise_interactive_threshold(name, value):
    if name in _INTEGER_THRESHOLD_NAMES:
        return int(round(value))
    return round(float(value), 2)


def _format_interactive_data_limit(name, value):
    if name in _INTEGER_THRESHOLD_NAMES:
        return '{:d}'.format(int(round(value)))
    return '{:.2f}'.format(value)


def interactive_threshold_picker(names, units, gt_lt, thre_dict, data_dict, vel, bool_nan,
                                 mask_pt_initial, n_pt_all, vmin=None, vmax=None,
                                 ref12area=None, ref13area=None, cmap_vel=None, n_im=None,
                                 wait=True):
    """Live threshold editor for step 15 (--interactive).

    Shows the same panels as mask_ts.png (vel.mskd, vel, mask + one per noise index)
    in an interactive matplotlib window. Each noise index has a slider and a live
    value label; moving any slider re-plots mask, vel.mskd and the index panels.
    Apply continues with the new thresholds (returned as a dict), Cancel aborts
    (returns None).

    With wait=False it returns the initial thresholds immediately (no blocking;
    useful in notebooks and tests).

    Left-dragging a box on either velocity panel (vel / vel.mskd) selects the TS
    reference area (same idea as _plot_ts.py, plain left-mouse drag). On Apply the
    chosen area is returned as '_refarea' and main() saves it to info/15ref.txt
    (used with precedence by step 16).
    """
    from matplotlib import gridspec
    from matplotlib.patches import Rectangle
    from matplotlib.widgets import Slider, RangeSlider, Button

    if cmap_vel is None:
        cmap_vel = cmc.roma.reversed()
    cmap_noise = 'viridis'

    n = len(names)
    ncols = max(3, n)

    ### vel color limits
    auto_vmin, auto_vmax = vmin is None, vmax is None
    if vmin is None:
        with np.errstate(invalid='ignore'):
            vmin = np.nanpercentile(vel, 1)
        if np.isnan(vmin):
            vmin = 0.0
        vmin = float(vmin)
    if vmax is None:
        with np.errstate(invalid='ignore'):
            vmax = np.nanpercentile(vel, 99)
        if np.isnan(vmax):
            vmax = vmin + 1.0
        vmax = float(vmax)
    if vmin >= vmax:
        if auto_vmin or auto_vmax:
            vmax = vmin + 1.0
        else:
            raise ValueError('vmin must be less than vmax for the interactive velocity display')

    finite_vel = vel[np.isfinite(vel)]
    if finite_vel.size:
        vel_slider_min = min(float(np.min(finite_vel)), vmin, vmax)
        vel_slider_max = max(float(np.max(finite_vel)), vmin, vmax)
    else:
        vel_slider_min, vel_slider_max = vmin, vmax
    if vel_slider_min == vel_slider_max:
        pad = max(abs(vel_slider_min), 1.0) * 1e-6
        vel_slider_min -= pad
        vel_slider_max += pad

    def _mk_mask(thre):
        mask_pt = np.ones_like(vel)[~bool_nan]
        for i, name in enumerate(names):
            _data = data_dict[name][~bool_nan]
            _thre = thre[name]
            if gt_lt[i] == 'lt':
                _data = -1*_data
                _thre = -1*_thre
            with warnings.catch_warnings():
                warnings.simplefilter('ignore', RuntimeWarning)
                mask_pt = mask_pt * (_data <= _thre)
        mask = np.ones_like(vel)*np.nan
        mask[~bool_nan] = mask_pt
        mask[vel==0] = 1
        vel_mskd = vel*mask
        vel_mskd[mask==0] = np.nan
        return mask, vel_mskd

    slider_limits = {}
    initial_thresholds = {}
    for name in names:
        values = data_dict[name][~bool_nan]
        values = values[np.isfinite(values)]
        if not values.size:
            raise ValueError('No finite values available for interactive threshold {}'.format(name))
        lo, hi = float(np.min(values)), float(np.max(values))
        if lo == hi:
            pad = max(abs(lo), 1.0) * 1e-6
            slider_lo, slider_hi = lo - pad, hi + pad
        else:
            slider_lo, slider_hi = lo, hi
        threshold = float(thre_dict[name])
        initial_thresholds[name] = _normalise_interactive_threshold(
            name, min(max(threshold, lo), hi))
        slider_limits[name] = (slider_lo, slider_hi, lo, hi, lo == hi)

    state = {'thre': initial_thresholds, 'applied': wait,
             'refarea': [int(v) for v in ref13area] if ref13area is not None else None}
    if wait:
        state['applied'] = False
    else:
        state['applied'] = True
    mask0, vel_mskd0 = _mk_mask(state['thre'])

    fig = plt.figure(figsize=(max(12.0, 1.5*ncols + 2), 13))
    gs = gridspec.GridSpec(
        7, ncols, figure=fig,
        height_ratios=[2.6, 2.1, 0.16, 0.5, 0.18, 0.18, 0.35])

    def _panel(ax, data, title, vmin_n, vmax_n, cmap, refarea=None, refcolor='black'):
        im = ax.imshow(data, vmin=vmin_n, vmax=vmax_n, cmap=cmap, interpolation='nearest')
        ax.set_title(title, fontsize=9)
        ax.set_xticklabels([])
        ax.set_yticklabels([])
        if refarea is not None:
            rx1, rx2, ry1, ry2 = refarea
            if (rx2-rx1) < 5 and (ry2-ry1) < 5:
                lw, rx1, rx2, ry1, ry2 = 2, rx1-1, rx2+1, ry1-1, ry2+1
            else:
                lw = 1
            patch = Rectangle((rx1-0.5, ry1-0.5), rx2-rx1, ry2-ry1, fill=False,
                              edgecolor=refcolor, linewidth=lw)
            if refcolor == 'black':
                patch._licsbas_ref = True  # replaceable by the interactive ref-drag
            ax.add_patch(patch)
        return im

    ### Top row: mask / vel / vel.mskd, with the velocity colorbar shared.
    top_gs = gs[0, :].subgridspec(
        1, 5, width_ratios=[0.95, 0.95, 0.95, 0.06, 0.36], wspace=0.28)
    ax_mask = fig.add_subplot(top_gs[0, 0])
    ax_vel = fig.add_subplot(top_gs[0, 1])
    ax_vmskd = fig.add_subplot(top_gs[0, 2])
    im_mask = _panel(ax_mask, mask0, 'mask', 0, 1, cmap_noise, ref13area, 'black')
    im_vel = _panel(ax_vel, vel, 'vel', vmin, vmax, cmap_vel, ref13area, 'black')
    im_vmskd = _panel(ax_vmskd, vel_mskd0, 'vel.mskd', vmin, vmax, cmap_vel, ref13area, 'black')
    vel_cax = fig.add_subplot(top_gs[0, 3])
    vel_cbar = fig.colorbar(im_vmskd, cax=vel_cax, orientation='vertical')
    vel_cbar.set_label('mm/year')
    limit_ax = fig.add_subplot(top_gs[0, 4])
    vel_range_slider = RangeSlider(
        limit_ax, 'vmin / vmax', vel_slider_min, vel_slider_max,
        valinit=(vmin, vmax), valfmt='%.2f', orientation='vertical')
    if ref12area is not None:
        rx1, rx2, ry1, ry2 = ref12area
        ax_mask.add_patch(Rectangle((rx1-0.5, ry1-0.5), rx2-rx1, ry2-ry1, fill=False,
                                    edgecolor='red', linewidth=1))

    ### Index panels + sliders + live value labels
    ind_info = []
    for i, name in enumerate(names):
        disp = data_dict[name]
        if not (name == 'coh_avg' or name == 'n_unw'):
            disp = disp.copy()
            disp[bool_nan] = np.nan
        if gt_lt[i] == 'lt':
            cmap_n = cmap_noise
            vmin_n = state['thre'][name]*0.8
            vmax_n = float(np.nanmax(disp)) if np.isfinite(np.nanmax(disp)) else state['thre'][name]
        else:
            cmap_n = 'viridis_r'
            vmin_n = 0
            vmax_n = state['thre'][name]*1.2
        if name in ['n_loop_err_rat', 'loop_ph_avg_abs', 'n_loop_err']:
            ref_a, ref_c = ref12area, 'red'
        elif name in ['resid_rms', 'vstd']:
            ref_a, ref_c = ref13area, 'black'
        else:
            ref_a, ref_c = None, None
        ax_i = fig.add_subplot(gs[1, i])
        panel_title = '{} {}'.format(name, units[i]).strip()
        im_i = _panel(ax_i, disp, panel_title,
                      vmin_n, vmax_n, cmap_n, ref_a, ref_c)

        cax = fig.add_subplot(gs[2, i])
        fig.colorbar(im_i, cax=cax, orientation='horizontal')

        slider_lo, slider_hi, data_lo, data_hi, constant_data = slider_limits[name]
        sax = fig.add_subplot(gs[3, i])
        valstep = 1 if name in _INTEGER_THRESHOLD_NAMES else 0.01
        slider = Slider(sax, '', slider_lo, slider_hi, valinit=state['thre'][name],
                        valfmt='%.0f' if name in _INTEGER_THRESHOLD_NAMES else '%.2f',
                        valstep=valstep)
        slider.valtext.set_visible(False)
        if constant_data:
            slider.set_active(False)

        range_ax = fig.add_subplot(gs[4, i])
        range_ax.axis('off')
        range_ax.text(
            0.5, 0.5, 'min: {}   max: {}'.format(
                _format_interactive_data_limit(name, data_lo),
                _format_interactive_data_limit(name, data_hi)),
                      ha='center', va='center', fontsize=7)

        value_ax = fig.add_subplot(gs[5, i])
        value_ax.axis('off')
        lab = value_ax.text(0.5, 0.5, '', ha='center', va='center',
                            fontsize=9, family='monospace')
        ind_info.append({'name': name, 'ax': ax_i, 'im': im_i, 'lt': gt_lt[i] == 'lt',
                         'unit': units[i], 'lab': lab, 'slider': slider})

    def _set_value_label(info):
        info['lab'].set_text('{:g}'.format(state['thre'][info['name']]))
    for info in ind_info:
        _set_value_label(info)

    def refresh(*_):
        ## recompute mask / vel.mskd with the current slider values
        mask, vel_mskd = _mk_mask(state['thre'])
        im_mask.set_data(mask)
        im_vmskd.set_data(vel_mskd)
        for info in ind_info:
            thr = state['thre'][info['name']]
            info['ax'].set_title(
                '{} {}'.format(info['name'], info['unit']).strip(), fontsize=9)
            if info['lt']:
                info['im'].set_clim(thr*0.8, info['im'].get_clim()[1])
            else:
                info['im'].set_clim(0, thr*1.2)
            _set_value_label(info)
        n_kept = int(np.nansum(mask))
        sup.set_text('LiCSBAS 15 - interactive mask: {:,} / {:,} px kept ({:.1f}%)'.format(
            n_kept, int(n_pt_all), 100.0*n_kept/max(1, int(n_pt_all))))
        fig.canvas.draw_idle()

    def update_velocity_limits(values):
        low, high = map(float, values)
        im_vel.set_clim(low, high)
        im_vmskd.set_clim(low, high)
        fig.canvas.draw_idle()

    vel_range_slider.on_changed(update_velocity_limits)

    ### Reference-area selection: left-drag a box on the velocity panels
    height, width = vel.shape
    ref_patch_axes = [ax_mask, ax_vel, ax_vmskd]

    def _draw_ref(ax_):
        for patch in list(ax_.patches):
            if getattr(patch, '_licsbas_ref', False):
                patch.remove()
        ra = state['refarea']
        if ra is None:
            return
        rx1, rx2, ry1, ry2 = ra
        if (rx2 - rx1) < 5 and (ry2 - ry1) < 5:
            lw, rx1, rx2, ry1, ry2 = 2, rx1-1, rx2+1, ry1-1, ry2+1
        else:
            lw = 1
        patch = Rectangle((rx1-0.5, ry1-0.5), rx2-rx1, ry2-ry1, fill=False,
                          edgecolor='black', linewidth=lw)
        patch._licsbas_ref = True
        ax_.add_patch(patch)

    def _ref_drag(eclick, erelease):
        x1, x2 = sorted((float(eclick.xdata), float(erelease.xdata)))
        y1, y2 = sorted((float(eclick.ydata), float(erelease.ydata)))
        if x1 == x2 or y1 == y2:
            print('Please draw a box with some extent.', flush=True)
            return
        xx1 = int(min(max(int(round(x1)), 0), width - 1))
        xx2 = int(min(max(int(round(x2)), 0), width - 1))
        yy1 = int(min(max(int(round(y1)), 0), height - 1))
        yy2 = int(min(max(int(round(y2)), 0), height - 1))
        if np.all(np.isnan(np.asarray(vel)[yy1:yy2+1, xx1:xx2+1])):
            print('Selected ref {}:{}/{}:{} has all-nan velocity!! Reselect a different area.'.format(
                xx1, xx2, yy1, yy2), flush=True)
            return
        state['refarea'] = [xx1, xx2, yy1, yy2]
        for ax_ in ref_patch_axes:
            _draw_ref(ax_)
        sup_ref.set_text('Ref area: {}:{}/{}:{}   (left-drag on the vel panels to change it; '
                         'saved to info/15ref.txt on Apply)'.format(xx1, xx2, yy1, yy2))
        fig.canvas.draw_idle()

    from matplotlib.widgets import RectangleSelector
    for ax_ in (ax_vel, ax_vmskd):
        RectangleSelector(ax_, _ref_drag, useblit=True, button=[1],
                          spancoords='pixels', interactive=False)
    if state['refarea'] is not None:
        sup_ref = fig.text(1.0, 0.015,
                           'Ref area: {}:{}/{}:{}   (left-drag on the vel panels to change it; '
                           'saved to info/15ref.txt on Apply)'.format(*state['refarea']),
                           fontsize=9, ha='right', va='bottom')
    else:
        sup_ref = fig.text(1.0, 0.015,
                           'No ref area yet - left-drag a box on the vel panels to select one.',
                           fontsize=9, ha='right', va='bottom')

    ### bind sliders: value -> state, then refresh everything
    for info in ind_info:
        def on_change(event, info=info):
            state['thre'][info['name']] = _normalise_interactive_threshold(
                info['name'], info['slider'].val)
            refresh()
        info['slider'].on_changed(on_change)

    ### Apply / Cancel
    bax1 = fig.add_subplot(gs[6, max(0, ncols-2)])
    bax2 = fig.add_subplot(gs[6, ncols-1])
    btn_cancel = Button(bax1, 'Cancel', color='#cccccc', hovercolor='#eeeeee')
    btn_apply = Button(bax2, 'Apply', color='#9be89b', hovercolor='#d6f5d6')

    def on_apply(event):
        state['applied'] = True
        plt.close(fig)

    def on_cancel(event):
        state['applied'] = False
        plt.close(fig)

    btn_apply.on_clicked(on_apply)
    btn_cancel.on_clicked(on_cancel)

    sup = fig.suptitle('', fontsize=11, x=0.5)
    refresh()

    _refarea = tuple(state['refarea']) if state['refarea'] is not None else None

    if not wait:
        ## dry-run / notebook-instantiation mode: return the current (initial) thresholds
        plt.close(fig)
        return dict(state['thre'], _vmin=float(vel_range_slider.val[0]),
                    _vmax=float(vel_range_slider.val[1]), _refarea=_refarea)

    plt.show(block=True)
    if not state['applied']:
        print('\nInteractive mask setting was cancelled.', flush=True)
        return None
    thre = dict(state['thre'], _vmin=float(vel_range_slider.val[0]),
                _vmax=float(vel_range_slider.val[1]), _refarea=_refarea)
    if n_im and 'n_unw' in thre:
        thre['n_unw_r'] = thre['n_unw']/float(n_im)
    return thre


#%% Main
def main(argv=None):
   
    #%% Check argv
    if argv == None:
        argv = sys.argv
        
    start = time.time()
    print("\n{} ver{} {} {}".format(os.path.basename(argv[0]), ver, date, author), flush=True)
    print("{} {}".format(os.path.basename(argv[0]), ' '.join(argv[1:])), flush=True)


    #%% Set default
    tsadir = []
    thre_dict = {}
    vmin = None
    vmax = None
    use_coh_freq = False
    keep_isolated = False
    auto_adjust = True
    n_gap_use_merged = False
    sbovl = False
    sbovl_abs = False
    interactive = False
    vstd_scaled_opt = False
    cmap_vel = cmc.roma.reversed()
    cmap_noise = 'viridis'
    cmap_noise_r = 'viridis_r'
    # tide = False
    # iono = False
    
    #%% Read options
    try:
        try:
            opts, args = getopt.getopt(argv[1:], "ht:c:u:v:g:i:l:L:r:T:s:", ["version", "help", "vmin=", "vmax=", "avg_phase_bias=", "use_coh_freq", "keep_isolated", "noautoadjust","n_gap_use_merged","sbovl", "sbovl_abs", "tide", "iono", "interactive", "vstd_scaled"])
        except getopt.error as msg:
            raise Usage(msg)
        for o, a in opts:
            if o == '-h' or o == '--help':
                print(__doc__)
                return 0
            elif o == '-t':
                tsadir = a
            elif o == '-c':
                thre_dict['coh_avg'] = float(a)
            elif o == '-u':
                thre_dict['n_unw_r'] = float(a)
            elif o == '-v':
                thre_dict['vstd'] = float(a)
            elif o == '-T':
                thre_dict['maxTlen'] = float(a)
            elif o == '-g':
                thre_dict['n_gap'] = int(a)
            elif o == '-s':
                thre_dict['stc'] = float(a)
            elif o == '-i':
                thre_dict['n_ifg_noloop'] = int(a)
            elif o == '-l':
                thre_dict['n_loop_err'] = int(a)   # TODO: after checking use of the ratio, remove this param and use the ratio only (below)
            elif o == '-L':
                thre_dict['n_loop_err_rat'] = float(a)
                #thre_dict['n_nullify_rat'] = float(a)  # 2024/01: n_loop_err_Rat is now before nullification
            elif o == '-r':
                thre_dict['resid_rms'] = float(a)
            elif o == '--avg_phase_bias':
                thre_dict['loop_ph_avg_abs'] = float(a)
            elif o == '--vmin':
                vmin = float(a)
            elif o == '--vmax':
                vmax = float(a)
            elif o == '--use_coh_freq':
                use_coh_freq = True
                print('not used yet')
            elif o == '--keep_isolated':
                keep_isolated = True
            elif o == '--noautoadjust':
                auto_adjust = False
            elif o == '--n_gap_use_merged':
                n_gap_use_merged = True
            elif o == '--sbovl':
                sbovl = True
            elif o == '--sbovl_abs':
                sbovl = True
                sbovl_abs = True
            elif o == '--interactive':
                interactive = True
            elif o == '--vstd_scaled':
                vstd_scaled_opt = True
            # elif o == '--tide':
            #     tide = True
            # elif o == '--iono':
            #     iono = True

        if not tsadir:
            raise Usage('No tsa directory given, -t is not optional!')
        elif not os.path.isdir(tsadir):
            raise Usage('No {} dir exists!'.format(tsadir))
        elif not os.path.isdir(os.path.join(tsadir, 'results')):
            raise Usage('No results dir exists in {}!'.format(tsadir))

    except Usage as err:
        print("\nERROR:", file=sys.stderr, end='')
        print("  "+str(err.msg), file=sys.stderr)
        print("\nFor help, use -h or --help.\n", file=sys.stderr)
        return 2
 

    #%% Directory and file setting and get info
    tsadir = os.path.abspath(tsadir)
    resultsdir = os.path.join(tsadir,'results')

    inparmfile = os.path.join(tsadir, 'info', '13parameters.txt')
    if not os.path.exists(inparmfile):  ## for old LiCSBAS13 <v1.2
        inparmfile = os.path.join(tsadir, 'info', 'parameters.txt')
    outparmfile = os.path.join(tsadir, 'info', '15parameters.txt')
    maskts_png = os.path.join(tsadir,'mask_ts.png')
    maskts2_png = os.path.join(tsadir,'mask_ts_masked.png')
    
    if not n_gap_use_merged:
        ngapfile = 'n_gap'
    else:
        ngapfile = 'n_gap_merged'
    
    # rearranging:
    if sbovl:
        print(f'sbovl active so there is no n_loop_err_rat threshold')
        names = ['coh_avg', 'n_unw', 'vstd', 'maxTlen', ngapfile, 'stc', 'n_ifg_noloop', 'resid_rms']
        units = ['', '', 'mm/yr', 'yr', '', 'mm', '', 'mm']
    elif os.path.exists(os.path.join(resultsdir, 'n_loop_err_rat')):
        names = ['coh_avg', 'n_unw', 'vstd', 'maxTlen', ngapfile, 'stc', 'n_ifg_noloop', 'n_loop_err_rat', 'resid_rms']
    elif os.path.exists(os.path.join(resultsdir, 'n_loop_err')):
        names = ['coh_avg', 'n_unw', 'vstd', 'maxTlen', ngapfile, 'stc', 'n_ifg_noloop', 'n_loop_err', 'resid_rms']
        names = ['coh_avg', 'n_unw', 'vstd', 'maxTlen', ngapfile, 'stc', 'n_ifg_noloop', 'n_loop_err', 'resid_rms']
    else:
        raise Usage('no n_loop_err information - cancelling. Please rerun step 12 or contact dev team on recommendations how to skip this step.')
    names = swap_to_vstd_scaled(names, resultsdir, vstd_scaled_opt)
    units = ['', '', 'mm/yr', 'yr', '', 'mm', '', '', 'mm']
    if sbovl:
        gt_lt = ['lt', 'lt', 'gt', 'lt', 'gt', 'gt', 'gt', 'gt'] 
    else:    
        gt_lt = ['lt', 'lt', 'gt', 'lt', 'gt', 'gt', 'gt', 'gt', 'gt']  ## > or <
    ## gt: greater values than thre are masked
    ## lt: more little values than thre are masked (coh_avg, n_unw, maxTlen)

    if 'n_loop_err' in thre_dict and 'n_loop_err' not in names:
        names += ['n_loop_err']
        units += ['']
        gt_lt += ['gt']

    if 'loop_ph_avg_abs' in thre_dict:
        names += ['loop_ph_avg_abs']
        units += ['rad']
        gt_lt += ['gt']

    ### Get size and ref
    width = int(io_lib.get_param_par(inparmfile, 'range_samples'))
    length = int(io_lib.get_param_par(inparmfile, 'azimuth_lines'))
    wavelength = float(io_lib.get_param_par(inparmfile, 'wavelength'))

    n_im = int(io_lib.get_param_par(inparmfile, 'n_im'))

    # %% Get both 12 and 13 ref points, used only for plotting:
    infodir = os.path.join(tsadir, 'info')
    ref12file = os.path.join(infodir, '120ref.txt') # first checking if the 120ref exists (would be prioritised by step 12)
    if not os.path.exists(ref12file):
        ref12file = os.path.join(infodir, '12ref.txt')
    ref13file = os.path.join(infodir, '13ref.txt')

    with open(ref12file, "r") as f:
        ref12area = f.read().split()[0]  # str, x1/x2/y1/y2

    ref12x1, ref12x2, ref12y1, ref12y2 = [int(s) for s in re.split('[:/]', ref12area)]

    with open(ref13file, "r") as f:
        ref13area = f.read().split()[0]  # str, x1/x2/y1/y2

    ref13x1, ref13x2, ref13y1, ref13y2 = [int(s) for s in re.split('[:/]', ref13area)]


    #%% Determine default thresholds depending on frequency band
    if not 'maxTlen' in thre_dict: thre_dict['maxTlen'] = 1

    if (not 'n_loop_err_rat' in thre_dict) and ('n_loop_err_rat' in names):
        thre_dict['n_loop_err_rat'] = 0.7
    if not 'n_ifg_noloop' in thre_dict:
        try:
            thre_dict['n_ifg_noloop'] = len(os.listdir(os.path.join(tsadir, '12no_loop_ifg_ras')))+1
        except:
            thre_dict['n_ifg_noloop'] = 500

    if wavelength > 0.2: ## L-band
        if not 'coh_avg' in thre_dict: thre_dict['coh_avg'] = 0.01
        if not 'n_unw_r' in thre_dict: thre_dict['n_unw_r'] = 1.0
        if not 'vstd' in thre_dict: thre_dict['vstd'] = 200
        if not 'n_gap' in thre_dict: thre_dict['n_gap'] = 1
        if not 'stc' in thre_dict: thre_dict['stc'] = 10
        if (not 'n_loop_err' in thre_dict) and ('n_loop_err' in names): thre_dict['n_loop_err'] = 1
        if not 'resid_rms' in thre_dict: thre_dict['resid_rms'] = 10
    if wavelength < 0.2: ## C-band
        if not 'coh_avg' in thre_dict: thre_dict['coh_avg'] = 0.15
        if not 'n_unw_r' in thre_dict: thre_dict['n_unw_r'] = 1.5
        if not 'vstd' in thre_dict: thre_dict['vstd'] = 100
        if not 'n_gap' in thre_dict: thre_dict['n_gap'] = 10
        if not 'stc' in thre_dict: thre_dict['stc'] = 10 # tested as more appropriate
        if not sbovl:
            if (not 'n_loop_err' in thre_dict) and ('n_loop_err' in names): thre_dict['n_loop_err'] = 5
        if not 'resid_rms' in thre_dict: thre_dict['resid_rms'] = 15
    
    thre_dict['n_unw'] = int(n_im*thre_dict['n_unw_r'])
    if n_gap_use_merged:
        thre_dict['n_gap_merged'] = thre_dict.pop('n_gap')
    
    #%% Read data
    # breakpoint()
    if sbovl_abs:
        velfile = os.path.join(resultsdir,'bootvel_abs')
        print(f'Using {velfile}')
    else:
        velfile = os.path.join(resultsdir,'vel')
        print(f'Using {velfile}')

    if not os.path.exists(velfile):
        raise FileNotFoundError(f"Velocity file not found: {velfile}")
    
    vel = io_lib.read_img(velfile, length, width)
    bool_nan = np.isnan(vel)
    bool_nan[vel==0] = True ## Ref point. Unmask later
    n_pt_all = (~bool_nan).sum() ## Number of unnan points

    data_dict = {}
    for name in names:
        file = os.path.join(resultsdir, name)
        data_dict[name] = io_lib.read_img(file, length, width)

    ## stc is always nan at isolted pixels.
    if keep_isolated:
        ## Give 0 to keep isolated pixels
        data_dict['stc'][np.isnan(data_dict['stc'])] = 0
    else:
        ## Give stc_thre to remove isolated pixels
        data_dict['stc'][np.isnan(data_dict['stc'])] = thre_dict['stc']+1
        

    #%% Make mask
    mask_pt, mskd_rate = make_mask(names, gt_lt, data_dict, vel, bool_nan, n_pt_all,
                                   thre_dict, auto_adjust=auto_adjust)

    #%% Interactive threshold selection (optional, --interactive)
    if interactive:
        try:
            _ensure_interactive_backend()
        except Usage as err:
            print("\nERROR:", file=sys.stderr, end='')
            print("  " + str(err.msg), file=sys.stderr)
            print("\nFor help, use -h or --help.\n", file=sys.stderr)
            return 2
        chosen = interactive_threshold_picker(
            names, units, gt_lt, thre_dict, data_dict, vel, bool_nan, mask_pt, n_pt_all,
            vmin=vmin, vmax=vmax,
            ref12area=(ref12x1, ref12x2, ref12y1, ref12y2),
            ref13area=(ref13x1, ref13x2, ref13y1, ref13y2),
            cmap_vel=cmap_vel, n_im=n_im)
        if chosen is None:
            print('\nInteractive mask setting was CANCELLED - nothing was written.', file=sys.stderr)
            return 2
        vmin = chosen.pop('_vmin', vmin)
        vmax = chosen.pop('_vmax', vmax)
        ref15 = chosen.pop('_refarea', None)
        if ref15 is not None:
            ref15file = save_refarea_15(ref15, infodir)
            ref13x1, ref13x2, ref13y1, ref13y2 = ref15  # reflect the new ref in this run's plots
            print('\nRef area saved to info/15ref.txt - step 16 will use it as the TS reference.', flush=True)
        for k, v in chosen.items():
            thre_dict[k] = v
        if 'n_unw' in thre_dict and n_im:
            thre_dict['n_unw_r'] = thre_dict['n_unw'] / float(n_im)
        print('\nUsing the interactively chosen thresholds:', flush=True)
        for name in names:
            print('  {:12s} : {}'.format(name, thre_dict[name]), flush=True)
        ## the user has explicitly chosen the thresholds: do not auto-adjust them away
        mask_pt, mskd_rate = make_mask(names, gt_lt, data_dict, vel, bool_nan, n_pt_all,
                                       thre_dict, auto_adjust=False)

    ### Make total mask
    mask = np.ones_like(vel)*np.nan
    mask[~bool_nan] = mask_pt  #1:valid, 0:masked, nan:originally nan
    mask[vel==0] = 1 ## Retrieve ref point

    ### Apply mask
    vel_mskd = vel*mask
    vel_mskd[mask==0] = np.nan
        
    ### Count total mask
    n_nomask = int(np.nansum(mask))
    rate_nomask = n_nomask/n_pt_all*100


    #%% Stdout and save info
    with open(outparmfile, "w") as f:
        print('')
        print('Noise index    : Threshold  (rate to be masked)')
        print('Noise index    : Threshold  (rate to be masked)', file=f)
        for i, name in enumerate(names):
            print('- {:12s} : {:4} {:5} ({:4.1f}%)'.format(name, thre_dict[name], units[i], mskd_rate[i]))
            print('- {:12s} : {:4} {:5} ({:4.1f}%)'.format(name, thre_dict[name], units[i], mskd_rate[i]), file=f)
        print('')
        print('', file=f)
        print('Masked pixels  : {}/{} ({:.1f}%)'.format(n_pt_all-n_nomask, n_pt_all, 100-rate_nomask))
        print('Masked pixels  : {}/{} ({:.1f}%)'.format(n_pt_all-n_nomask, n_pt_all, 100-rate_nomask), file=f)
        print('Kept pixels    : {}/{} ({:.1f}%)\n'.format(n_nomask, n_pt_all, rate_nomask), flush=True)
        print('Kept pixels    : {}/{} ({:.1f}%)\n'.format(n_nomask, n_pt_all, rate_nomask), file=f)

    if n_nomask == 1:
        print('All pixels are masked!!', file=sys.stderr)
        print('Try again with different threshold.\n', file=sys.stderr)
        return 1


    #%% Prepare for png
    ## Set color range for vel
    if vmin is None: ## auto
        vmin = np.nanpercentile(vel_mskd, 1)
        if np.isnan(vmin): ## In case no data in vel_mskd
            vmin = np.nanpercentile(vel, 1)
    if vmax is None: ## auto
        vmax = np.nanpercentile(vel_mskd, 99)
        if np.isnan(vmax): ## In case no data in vel_mskd 
            vmax = np.nanpercentile(vel, 1)
        

    #%% Output thumbnail png
    if length > width:
        figsize_y = 9
        if len(names) == 12:
            figsize_x = int(figsize_y*4/3*width/length+2)
        else:
            figsize_x = int(figsize_y * 5 / 3 * width / length + 2)   # adding extra column
        if figsize_x < 6: figsize_x = 6
    else:
        figsize_x = 12
        if len(names) == 12:
            figsize_y = int(figsize_x/4*3*length/width)
        else:
            figsize_y = int(figsize_x / 5 * 3 * length / width)
        if figsize_y < 4: figsize_y = 4
    
    fig = plt.figure(figsize = (figsize_x, figsize_y))
    fig2 = plt.figure(figsize = (figsize_x, figsize_y))

    ##First 3; vel.mskd, vel, mask
    data = [vel_mskd, vel, mask]
    titles = ['vel.mskd', 'vel', 'mask']
    vmins = [vmin, vmin, 0]
    vmaxs = [vmax, vmax, 1]
    cmaps = [cmap_vel, cmap_vel, cmap_noise]
    refarea = (ref13x1, ref13x2, ref13y1, ref13y2)
    refcolor = 'black'
    for i in range(3):
        ax1 = add_subplot(fig, i, data[i], vmins[i], vmaxs[i], cmaps[i], titles[i], refarea, refcolor)
        i2 = 0 if i==1 else 1 if i==0 else 2 # inv vel and vel.mskd
        ax2 = add_subplot(fig2, i2, data[i], vmins[i], vmaxs[i], cmaps[i], titles[i], refarea, refcolor)
    # for mask, also show the previous refarea from step 12:
    rect1 = Rectangle((ref12x1 - 0.5, ref12y1 - 0.5), ref12x2 - ref12x1, ref12y2 - ref12y1, fill=False, edgecolor='red',
                     linewidth=1)
    rect2 = Rectangle((ref12x1 - 0.5, ref12y1 - 0.5), ref12x2 - ref12x1, ref12y2 - ref12y1, fill=False, edgecolor='red',
                      linewidth=1)
    ax1.add_patch(rect1)
    ax2.add_patch(rect2)


    ## Next 9+ noise indices
    mask_nan = mask.copy()
    mask_nan[mask==0] = np.nan
    for i, name in enumerate(names):
        data = data_dict[name]
        ## Mask nan in vel for each indeces except coh_avg and n_unw
        if not name == 'coh_avg' and not name == 'n_unw':
            data[bool_nan] = np.nan
        
        if gt_lt[i] == 'lt': ## coh_avg, n_unw, maxTlen
            cmap = cmap_noise
            vmin_n = thre_dict[name]*0.8
            vmax_n = np.nanmax(data)
        else:
            cmap = cmap_noise_r
            vmin_n = 0
            vmax_n = thre_dict[name]*1.2

        # add refp12(0) for loop_err, and refp13 for resid_rms:
        # max: # names = ['coh_avg', 'n_unw', 'vstd', 'maxTlen', 'n_gap', 'stc', 'n_ifg_noloop', 'n_loop_err_rat', 'resid_rms', 'loop_ph_avg_abs', 'n_loop_err' ]
        if name in ['n_loop_err_rat', 'loop_ph_avg_abs', 'n_loop_err']:
            refarea = (ref12x1, ref12x2, ref12y1, ref12y2)
            refcolor = 'red'
        elif name in ['resid_rms', 'vstd']:
            refarea = (ref13x1, ref13x2, ref13y1, ref13y2)
            refcolor = 'black'
        else:
            refarea = None
            refcolor = None

        title = '{} {}({})'.format(name, units[i], thre_dict[name])
        add_subplot(fig, i+3, data, vmin_n, vmax_n, cmap, title, refarea, refcolor)
        add_subplot(fig2, i+3, data*mask_nan, vmin_n, vmax_n, cmap, title, refarea, refcolor)
        #i+3 because 3 data already plotted
              

    fig.tight_layout()
    fig.savefig(maskts_png)
    fig2.tight_layout()
    fig2.savefig(maskts2_png)
    
#    plt.close(fig=fig)

    
    #%% Output vel.mskd and mask
    velmskdfile = velfile + '.mskd'
    vel_mskd.tofile(velmskdfile)

    pngfile = velmskdfile+'.png'
    title = 'Masked velocity (mm/yr)'
    plot_lib.make_im_png(vel_mskd, pngfile, cmap_vel, title, vmin, vmax, cbar_label='mm/yr')


    maskfile = os.path.join(resultsdir,'mask')
    mask.tofile(maskfile)

    pngfile = maskfile+'.png'
    title = 'Mask'
    plot_lib.make_im_png(mask, pngfile, cmap_noise, title, 0, 1)

    
    #%% Finish
    elapsed_time = time.time()-start
    hour = int(elapsed_time/3600)
    minite = int(np.mod((elapsed_time/60),60))
    sec = int(np.mod(elapsed_time,60))
    print("\nElapsed time: {0:02}h {1:02}m {2:02}s".format(hour,minite,sec))

    print('\n{} Successfully finished!!\n'.format(os.path.basename(argv[0])))
    print('Output png: {}\n'.format(os.path.relpath(maskts_png)), flush=True)


#%% main
if __name__ == "__main__":
    sys.exit(main())
