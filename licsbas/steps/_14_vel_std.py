#!/usr/bin/env python3
"""

========
Overview
========
This script calculates the standard deviation of the velocity by the bootstrap method and STC (spatio-temporal consistency; Hanssen et al., 2008).
Optionally, it can improve velocity estimates using RANSAC algorithm
===============
Input & output files
===============
Inputs in TS_GEOCml*/ :
 - cum.h5 : Cumulative displacement (time-series) in mm

Outputs in TS_GEOCml*/results/ :
 - vstd[.png] : Std of velocity in mm/yr
 - stc[.png]  : Spatio-temporal consistency in mm
 - bootvel[.png]  : Bootstrapped velocity in mm/yr
 [- vel2[.png], intercept2: Velocity and intercept after RANSAC outlier-free regression]

=====
Usage
=====
LiCSBAS14_vel_std.py -t tsadir [-i cumfile] [--mem_size float] [--gpu] [--ransac] [--skipexisting] [--sbovl] [--sbovl_abs] [--vstd_ref_scale] 

 -t  Path to the TS_GEOCml* dir.
 -i  Path to cum file (Default: cum.h5)
 --mem_size   Max memory size for each patch in MB. (Default: 4000)
 --gpu        Use GPU (Need cupy module)
 --ransac     Recalculate velocity free from outliers (use RANSAC algorithm)
 --skipexisting  Skip if exists
 --sbovl      sbovl option
 --sbovl_abs  recalculate the absolute velocity of sbovl, referecing steps are skipped!
 --bootnum    Number of bootstrap iterations (Default: 100)
 --vstd_ref_scale
     Scale vstd by removing the reference effect: fit a semivariogram
     (spherical/exponential/linear) of vstd vs distance from the reference area
     and write results/vstd_scaled (use it in step 15 with --vstd_scaled).
     Same core as the `licsbas-remove-reference-effect-from-vstd` script.
"""
#%% Change log
'''
20250404 Muhammet Nergizci, Uni of Leeds
 - Multi-cumfile support added with suffix-based output
20250324 Muhammet Nergizci, Uni of Leeds
 - sbovl flag adding, ransac small debug
20241115 ML, UoL
 - Adding some additional layers (n_gap_merged)
v1.3 20221115 Milan Lazecky, Uni of Leeds
 - Add RANSAC option
v1.2 20210309 Yu Morishita, GSI
 - Add GPU option
v1.1 20190805 Yu Morishita, Uni of Leeds and GSI
 - Bag fix of stc calculation with overlapping
v1.0 20190725 Yu Morishita, Uni of Leeds and GSI
 - Original implementation
'''

#%% Import
from licsbas.meta import *
import getopt
import os
import sys
import time
import h5py as h5
import numpy as np
import datetime as dt
import cmcrameri.cm as cmc
from licsbas import io_lib
from licsbas import inv_lib
from licsbas import tools_lib
from licsbas import plot_lib

class Usage(Exception):
    """Usage context manager"""
    def __init__(self, msg):
        self.msg = msg


def _ts_pixel_spacing_m(tsadir, length, width):
    """On-the-ground pixel size (m) of the TS grid.

    Try in order:
      1. TS info/13parameters.txt keys pixel_spacing_r / pixel_spacing_a
         (written by v3 step 13);
      2. the GEOC* directory next to the TS dir (TS_GEOCml1 → GEOCml1), from
         its EQA.dem_par (geocoded grid) or slc.mli.par (radar grid).
    Raises a descriptive error if none of these work.
    """
    infodir = os.path.join(tsadir, 'info')
    par13 = os.path.join(infodir, '13parameters.txt')
    if os.path.exists(par13):
        try:
            pr = float(io_lib.get_param_par(par13, 'pixel_spacing_r'))
            pa = float(io_lib.get_param_par(par13, 'pixel_spacing_a'))
            if np.isfinite(pr) and np.isfinite(pa) and pr > 0 and pa > 0:
                return pr, pa
        except Exception:
            pass  # key missing / unreadable -> try the GEOC grid below
    base = os.path.basename(os.path.normpath(tsadir))
    geocname = base[3:] if base.startswith('TS_') else base
    geocdir = os.path.join(os.path.dirname(os.path.normpath(tsadir)), geocname)
    dempar = os.path.join(geocdir, 'EQA.dem_par')
    if os.path.exists(dempar):
        try:
            width_geo = int(io_lib.get_param_par(dempar, 'width'))
            length_geo = int(io_lib.get_param_par(dempar, 'nlines'))
            if width_geo == width and length_geo == length:  # geocoded grid
                dlat = float(io_lib.get_param_par(dempar, 'post_lat'))
                dlon = float(io_lib.get_param_par(dempar, 'post_lon'))
                lat1 = float(io_lib.get_param_par(dempar, 'corner_lat'))
                ra = float(io_lib.get_param_par(dempar, 'ellipsoid_ra'))
                recip_f = float(io_lib.get_param_par(dempar, 'ellipsoid_reciprocal_flattening'))
                rb = ra * (1 - 1.0 / recip_f)  # polar radius
                centerlat = lat1 + dlat * (length / 2)
                pix_r = 2 * np.pi * ra / 360 * abs(dlon) * np.cos(np.deg2rad(centerlat))
                pix_a = 2 * np.pi * rb / 360 * abs(dlat)
                return pix_r, pix_a
        except Exception:
            pass  # keys missing -> radar-grid fallback
        try:
            mlipar = os.path.join(geocdir, 'slc.mli.par')
            pix_r_org = float(io_lib.get_param_par(mlipar, 'range_pixel_spacing'))
            pix_a = float(io_lib.get_param_par(mlipar, 'azimuth_pixel_spacing'))
            inc_agl = float(io_lib.get_param_par(mlipar, 'incidence_angle'))
            return pix_r_org / np.sin(np.deg2rad(inc_agl)), pix_a
        except Exception:
            pass
    raise RuntimeError(
        "could not determine the on-the-ground pixel size for --vstd_ref_scale: "
        "TS info/13parameters.txt has no usable 'pixel_spacing_r/a' (re-run v3 step 13 "
        "to regenerate it) and no GEOC*/EQA.dem_par was found next to the TS dir.")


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
    memory_size = 4000
    gpu = False
    ransac = False
    cmap_noise_r = 'viridis_r'
    cumfile = False
    skipexisting = False
    sbovl = False
    sbovl_abs = False
    bootnum = 100
    vstd_ref_scale = False
    
    #%% Read options
    try:
        try:
            opts, args = getopt.getopt(argv[1:], "ht:i:",
                                       ["help", "mem_size=", "gpu", "ransac", "skipexisting", "sbovl", "sbovl_abs", "bootnum=", "vstd_ref_scale"])
        except getopt.error as msg:
            raise Usage(msg)
        for o, a in opts:
            if o == '-h' or o == '--help':
                print(__doc__)
                return 0
            elif o == '-t':
                tsadir = a
            elif o == '-i':
                cumfile = a
            elif o == '--mem_size':
                memory_size = float(a)
            elif o == '--gpu':
                gpu = True
            elif o == '--ransac':
                ransac = True
            elif o == '--skipexisting':
                skipexisting = True
            elif o == '--sbovl':
                sbovl = True
            elif o == '--sbovl_abs':
                sbovl = True
                sbovl_abs = True
            elif o == '--bootnum':
                bootnum = int(a)
            elif o == '--vstd_ref_scale':
                vstd_ref_scale = True


        if not tsadir:
            raise Usage('No tsa directory given, -d is not optional!')
        elif not os.path.isdir(tsadir):
            raise Usage('No {} dir exists!'.format(tsadir))
        if gpu:
            print("\nGPU option is activated. Need cupy module.\n")
            import cupy as cp

    except Usage as err:
        print("\nERROR:", file=sys.stderr, end='')
        print("  "+str(err.msg), file=sys.stderr)
        print("\nFor help, use -h or --help.\n", file=sys.stderr)
        return 2


    #%% Directory settings
    tsadir = os.path.abspath(tsadir)
    resultsdir = os.path.join(tsadir,'results')
    infodir = os.path.join(tsadir,'info')

    #%% Read data information
    if not cumfile:
        cumfile=os.path.join(tsadir,'cum.h5')
        if ransac:
            print('WARNING, using unmasked result (cum.h5) with RANSAC iterations - might take long (not parallel yet)') ##TODO let's do it paralell
    else:
        if not os.path.exists(cumfile):
            print('Error reading specified input file, please fix')
            return 2
    
    cumh5 = h5.File(cumfile, 'r')
    imdates = cumh5['imdates'][()].astype(str).tolist()
    
    cum_keys = []
    if sbovl_abs:
        # Process all three if absolute values are specified
        for k in ['cum','cum_abs']: #TODO you can remove some of them later. Redundant but we need to try all for comparison of correction.
            if k in cumh5:
                cum_keys.append(k)
    else:
        # Default to 'cum' for standard processing
        cum_keys.append('cum')

    # Loop through each dataset   
    for cum_key in cum_keys:
        print(f"\n=== Processing cumulative dataset: {cum_key} ===", flush=True)
        cum = cumh5[cum_key]    
        n_im, length, width = cum.shape
        imdates_dt = [dt.datetime.strptime(imd, '%Y%m%d').toordinal() for imd in imdates]
        dt_cum = np.float32((np.array(imdates_dt)-imdates_dt[0])/365.25)


        #%% Get patch row number
        n_store_data = n_im*2.25+100 #3:cum,data,M(bool); 100:bootnum

        n_patch, patchrow = tools_lib.get_patchrow(width, length, n_store_data, memory_size)
        
        suffix = '' if cum_key == 'cum' else '_' + cum_key.replace('cum_', '')
        stcfile = os.path.join(resultsdir, f'stc{suffix}')
        vstdfile = os.path.join(resultsdir, f'vstd{suffix}')
        bootvelfile = os.path.join(resultsdir, f'bootvel{suffix}')
        vel2file = os.path.join(resultsdir, f'vel2{suffix}')
        inter2file = os.path.join(resultsdir, f'intercept2{suffix}')
        
        dostc = True
        dovstd = True
        if sbovl: #TODO you can remove it later. 
            skipexisting = False
        if skipexisting:
            if os.path.exists(stcfile):
                dostc = False
            if os.path.exists(vstdfile):
                dovstd = False

        #%% For each patch
        for i, rows in enumerate(patchrow):
            print('\nProcess {0}/{1}th line ({2}/{3}th patch)...'.format(rows[1], patchrow[-1][-1], i+1, n_patch), flush=True)
            start2 = time.time()

            lengththis = rows[1] - rows[0]
            if dostc:
                #%% Calc STC
                print('  Calculating STC...', flush=True)
                ### Read data with extra 1 line for overlapping
                row_ex1 = 0 if i == 0 else 1 ## first patch
                row_ex2 = 0 if i == len(patchrow)-1 else 1 ## last patch

                _cum = cum[:, rows[0]-row_ex1:rows[1]+row_ex2, :].reshape(n_im, lengththis+row_ex1+row_ex2, width)
                # fixing situation with first epoch having missing bursts (thus nans) - testing now
                #_cum[0, :, :][np.all(np.isnan(_cum), axis=0)] = 0.0

                ### Calc STC
                stc = inv_lib.calc_stc(_cum, gpu=gpu)[row_ex1:lengththis+row_ex1, :] ## original length
                del _cum

                ### Output data and image

                openmode = 'w' if i == 0 else 'a' #w only 1st patch
                with open(stcfile, openmode) as f:
                    stc.tofile(f)
            if dovstd:
                #%% Calc vstd
                ### Read data for vstd
                n_pt_all = lengththis*width
                # fixing situation with first epoch having missing bursts (thus nans)
                _cum = cum[:, rows[0]:rows[1], :]
                _cum[0, :, :][~np.all(np.isnan(_cum), axis=0)] = 0.0
                cum_patch = _cum.reshape((n_im, n_pt_all)).transpose() #(n_pt_all, n_im)

                ### Remove invalid points
                bool_unnan_pt = ~np.isnan(cum_patch[:, 0])

                cum_patch = cum_patch[bool_unnan_pt, :] ## remain only unnan data
                n_pt_unnan = bool_unnan_pt.sum()
                print('  {}/{} points removed due to no data...'.format(n_pt_all-n_pt_unnan, n_pt_all), flush=True)

                ### Calc vstd by bootstrap
                vstd = np.zeros((n_pt_all), dtype=np.float32)*np.nan
                bootvel = np.zeros((n_pt_all), dtype=np.float32)*np.nan

                print('  Calculating std of velocity by bootstrap...', flush=True)
                vstd[bool_unnan_pt], bootvel[bool_unnan_pt] = inv_lib.calc_velstd_withnan(cum_patch, dt_cum,
                                                                gpu=gpu, bootnum=bootnum)
                del _cum
                ### Output data and image

                openmode = 'w' if i == 0 else 'a' #w only 1st patch
                with open(vstdfile, openmode) as f:
                    vstd.tofile(f)
                with open(bootvelfile, openmode) as f:
                    bootvel.tofile(f)

            #%% Finish patch
            elapsed_time2 = int(time.time()-start2)
            print('  Elapsed time for {0}th patch: {1} sec'.format(i+1, elapsed_time2))

        # calc n_gaps_merged
        try:
            gap = cumh5['gap']
            ngaps_merge = np.diff(gap, axis=0)
            ngaps_merge[ngaps_merge < 1] = 0
            ngaps_merge = np.sum(ngaps_merge, axis=0)
            ngap_file = os.path.join(resultsdir, 'n_gap_merged')
            with open(ngap_file, 'w') as f:
                np.float32(ngaps_merge).tofile(f)
        except:
            print('Error calculating n_gaps_merged')
        if ransac:
            openmode = 'w'
            vel2 = np.zeros((n_pt_all), dtype=np.float32)*np.nan
            intercept2 = np.zeros((n_pt_all), dtype=np.float32)*np.nan            
            print('  Recalculating velocity using RANSAC algorithm... (not parallel now)', flush=True)
            '''
            for the next release:
            import dask
            n_para = ...
            get_vel_ransac_dask = dask.delayed(inv_lib.get_vel_ransac)
            winsize=(100,dt_cum.shape[0])
            cumda=da.from_array(cum_patch, chunks=winsize)
            vel2int = get_vel_ransac2(dt_cum, cumda, True)
            vel2[bool_unnan_pt], intercept2[bool_unnan_pt] = vel2int.compute(num_workers=n_para)
            '''
            cum_np = cum[:, :, :]  # Load into memory
            cum_patch = cum_np.reshape((n_im, n_pt_all)).transpose()
            bool_unnan_pt = ~np.isnan(cum_patch[:, 0])
            cum_patch = cum_patch[bool_unnan_pt, :]
            vel2[bool_unnan_pt], intercept2[bool_unnan_pt], inlier_masks= inv_lib.get_vel_ransac(dt_cum, cum_patch, return_intercept=True)
            # vstd_ransac[bool_unnan_pt]= inv_lib.calc_velstd_withnan_ransac(cum_patch, dt_cum, bootnum=bootnum)
            
            ### Output data and image
            # Use suffix to define filenames clearly per cumulative input
            if sbovl_abs:
                vel2file = os.path.join(resultsdir, f'vel_ransac{suffix}')
                inter2file = os.path.join(resultsdir, f'intercept_ransac{suffix}')
                # vstdfile = os.path.join(resultsdir, f'vstd_ransac{suffix}')
            else:
                vel2file = os.path.join(resultsdir, f'vel2{suffix}')
                inter2file = os.path.join(resultsdir, f'intercept2{suffix}')
                # vstdfile = os.path.join(resultsdir, f'vstd2{suffix}')
            with open(vel2file, openmode) as f:
                vel2.tofile(f)
            with open(inter2file, openmode) as f:
                intercept2.tofile(f)
            # with open(vstdfile, openmode) as f:
            #     vstd_ransac.tofile(f)
                    
    #%% Close h5 file
    cumh5.close()

    #%% Output png
    print('\nOutput png images...')
    for cum_key in cum_keys:
        # breakpoint()
        suffix = '' if cum_key == 'cum' else '_' + cum_key.replace('cum_', '')
        stcfile = os.path.join(resultsdir, f'stc{suffix}')
        vstdfile = os.path.join(resultsdir, f'vstd{suffix}')
        bootvelfile = os.path.join(resultsdir, f'bootvel{suffix}')
        vel2file = os.path.join(resultsdir, f'vel2{suffix}')
        inter2file = os.path.join(resultsdir, f'intercept2{suffix}')
        
        if dostc:
            stc = io_lib.read_img(stcfile, length, width)
            pngfile = stcfile+'.png'
            title = 'Spatio-temporal consistency (mm)'
            cmin = np.nanpercentile(stc, 1)
            cmax = np.nanpercentile(stc, 99)
            plot_lib.make_im_png(stc, pngfile, cmap_noise_r, title, cmin, cmax, cbar_label='mm')

        if dovstd:
            vstd = io_lib.read_img(vstdfile, length, width)
            pngfile = vstdfile+'.png'
            title = 'STD of velocity (mm/yr)'
            cmin = np.nanpercentile(vstd, 1)
            cmax = np.nanpercentile(vstd, 99)
            plot_lib.make_im_png(vstd, pngfile, cmap_noise_r, title, cmin, cmax, cbar_label='mm/yr')

            ### Optional: remove the reference effect from vstd (semivariogram scaling)
            if vstd_ref_scale:
                try:
                    from licsbas import variogram_lib as vg
                    xres_m, yres_m = _ts_pixel_spacing_m(tsadir, length, width)
                    ref_px = None
                    par13 = os.path.join(infodir, '13parameters.txt')
                    if os.path.exists(par13):
                        try:  # the TS reference area, if recorded
                            ref_s = io_lib.get_param_par(par13, 'ref_area').split()[0].replace(':', '/')
                            x1, x2, y1, y2 = [int(v) for v in ref_s.split('/')]
                            if (x1, x2, y1, y2) != (0, 0, 0, 0):  # 0:0/0:0 = whole scene
                                ref_px = (int(round((y1 + y2) / 2)), int(round((x1 + x2) / 2)))
                        except Exception:
                            pass  # auto (median of the lowest 1 %)
                    res = vg.scale_ref_effect(vstd, xres_m, yres_m, ref_px=ref_px)
                    vstd_scaledfile = os.path.join(resultsdir, f'vstd_scaled{suffix}')
                    res['scaled'].astype(np.float32).tofile(vstd_scaledfile)
                    cmin = np.nanpercentile(res['scaled'], 1)
                    cmax = np.nanpercentile(res['scaled'], 99)
                    plot_lib.make_im_png(res['scaled'], vstd_scaledfile + '.png', cmap_noise_r,
                                        'STD of velocity, ref-effect scaled (mm/yr)', cmin, cmax, cbar_label='mm/yr')
                    paramsfile = os.path.join(infodir, f'vstd_scaled_params{suffix}.txt')
                    with open(paramsfile, 'w') as f:
                        print(vg.params_str(res['result'], res['model']), file=f)
                    print("Wrote {} + png + {} (use --vstd_scaled in step 15 to adopt it)".format(
                        vstd_scaledfile, os.path.basename(paramsfile)), flush=True)
                except Exception as e:
                    print("\nWARNING - --vstd_ref_scale failed ({}); continuing without it.".format(e),
                          file=sys.stderr, flush=True)

            bootvel = io_lib.read_img(bootvelfile, length, width)
            title = 'Bootstrapped velocity (mm/yr)'
            cmin = np.nanpercentile(bootvel, 1)
            cmax = np.nanpercentile(bootvel, 99)
            cmap_vel = cmc.roma.reversed()
            bootvel = io_lib.read_img(bootvelfile, length, width)
            plot_lib.make_im_png(bootvel, bootvelfile + '.png', cmap_vel, title, cmin, cmax, cbar_label='mm/yr')
            
            #saving bootvel to the cum_file
            if sbovl_abs:
                print(f' Saving {bootvelfile} into cum.h5...', flush=True)
                with h5.File(cumfile, 'a') as f:
                    dataset_name = f'vel{suffix}'
                    if dataset_name in f:
                        print('Overwriting existing vel_abs dataset...')
                        del f[dataset_name]
                    f.create_dataset(dataset_name, data=bootvel.reshape((length, width)), dtype='float32')
    
        if ransac:
            if sbovl_abs:
                vel2file = os.path.join(resultsdir, f'vel_ransac{suffix}')
                inter2file = os.path.join(resultsdir, f'intercept_ransac{suffix}')
            else:
                vel2file = os.path.join(resultsdir, f'vel2{suffix}')
                
            vel2 = io_lib.read_img(vel2file, length, width)
            pngfile = vel2file+'.png'
            title = 'Outlier-free velocity (mm/yr)'
            cmin = np.nanpercentile(vel2, 1)
            cmax = np.nanpercentile(vel2, 99)
            cmap_vel = cmc.roma.reversed()
            plot_lib.make_im_png(vel2, pngfile, cmap_vel, title, cmin, cmax, cbar_label='mm/yr')
            
            #saving the cum_file
            if sbovl_abs:
                print(f' Saving vel_ransac{suffix} into cum.h5...', flush=True)
                print('Please keep in mind if ransac is used, the cum.h5 file will be overwritten with the new velocity estimates not bootvel estimates')
                with h5.File(cumfile, 'a') as f:
                    dataset_name = f'vel{suffix}'
                    if dataset_name in f:
                        print('Overwriting existing vel_abs dataset...')
                        del f[dataset_name]
                    f.create_dataset(dataset_name, data=vel2.reshape((length, width)), dtype='float32')
            
    ngaps_merge = io_lib.read_img(ngap_file, length, width)
    pngfile = ngap_file+'.png'
    title = 'Number of gaps merged'
    cmin = np.nanpercentile(ngaps_merge, 1)
    cmax = np.nanpercentile(ngaps_merge, 99)
    plot_lib.make_im_png(ngaps_merge, pngfile, cmap_noise_r, title, cmin, cmax)

    #%% Finish
    elapsed_time = time.time()-start
    hour = int(elapsed_time/3600)
    minite = int(np.mod((elapsed_time/60),60))
    sec = int(np.mod(elapsed_time,60))
    print("\nElapsed time: {0:02}h {1:02}m {2:02}s".format(hour,minite,sec))

    print('\n{} Successfully finished!!\n'.format(os.path.basename(argv[0])))
    print('Output directory: {}\n'.format(os.path.relpath(tsadir)))


#%% main
if __name__ == "__main__":
    sys.exit(main())
