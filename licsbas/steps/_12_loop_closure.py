#!/usr/bin/env python3
"""
PEB:
--nullify_aggressive

ML:
20241126: improved loop phase closure calculation to disregard error in reference area
20240808: getting ready to LiCSBAS120

v1.6.4 20230901 Lin Shen, COMET
v1.6.3 20220330 Milan Lazecky, COMET
v1.6.2 20211102 Milan Lazecky, COMET
v1.6.1 20210405 Yu Morishita, GSI

========
Overview
========
This script identifies bad unw by checking loop closure.
A preliminary reference point that has all valid unw data and the smallest RMS
of loop phases is also determined.

===============
Input & output files
===============
Inputs in GEOCml*/ :
 - yyyymmdd_yyyymmdd/
   - yyyymmdd_yyyymmdd.unw[.png]        (or, with --sbovl: yyyymmdd_yyyymmdd.sbovldiff.adf.mm)
   - yyyymmdd_yyyymmdd.cc
 - slc.mli.par
 - baselines (may be dummy)

Inputs in TS_GEOCml*/ :
 - info/11bad_ifg.txt  : List of bad ifgs identified in step11

Outputs in TS_GEOCml*/ :
 - 12loop/
   - loop_info.txt : Statistical information of loop phase closure
   - bad_ifg_*.txt : List of bad ifgs identified by loop closure
   - good_loop_png/*.png : png images of good loop phase closure
   - bad_loop_png/*.png  : png images of bad loop phase closure
   - bad_loop_cand_png/*.png : png images of bad loop candidates in which
                               bad ifgs were not identified
   - loop_ph_rms_masked[.png] : RMS of loop phases used for ref selection

 - info/
   - 12ref.txt           : Preliminaly ref point for SB inversion (X/Y)
   - 12removed_image.txt : List of images to be removed in further processing
   - 12bad_ifg.txt       : List of bad ifgs to be removed in further processing
   - 12network_gap_info.txt : Information of gaps in network
   - 12no_loop_ifg.txt   : List of ifgs with no loop
   - keep_ifg_man.txt    : List of ifgs manually kept (--keep_ifg_list)
   - rm_ifg_man.txt      : List of ifgs manually removed (--rm_ifg_list)
                           Recommend to check the quality manually.
 - results/
   - n_unw[.png]      : Number of available unwrapped data to be used
   - coh_avg[.png]    : Average coherence
   - n_loop_err[.png] : Number of remaining loop errors (>pi) in data to be used
   - n_loop_err_rat[.png]: Ratio of loop errors per all loops
   - n_ifg_noloop[.png]: Number of interferograms without forming a loop
   - loop_ph_avg[.png]: Average wrapped loop phase closure
   - loop_ph_avg_abs[.png]: Average absolute wrapped loop phase closure (optional use for masking)
     (with --sbovl: average absolute loop closure error in mm, no phase wrapping)
   [- n_nullify[.png]  : Number of nullified pixels due to unwrapping errors]
   [- n_nullify_rat[.png] : Ratio of the nullified pixels to all interferograms that form a loop]
 - 12ifg_ras/*.png     : png (link) of unw to be used
 - 12bad_ifg_cand_ras/*.png : png (link) of unw to be used but candidates of bad
 - 12bad_ifg_ras/*.png : png (link) of unw to be removed
 - 12no_loop_ifg_ras/*.png : png (link) of unw with no loop
 - network/network12*.png  : Figures of the network

=====
Usage
=====
LiCSBAS12_loop_closure.py -d ifgdir [-t tsadir] [-l loop_thre] [--multi_prime]
 [--rm_ifg_list file] [--keep_ifg_list file] [--n_para int] [--nullify] [--ref_approx lon/lat] [--nopngs] [--nullify_skip_backup] [--nullify_fix_ref] [--nullify_aggressive] [--sbovl]

 -d  Path to the GEOCml* dir containing stack of unw data
     (or, with --sbovl: stack of sbovl data, yyyymmdd_yyyymmdd.sbovldiff.adf.mm).
 -t  Path to the output TS_GEOCml* dir. (Default: TS_GEOCml*)
 -l  RMS of loop phase threshold used for the bad-loop/bad-ifg labelling in
     loop_info.txt (unit = unit of the input [mm or rad]; Default: 1.5 rad,
     or 50 mm with --sbovl). Note this is NOT the nullification threshold -
     that one is --nullify_threshold.
 --multi_prime  Multi Prime mode (take into account bias in loop)
 --rm_ifg_list  Manually remove ifgs listed in a file (one yyyymmdd_yyyymmdd per
                line). These are marked with '+' in loop_info.txt and moved to
                the bad-loop png dirs.
 --keep_ifg_list  Manually keep ifgs listed in a file even if identified as bad
                  by loop closure (e.g., 2 good ifgs in a single loop with a bad ifg).
                  Ifgs with no data at the ref point are still removed.
 --n_para  Number of parallel processing (Default: # of usable CPU)
 --ref_approx  Approximate geographic coordinates for the reference area
                ('lon/lat'), used only when selecting the prelim ref point
                (if 120ref is not available).
 --nopngs  Do not generate png previews of loop closures (often takes long).
 ---- Nullification (these act only when --nullify is given) ----
 --nullify  Nullify (set to 0/nan) individual unw pixels whose phase is bad in
            every closed loop they belong to. For each loop, pixels with |loop
            error| above --nullify_threshold are flagged; an ifg-pixel is kept
            if at least one of its loops is good (with --nullify_aggressive:
            kept only if ALL its loops are good). Original (pre-nullification)
            ifgs are saved as '<ifgd>.unw.ori' unless --nullify_skip_backup.
            Step 13 then inverts the NULLED data (or the ori data with
            --ignore_nullification), and its noloop check uses the
            pre-nullification data by default (step 13 --nullify_noloops).
 --nullify_threshold  Threshold to detect loop closure errors; unit = unit of
            the input ([mm or rad]) (Default: pi rad, or 100 mm with --sbovl).
            Distinct from -l (loop_info RMS labelling).
 --nullify_fix_ref  Additional nullification control flag - for each loop the
            2pi phase-ambiguity is chosen so the loop phase lies near zero,
            i.e. the alignment prefers the MAJOR connected (phase-continuous)
            component. Solves unreliable-reference-point problems when the
            prelim ref point is in a minor component.
            NOTE: if the prelim ref area then ends up fully nullified (the
            typical symptom of exactly this situation), step 12 prints a
            prominent WARNING and rewrites info/12ref.txt to the whole-scene
            token '0:0/0:0'; step 13 then searches for its own stable ref
            point over the whole scene.
 --nullify_aggressive  Stronger nullification: nullify unless ALL loops of the
            ifg-pixel are good (default: nullify only if ALL loops are bad).
            The reference area is NEVER nullified in this mode (assumed valid).
 --nullify_skip_backup  Do not save the original ifgs (before nullification) -
            by default: save them as '<ifgd>.unw.ori'. Note, skipping this
            backup would affect the no-loop-ifg number in step 13.
 --sbovl  Input is an SBOVL stack (unit mm instead of rad). Thresholds are then in mm,
     no 2pi/median debias and no ref-area compensation are applied, and loop_ph_avg /
     loop_ph_avg_abs are the plain (average) absolute loop closure error in mm (not
     wrapped phase).
 ---- Reference area ----
 The prelim reference area is read from info/120ref.txt (step 120) if present,
 otherwise selected automatically (best coherence, distance from scene centre
 or --ref_approx) and written to info/12ref.txt. Format: x1:x2/y1:y2 (pixel
 box, half-open). The token '0:0/0:0' means the WHOLE SCENE and is accepted by
 all steps (12-16) that read a ref area.
"""
# %% Change log
'''
2026/02: ML: added nullify_fix_ref
2026/02: PEB: added nullify_aggressive
20241221 Muhammet Nergizci
 - check the baseline file empty or not
v1.6.4 20230901 Lin Shen
 - Improved loop closure error check
v1.6.3 20220330 Milan Lazecky
 - better choice of reference point - distance from centre (or given prelim ref point), and considering coherence
v1.6.2 20211102 Milan Lazecky
 - nullify unw pixels with loop phase > pi
v1.6.1 20210405 Yu Morishita, GSI
 - Bug fix when all pixels are nan in loop phase
v1.6 20210311 Yu Morishita, GSI
 - Add --rm_ifg_list option
v1.5.3 20201118 Yu Morishita, GSI
 - Again Bug fix of multiprocessing
v1.5.2 20201116 Yu Morishita, GSI
 - Bug fix of multiprocessing in Mac python>=3.8
v1.5.1 20201028 Yu Morishita, GSI
 - Update how to get n_para
v1.5 20201016 Yu Morishita, GSI
 - Bug fix in identifying bad_ifg_cand2
v1.4 20201007 Yu Morishita, GSI
 - Add --multi_prime option
 - Parallel processing in 2-4th loop
v1.3 20200907 Yu Morishita, GSI
 - Parallel processing in 1st loop
v1.2 20200228 Yu Morishita, Uni of Leeds and GSI
 - Not output network pdf
 - Improve bad loop cand identification
 - Change color of png
 - Deal with cc file in uint8 format
 - Change ref.txt name
v1.1 20191106 Yu Morishita, Uni of Leeds and GSI
 - Add iteration during ref search when no ref found
v1.0 20190730 Yu Morishita, Uni of Leeds and GSI
 - Original implementation
'''

# %% Import
from licsbas.meta import *
import getopt
import os
import re
import sys
import time
import shutil
import glob
import numpy as np
import datetime as dt
import multiprocessing as multi
from licsbas import io_lib
from licsbas import loop_lib
from licsbas import tools_lib
from licsbas import inv_lib
from licsbas import plot_lib
import xarray as xr
import cmcrameri.cm as cmc

class Usage(Exception):
    """Usage context manager"""

    def __init__(self, msg):
        self.msg = msg


# %% Main
def main(argv=None):
    # %% Check argv
    if argv == None:
        argv = sys.argv

    start = time.time()
    #ver = "1.6.4";
    #date = 20230901;
    #author = "Lin Shen, M. Lazecky, Y. Morishita"
    print("\n{} ver{} {} {}".format(os.path.basename(argv[0]), ver, date, author), flush=True)
    print("{} {}".format(os.path.basename(argv[0]), ' '.join(argv[1:])), flush=True)

    global Aloop, resultsdir, ifgdates, ifgdir, length, width, loop_pngdir, cycle, nullify_threshold, save_ori_unw, nullify_fix_ref, \
        multi_prime, bad_ifg, noref_ifg, bad_ifg_all, refy1, refy2, refx1, refx2, cmap_noise_r, nullify_aggressive,         sbovl, PHASE_SUFFIX, PHASE_UNIT  ## for parallel processing

    # %% Set default
    ifgdir = []
    tsadir = []
    loop_thre = None
    multi_prime = False
    sbovl = False
    rm_ifg_list = []
    keep_ifg_list = []  # LiCSBAS2 ab3f6e5 #182
    nullify = False
    nullify_fix_ref = False
    ref_approx = False
    do_pngs = True
    save_ori_unw = True
    nullify_threshold = None
    nullify_aggressive = False

    try:
        n_para = len(os.sched_getaffinity(0))
    except:
        n_para = multi.cpu_count()

    cycle = 3  # 2pi*3/cycle
    cmap_noise = 'viridis'
    cmap_noise_r = 'viridis_r'
    q = multi.get_context('fork')

    # %% Read options
    try:
        try:
            opts, args = getopt.getopt(argv[1:], "hd:t:l:",
                                       ["help", "multi_prime", "sbovl", "nullify", "nullify_fix_ref", "nullify_aggressive", "skip_pngs", "nopngs",
                                        "rm_ifg_list=", "keep_ifg_list=", "n_para=", "ref_approx=", "nullify_skip_backup", "nullify_threshold="])
        except getopt.error as msg:
            raise Usage(msg)
        for o, a in opts:
            if o == '-h' or o == '--help':
                print(__doc__)
                return 0
            elif o == '-d':
                ifgdir = a
            elif o == '-t':
                tsadir = a
            elif o == '-l':
                loop_thre = float(a)
            elif o == '--sbovl':
                sbovl = True
            elif o == '--multi_prime':
                multi_prime = True
            elif o == '--rm_ifg_list':
                rm_ifg_list = a
            elif o == '--keep_ifg_list':
                keep_ifg_list = a
            elif o == '--n_para':
                n_para = int(a)
            elif o == '--nullify':
                nullify = True
            elif o == '--nullify_fix_ref':
                nullify_fix_ref = True
            elif o == '--nullify_aggressive':
                nullify_aggressive = True
            elif o == '--skip_pngs' or o == '--nopngs':
                do_pngs = False
            elif o == '--ref_approx':
                ref_approx = float(a)
            elif o == '--nullify_skip_backup':
                save_ori_unw = False
            elif o == '--nullify_threshold':
                nullify_threshold = float(a)
        if not nullify: # debug
            save_ori_unw = False
        if not ifgdir:
            raise Usage('No data directory given, -d is not optional!')
        elif not os.path.isdir(ifgdir):
            raise Usage('No {} dir exists!'.format(ifgdir))
        elif not os.path.exists(os.path.join(ifgdir, 'slc.mli.par')):
            raise Usage('No slc.mli.par file exists in {}!'.format(ifgdir))
        if rm_ifg_list and not os.path.exists(rm_ifg_list):
            raise Usage('No {} exists!'.format(rm_ifg_list))
        if keep_ifg_list and not os.path.exists(keep_ifg_list):
            raise Usage('No {} exists!'.format(keep_ifg_list))
        if rm_ifg_list and keep_ifg_list:
            rm_keep_ifg = sorted(set(io_lib.read_ifg_list(rm_ifg_list)) &
                                 set(io_lib.read_ifg_list(keep_ifg_list)))
            if rm_keep_ifg:
                raise Usage('{} in both {} and {}!'.format(
                    ' '.join(rm_keep_ifg), rm_ifg_list, keep_ifg_list))

        ### Unit-dependent defaults (only when the user has not set them)
        if loop_thre is None:
            loop_thre = 50.0 if sbovl else 1.5              # mm for --sbovl, rad otherwise
        if nullify_threshold is None:
            nullify_threshold = 100.0 if sbovl else np.pi   # mm for --sbovl, rad otherwise

    except Usage as err:
        print("\nERROR:", file=sys.stderr, end='')
        print("  " + str(err.msg), file=sys.stderr)
        print("\nFor help, use -h or --help.\n", file=sys.stderr)
        return 2

    PHASE_SUFFIX = '.sbovldiff.adf.mm' if sbovl else '.unw'
    PHASE_UNIT = 'mm' if sbovl else 'rad'

    print("\nloop_thre : {} {}".format(loop_thre, PHASE_UNIT), flush=True)
    print("nullify_threshold : {} {}".format(nullify_threshold, PHASE_UNIT), flush=True)

    # %% Directory setting
    ifgdir = os.path.abspath(ifgdir)

    if not tsadir:
        tsadir = os.path.join(os.path.dirname(ifgdir), 'TS_' + os.path.basename(ifgdir))

    if not os.path.isdir(tsadir):
        print('\nNo {} exists!'.format(tsadir), file=sys.stderr)
        return 1

    tsadir = os.path.abspath(tsadir)

    loopdir = os.path.join(tsadir, '12loop')
    if not os.path.exists(loopdir): os.mkdir(loopdir)

    loop_pngdir = os.path.join(loopdir, 'good_loop_png')
    bad_loop_pngdir = os.path.join(loopdir, 'bad_loop_png')
    bad_loop_cand_pngdir = os.path.join(loopdir, 'bad_loop_cand_png')

    if do_pngs:
        if os.path.exists(loop_pngdir):
            shutil.move(loop_pngdir + '/', loop_pngdir + '_old')  # move to old dir
        if os.path.exists(bad_loop_pngdir):
            for png in glob.glob(bad_loop_pngdir + '/*.png'):
                shutil.move(png, loop_pngdir + '_old')  # move to old dir
            shutil.rmtree(bad_loop_pngdir)
        if os.path.exists(bad_loop_cand_pngdir):
            for png in glob.glob(bad_loop_cand_pngdir + '/*.png'):
                shutil.move(png, loop_pngdir + '_old')  # move to old dir
            shutil.rmtree(bad_loop_cand_pngdir)

        os.mkdir(loop_pngdir)
        os.mkdir(bad_loop_pngdir)
        os.mkdir(bad_loop_cand_pngdir)

    ifg_rasdir = os.path.join(tsadir, '12ifg_ras')
    if os.path.isdir(ifg_rasdir): shutil.rmtree(ifg_rasdir)
    os.mkdir(ifg_rasdir)

    bad_ifgrasdir = os.path.join(tsadir, '12bad_ifg_ras')
    if os.path.isdir(bad_ifgrasdir): shutil.rmtree(bad_ifgrasdir)
    os.mkdir(bad_ifgrasdir)

    bad_ifg_candrasdir = os.path.join(tsadir, '12bad_ifg_cand_ras')
    if os.path.isdir(bad_ifg_candrasdir): shutil.rmtree(bad_ifg_candrasdir)
    os.mkdir(bad_ifg_candrasdir)

    no_loop_ifgrasdir = os.path.join(tsadir, '12no_loop_ifg_ras')
    if os.path.isdir(no_loop_ifgrasdir): shutil.rmtree(no_loop_ifgrasdir)
    os.mkdir(no_loop_ifgrasdir)

    infodir = os.path.join(tsadir, 'info')
    if not os.path.exists(infodir): os.mkdir(infodir)

    resultsdir = os.path.join(tsadir, 'results')
    if not os.path.exists(resultsdir): os.mkdir(resultsdir)

    netdir = os.path.join(tsadir, 'network')

    # %% Read date, network information and size
    ### Get dates
    ifgdates = tools_lib.get_ifgdates(ifgdir)

    ### Read bad_ifg11 and rm_ifg
    bad_ifg11file = os.path.join(infodir, '11bad_ifg.txt')
    bad_ifg11 = io_lib.read_ifg_list(bad_ifg11file)
    
    bad_ifg120file = os.path.join(infodir, '120bad_ifg.txt')
    if os.path.exists(bad_ifg120file):
        #print('adding also ifgs listed as bad in the optional 120 step')
        bad_ifg120 = io_lib.read_ifg_list(bad_ifg120file)
        bad_ifg11 = list(set(bad_ifg11 + bad_ifg120))
    
    ### Remove bad ifgs and images from list
    ifgdates = list(set(ifgdates) - set(bad_ifg11))
    ifgdates.sort()

    imdates = tools_lib.ifgdates2imdates(ifgdates)

    n_ifg = len(ifgdates)
    n_im = len(imdates)

    ### Get size
    mlipar = os.path.join(ifgdir, 'slc.mli.par')
    width = int(io_lib.get_param_par(mlipar, 'range_samples'))
    length = int(io_lib.get_param_par(mlipar, 'azimuth_lines'))

    ### Get loop matrix
    Aloop = loop_lib.make_loop_matrix(ifgdates)
    n_loop = Aloop.shape[0]

    if n_loop == 0:
        print('WARNING, no loops in the given ifg network')
        no_loop_ifg = ifgdates
        bad_ifg = []
    else:
        ### Extract no loop ifgs
        ns_loop4ifg = np.abs(Aloop).sum(axis=0)
        ixs_ifg_no_loop = np.where(ns_loop4ifg == 0)[0]
        no_loop_ifg = [ifgdates[ix] for ix in ixs_ifg_no_loop]

        # %% 1st loop closure check. First without reference
        _n_para = n_para if n_para < n_loop else n_loop
        print('\n1st Loop closure check and make png for all possible {} loops,'.format(n_loop), flush=True)
        print('with {} parallel processing...'.format(_n_para), flush=True)

        bad_ifg_cand = []
        good_ifg = []

        # replace .unw with .unw.ori OR REVERSE
        #if save_ori_unw:
        #    print('Saving original ifg files') # this will be done through the nullification function itself
        '''
            for ifgd in ifgdates:
                unwfile_ori = os.path.join(ifgdir, ifgd, ifgd + '.unw.ori')
                unwfile = os.path.join(ifgdir, ifgd, ifgd + '.unw')
                if not os.path.exists(unwfile_ori):
                    rc = shutil.move(unwfile, unwfile_ori)
                ### if ori already exists, we should not modify it!
                #unw = io_lib.read_img(unwfile, length, width)
                #unw.tofile(unwfile_ori)
        '''
        ### Parallel processing
        p = q.Pool(_n_para)
        loop_ph_rms_ifg = np.array(p.map(loop_closure_1st_wrapper, range(n_loop)), dtype=np.float32)
        p.close()

        for i in range(n_loop):
            ### Find index of ifg
            ix_ifg12, ix_ifg23 = np.where(Aloop[i, :] == 1)[0]
            ix_ifg13 = np.where(Aloop[i, :] == -1)[0][0]
            ifgd12 = ifgdates[ix_ifg12]
            ifgd23 = ifgdates[ix_ifg23]
            ifgd13 = ifgdates[ix_ifg13]

            ### List as good or bad candidate
            if loop_ph_rms_ifg[i] >= loop_thre:  # Bad loop including bad ifg.
                bad_ifg_cand.extend([ifgd12, ifgd23, ifgd13])
            else:
                good_ifg.extend([ifgd12, ifgd23, ifgd13])

        if os.path.exists(loop_pngdir + '_old/'):
            shutil.rmtree(loop_pngdir + '_old/')

        # %% Identify bad ifgs and output text
        bad_ifg1 = loop_lib.identify_bad_ifg(bad_ifg_cand, good_ifg)

        bad_ifgfile = os.path.join(loopdir, 'bad_ifg_loop.txt')
        with open(bad_ifgfile, 'w') as f:
            for i in bad_ifg1:
                print('{}'.format(i), file=f)

        ### Drop manually indicated ifg
        if rm_ifg_list:
            rm_ifg = io_lib.read_ifg_list(rm_ifg_list)
            bad_ifg = list(set(bad_ifg1 + rm_ifg))

            rm_ifgfile = os.path.join(loopdir, 'rm_ifg_man.txt')
            print("\nFollowing ifgs are manually removed by {}:".format(
                rm_ifg_list), flush=True)
            with open(rm_ifgfile, 'w') as f:
                for i in rm_ifg:
                    print('{}'.format(i), file=f)
                    print('{}'.format(i), flush=True)
        else:
            rm_ifg = []
            bad_ifg = bad_ifg1

    ### Keep manually indicated ifg (LiCSBAS2 ab3f6e5 #182)
    if keep_ifg_list:
        keep_ifg = io_lib.read_ifg_list(keep_ifg_list)
        bad_ifg = list(set(bad_ifg) - set(keep_ifg))
        if 'bad_ifg1' in locals():
            bad_ifg1 = list(set(bad_ifg1) - set(keep_ifg))  # for loop_info.txt
        keep_ifgfile = os.path.join(loopdir, 'keep_ifg_man.txt')
        print("\nFollowing ifgs are manually kept by {}:".format(
            keep_ifg_list), flush=True)
        with open(keep_ifgfile, 'w') as f:
            for i in sorted(keep_ifg):
                print('{}'.format(i), file=f)
                if i in ifgdates:
                    print('{}'.format(i), flush=True)
                else:
                    print('{} (not used because removed in step11 or not exist)'.format(i), flush=True)
    else:
        keep_ifg = []

    ### Compute n_unw without bad_ifg11 and bad_ifg
    n_unw = np.zeros((length, width), dtype=np.int16)
    for ifgd in ifgdates:
        if ifgd in bad_ifg:
            continue

        unwfile = os.path.join(ifgdir, ifgd, ifgd + PHASE_SUFFIX)
        if not sbovl:
            unwfile_ori = os.path.join(ifgdir, ifgd, ifgd + '.unw.ori')
            # if the orig (i.e. before nullification) unw exists, we will use it as input
            if os.path.exists(unwfile_ori):
                unwfile = unwfile_ori
        unw = io_lib.read_img(unwfile, length, width)

        unw[unw == 0] = np.nan  # Fill 0 with nan
        n_unw += ~np.isnan(unw)  # Summing number of unnan unw

    if n_loop > 0:
        # %% 2nd loop closure check without bad ifgs to define stable ref area
        ### Devide n_loop for paralell proc
        _n_para2, args = tools_lib.get_patchrow(1, n_loop, 2 ** 20 / 4, int(np.ceil(n_loop / n_para)))

        print('\n2nd Loop closure check without bad ifgs to define ref area...', flush=True)
        print('with {} parallel processing...'.format(_n_para2), flush=True)

        ### Parallel processing
        p = q.Pool(_n_para2)
        res = np.array(p.map(loop_closure_2nd_wrapper, args), dtype=np.float32)
        p.close()

        ns_loop_ph = np.sum(res[:, 0, :, :, ], axis=0)
        ns_loop_ph[ns_loop_ph == 0] = np.nan  # To avoid 0 division

        ns_bad_loop = np.sum(res[:, 1, :, :, ], axis=0)
        loop_ph_rms_points = np.sum(res[:, 2, :, :, ], axis=0)
        # loop_ph_rms_points = np.sqrt(loop_ph_rms_points/ns_loop_ph)
        loop_ph_rms_points = np.sqrt(loop_ph_rms_points ** 2 / ns_loop_ph)

        ### Find stable ref area which have all n_unw and minimum ns_bad_loop and loop_ph_rms_points
        mask1 = (n_unw == np.nanmax(n_unw))
        min_ns_bad_loop = np.nanmin(ns_bad_loop)
        while True:
            mask2 = (ns_bad_loop == min_ns_bad_loop)
            if np.all(~(mask1 * mask2)):  ## All masked
                min_ns_bad_loop = min_ns_bad_loop + 1  ## Make mask2 again
            else:
                break
        loop_ph_rms_points_masked = loop_ph_rms_points * mask1 * mask2
        loop_ph_rms_points_masked[loop_ph_rms_points_masked == 0] = np.nan
    
    reffile120 = os.path.join(infodir, '120ref.txt')
    if os.path.exists(reffile120):
        print('Reference area identified using script 120 - loading here (not attempting to select other ref point)')
        with open(reffile120, "r") as f:
            refarea = f.read().split()[0]  #str, x1/x2/y1/y2
        refx1, refx2, refy1, refy2 = [int(s) for s in re.split('[:/]', refarea)]
        if (refx1, refx2, refy1, refy2) == (0, 0, 0, 0):
            # '0:0/0:0' token = whole scene (e.g. set by step 12 when the prelim ref area
            # got nulled) -> expand so slicing below is not an empty [0:0] region
            print('Reference area 0:0/0:0 -> using the WHOLE SCENE ({}x{} grid)'.format(width, length), flush=True)
            refx1, refx2, refy1, refy2 = 0, width, 0, length
    else:
        # ML 20220330 - adding here distance from centre of scene - or from given ref coordinates
        # ML 2024.. - but this was further developed in LiCSBAS120, so not using it
        refsel_updated = False
        if refsel_updated:
            # this might be further updated for islands, using connected components # ML 202405 - it was, see LiCSBAS120
            if ref_approx:
                dempar = os.path.join(ifgdir, 'EQA.dem_par')
                lat1 = float(io_lib.get_param_par(dempar, 'corner_lat'))  # north
                lon1 = float(io_lib.get_param_par(dempar, 'corner_lon'))  # west
                postlat = float(io_lib.get_param_par(dempar, 'post_lat'))  # negative
                postlon = float(io_lib.get_param_par(dempar, 'post_lon'))  # positive
                lat2 = lat1 + postlat * (length - 1)  # south
                lon2 = lon1 + postlon * (width - 1)  # east
                try:
                    if ref_approx.count('/') < 3:
                        range_geo_str = ref_approx.split('/')[0] + '/' + ref_approx.split('/')[0] + '/' + ref_approx.split('/')[
                            1] + '/' + ref_approx.split('/')[1]
                    else:
                        range_geo_str = ref_approx
                    x1, x2, y1, y2 = tools_lib.read_range_geo(range_geo_str, width, length, lat1, postlat, lon1, postlon)
                    refnearyx = np.array([(y1 + y2) / 2, (x1 + x2) / 2]).astype(np.int16)
                except:
                    print('error parsing lon/lat from ref coords - using centre of scene')
                    refnearyx = np.array(loop_ph_rms_points_masked.shape)
                    refnearyx = np.round(refnearyx / 2).astype(np.int16)
            else:
                refnearyx = np.array(loop_ph_rms_points_masked.shape)
                refnearyx = np.round(refnearyx / 2).astype(np.int16)
            # get pixels with low loop errors, i.e. within 20% percentile - or should we do lower?
            # 2022-10-12: instead of loop phase rms, choose pixel with highest coherence around given point
            # realphrms = loop_ph_rms_points_masked
            # calculating avg_coh here already
            print('calculating average coherence (to be used also for ref point selection)')
            coh_avg = np.zeros((length, width), dtype=np.float32)
            n_coh = np.zeros((length, width), dtype=np.int16)
            # n_unw = np.zeros((length, width), dtype=np.int16)
            ifgdates_good = list(set(ifgdates) - set(bad_ifg))
            for ifgd in ifgdates_good:
                ccfile = os.path.join(ifgdir, ifgd, ifgd + '.cc')
                if os.path.getsize(ccfile) == length * width:
                    coh = io_lib.read_img(ccfile, length, width, np.uint8)
                    coh = coh.astype(np.float32) / 255
                else:
                    coh = io_lib.read_img(ccfile, length, width)
                    coh[np.isnan(coh)] = 0  # Fill nan with 0

                coh_avg += coh
                n_coh += (coh != 0)
                # unwfile = os.path.join(ifgdir, ifgd, ifgd+'.unw')
                # unw = io_lib.read_img(unwfile, length, width)
                # unw[unw == 0] = np.nan # Fill 0 with nan
                # n_unw += ~np.isnan(unw) # Summing number of unnan unw

            coh_avg[n_coh == 0] = np.nan
            n_coh[n_coh == 0] = 1  # to avoid zero division
            coh_avg = coh_avg / n_coh
            coh_avg[coh_avg == 0] = np.nan
            #
            # for convenience (debug, to be checked if works ok), changing this to 1/coh
            print(
                'Oct 2022 update: selecting ref point based on avg coh (and all in unw) instead of loop phase closure min (as it depends on prelim ref area/mean of scene)')
            coh_ratio_masked = (1 / coh_avg) * mask1 * mask2
            coh_ratio_masked[coh_ratio_masked == 0] = np.nan
            percentile = 20
            percthres = np.nanpercentile(coh_ratio_masked, percentile)
            refyxs = np.where(coh_ratio_masked < percthres)
            if len(refyxs[0]) < 10:
                # decrease the limit
                percentile = 25
                percthres = np.nanpercentile(coh_ratio_masked, percentile)
                refyxs = np.where(coh_ratio_masked < percthres)
            refyxs = refyxs[0] + refyxs[1] * 1j  # work in complex plane
            refnearyx = refnearyx[0] + refnearyx[1] * 1j
            distref = np.abs(refyxs - refnearyx)
            # ok, let's directly weight with the loop err (this can be improved..)
            weighted_dist = coh_ratio_masked[coh_ratio_masked < percthres] * distref
            weighted_dist = weighted_dist.ravel()
            try:
                refpoint = np.nanargmin(weighted_dist)
                refy1 = int(np.real(refyxs[refpoint]))
                refx1 = int(np.imag(refyxs[refpoint]))
                print('selected ref point is ' + str(distref[refpoint]) + ' px from desired location')
            except:
                # print('error - seems no proper points below '+str(percentile)+'% percentile of loop errors: '+str(percthres)+'. reverting to original licsbas approach')
                # print('error - seems no proper points below '+str(percentile)+'% percentile of avg coh: '+str(percthres)+'.
                print('error in updated refpoint selection approach. reverting to original licsbas approach')
                # loop_ph_rms_points_masked = realphrms
                refyx = np.where(loop_ph_rms_points_masked == np.nanmin(loop_ph_rms_points_masked))
                if refyx[0].size == 0: ## all nan (e.g. no closed loops remain after --keep_ifg_list)
                    print('WARNING: no finite loop-closure statistic at max-n_unw pixels; using scene centre for the ref point', flush=True)
                    refy1, refx1 = int(length/2), int(width/2)
                else:
                    refy1 = refyx[0][0]  # start from 0, not 1
                    refx1 = refyx[1][0]
        else:
            print('debug: using orig LiCSBAS approach for ref point selection')
            refyx = np.where(loop_ph_rms_points_masked == np.nanmin(loop_ph_rms_points_masked))
            if refyx[0].size == 0: ## all nan (e.g. no closed loops remain after --keep_ifg_list)
                print('WARNING: no finite loop-closure statistic at max-n_unw pixels; using scene centre for the ref point', flush=True)
                refy1, refx1 = int(length/2), int(width/2)
            else:
                refy1 = refyx[0][0]  # start from 0, not 1
                refx1 = refyx[1][0]

        refy2 = refy1 + 1
        refx2 = refx1 + 1
        # loop_ph_rms_points_masked = realphrms

        ### Save 12ref.txt
        reffile = os.path.join(infodir, '12ref.txt')
        with open(reffile, 'w') as f:
            print('{0}:{1}/{2}:{3}'.format(refx1, refx2, refy1, refy2), file=f)

    if n_loop > 0:
        ### Save loop_ph_rms_masked and png
        loop_ph_rms_maskedfile = os.path.join(loopdir, 'loop_ph_rms_masked')
        loop_ph_rms_points_masked.tofile(loop_ph_rms_maskedfile)

        cmax = np.nanpercentile(loop_ph_rms_points_masked, 95)
        pngfile = loop_ph_rms_maskedfile + '.png'
        title = 'RMS of loop phase (rad)'
        plot_lib.make_im_png(loop_ph_rms_points_masked, pngfile, cmap_noise_r, title, None, cmax, cbar_label='rad')

    ### Check ref exist in unw. If not, list as noref_ifg
    noref_ifg = []
    for ifgd in ifgdates:
        if ifgd in bad_ifg:
            continue

        unwfile = os.path.join(ifgdir, ifgd, ifgd + PHASE_SUFFIX)
        if not sbovl:
            unwfile_ori = os.path.join(ifgdir, ifgd, ifgd + '.unw.ori')
            if os.path.exists(unwfile_ori):
                unwfile = unwfile_ori
        unw_ref = io_lib.read_img(unwfile, length, width)[refy1:refy2, refx1:refx2]

        unw_ref[unw_ref == 0] = np.nan  # Fill 0 with nan
        if np.all(np.isnan(unw_ref)):
            noref_ifg.append(ifgd)
            if ifgd in keep_ifg:
                print('\n{} is removed even though manually kept because no data at the ref point.'.format(ifgd), flush=True)

    bad_ifgfile = os.path.join(loopdir, 'bad_ifg_noref.txt')
    with open(bad_ifgfile, 'w') as f:
        for i in noref_ifg:
            print('{}'.format(i), file=f)

    # %% 3rd loop closure check without bad ifgs wrt ref point
    print('\n3rd loop closure check taking into account ref phase...', flush=True)
    print('with {} parallel processing...'.format(_n_para), flush=True)

    ### Parallel processing
    p = q.Pool(_n_para)
    loop_ph_rms_ifg2 = list(np.array(p.map(loop_closure_3rd_wrapper, range(n_loop)), dtype=np.float32))
    p.close()

    bad_ifg_cand2 = []
    good_ifg2 = []
    ### List as good or bad candidate
    for i in range(n_loop):
        ### Find index of ifg
        ix_ifg12, ix_ifg23 = np.where(Aloop[i, :] == 1)[0]
        ix_ifg13 = np.where(Aloop[i, :] == -1)[0][0]
        ifgd12 = ifgdates[ix_ifg12]
        ifgd23 = ifgdates[ix_ifg23]
        ifgd13 = ifgdates[ix_ifg13]

        if np.isnan(loop_ph_rms_ifg2[i]):  # Skipped
            loop_ph_rms_ifg2[i] = '--'  ## Replace
        elif loop_ph_rms_ifg2[i] >= loop_thre:  # Bad loop including bad ifg.
            bad_ifg_cand2.extend([ifgd12, ifgd23, ifgd13])
        else:
            good_ifg2.extend([ifgd12, ifgd23, ifgd13])

    # %% Identify additional bad ifgs and output text
    bad_ifg2 = loop_lib.identify_bad_ifg(bad_ifg_cand2, good_ifg2)

    bad_ifgfile = os.path.join(loopdir, 'bad_ifg_loopref.txt')
    with open(bad_ifgfile, 'w') as f:
        for i in bad_ifg2:
            print('{}'.format(i), file=f)

    # %% Output all bad ifg list and identify remaining candidate of bad ifgs
    ### Merge bad ifg, bad_ifg2, noref_ifg
    bad_ifg2 = list(set(bad_ifg2) - set(keep_ifg))  # LiCSBAS2 ab3f6e5 #182
    bad_ifg_all = list(set(bad_ifg + bad_ifg2 + noref_ifg))  # Remove multiple
    bad_ifg_all.sort()

    ifgdates_good = list(set(ifgdates) - set(bad_ifg_all))
    ifgdates_good.sort()

    bad_ifgfile = os.path.join(infodir, '12bad_ifg.txt')
    with open(bad_ifgfile, 'w') as f:
        for i in bad_ifg_all:
            print('{}'.format(i), file=f)

    ### Identify removed image and output file
    imdates_good = tools_lib.ifgdates2imdates(ifgdates_good)
    imdates_bad = list(set(imdates) - set(imdates_good))
    imdates_bad.sort()

    bad_imfile = os.path.join(infodir, '12removed_image.txt')
    with open(bad_imfile, 'w') as f:
        for i in imdates_bad:
            print('{}'.format(i), file=f)

    ### Remaining candidate of bad ifg
    bad_ifg_cand_res = list(set(bad_ifg_cand2) - set(bad_ifg_all))
    bad_ifg_cand_res.sort()

    bad_ifg_candfile = os.path.join(infodir, '12bad_ifg_cand.txt')
    with open(bad_ifg_candfile, 'w') as f:
        for i in bad_ifg_cand_res:
            print('{}'.format(i), file=f)

    # %% 4th loop to be used to calc n_loop_err and n_ifg_noloop
    print('\n4th loop to compute statistics (and remove pixels with loop errors if nullify was set)', flush=True)
    #print('with {} parallel processing...'.format(_n_para2), flush=True)
    print('WARNING, we now use only one processor - the 4th step is extended and not ready for parallelisation yet ')
    # create 3D cube - False means presumed error in the loop
    # a = np.full((length, width, len(ifgdates)), False)  # , dtype=bool)
    da = xr.DataArray(
        data=np.full((length, width, len(ifgdates)), nullify_aggressive),   # PEB: adding nullify_aggressive option
        dims=["y", "x", "ifgd"],
        coords=dict(y=np.arange(length), x=np.arange(width), ifgd=ifgdates))
    dasize = sys.getsizeof(da) / 1024 / 1024 # MB
    print(' DEBUG: creating additional datacube of '+str(round(dasize))+' MB for checking the loop errors')
    ### Parallel processing
    # p = q.Pool(_n_para2)
    # p = q.Pool(1)  # 2021-11-02: updated nullifying unw pixels with loop phase - to avoid multiple write, no parallelism
    # res = np.array(p.map(loop_closure_4th_wrapper, args), dtype=np.int16)
    # p.close()
    # dataarray is not updated through parallel processing. avoiding parallelisation now
    ns_loop_err, da = loop_closure_4th([0, len(Aloop)], da)
    n_nullify = None
    # ns_loop_err = np.sum(res[:, :, :,], axis=0)
    if nullify:
        n_nullify = np.zeros((length, width), dtype=np.float32)
        if nullify_aggressive:
            print('Aggresive Nullification: nullifying all unws associated with a loop error - not parallel now')
        else:
            print('Original Nullification: nullifying only unws that have not a single closed loop (erroneous in all their loops) - not parallel now')
        for ifgd in ifgdates:
            mask = da.loc[:, :, ifgd].values
            # this will use only unws with mask having both True and False, i.e. all points False = unw not used in any loop, to check
            if not np.min(mask) and np.max(mask):
                if nullify_aggressive:
                    # protect the ref area: assumed valid, never nullify it
                    mask[refy1:refy2, refx1:refx2] = True
                n_nullify = n_nullify + np.multiply(np.logical_not(np.array(mask)), 1)
                nullify_unw(ifgd, mask)

        ### If nullification nullled out the (preliminary) reference area for any used
        ### ifg (typical with --nullify_fix_ref when the ref point is in a minor
        ### connected component - the loop alignment to the major component then makes
        ### the minor one look like pure loop error), downstream steps would react with
        ### 'All nan in ref area' and drop those ifgs. Fallback: point 12ref.txt at the
        ### whole scene so step 13 can find its own stable point over the full area.
        if not (refx1 == 0 and refx2 == width and refy1 == 0 and refy2 == length):
            nulled_ref_ifgs = []
            for ifgd in ifgdates:
                unwfile_r = os.path.join(ifgdir, ifgd, ifgd + PHASE_SUFFIX)
                unw_r = io_lib.read_img(unwfile_r, length, width)
                unw_r[unw_r == 0] = np.nan
                if np.all(np.isnan(unw_r[refy1:refy2, refx1:refx2])):
                    nulled_ref_ifgs.append(ifgd)
            if nulled_ref_ifgs:
                print('\n*** WARNING: the preliminary reference area is fully NULLIFIED in {} ifg(s)'.format(len(nulled_ref_ifgs)), flush=True)
                print('*** (e.g. the ref point was in a minor connected component with --nullify_fix_ref). ***', flush=True)
                print('*** Setting 12ref.txt to the whole-scene token 0:0/0:0 '
                      '(step 13 will search for a stable point over the whole scene). ***', flush=True)
                with open(os.path.join(infodir, '12ref.txt'), 'w') as f:
                    print('0:0/0:0', file=f)
        # recalculating ns_loop_err to be after nullification (long but... ok for now)
        #print('debug 2024/01: keeping n_loop_err from before nullification')
        #ns_loop_err, da = loop_closure_4th([0, len(Aloop)], da)
        # print('Recalculating n_loop_err statistics')
        # ns_loop_err_null, da = loop_closure_4th([0, len(Aloop)], da)



    # generate loop pngs:
    if do_pngs:
        print('')
        print('Generating PNG previews')
        ### Parallel processing
        p = q.Pool(_n_para)
        p.map(generate_pngs, range(n_loop))
        p.close()

    # %% Output loop info, move bad_loop_png
    loop_info_file = os.path.join(loopdir, 'loop_info.txt')
    f = open(loop_info_file, 'w')
    print('# loop_thre: {} rad'.format(loop_thre), file=f)
    print('# *: Removed w/o ref, **: No ref, ***: Removed w/ ref', file=f)
    if rm_ifg_list:
        print('# +: Removed by manually indicating in {}'.format(rm_ifg_list),
              file=f)
    if keep_ifg_list:
        print('# Ifgs manually kept by {} are not regarded as removed'.format(
            keep_ifg_list), file=f)
    print('# /: Candidates of bad loops but causative ifgs unidentified',
          file=f)
    print('# image1   image2   image3 RMS w/oref  w/ref', file=f)

    for i in range(n_loop):
        ### Find index of ifg
        ix_ifg12, ix_ifg23 = np.where(Aloop[i, :] == 1)[0]
        ix_ifg13 = np.where(Aloop[i, :] == -1)[0][0]
        ifgd12 = ifgdates[ix_ifg12]
        ifgd23 = ifgdates[ix_ifg23]
        ifgd13 = ifgdates[ix_ifg13]
        imd1 = ifgd12[:8]
        imd2 = ifgd23[:8]
        imd3 = ifgd23[-8:]

        ## Move loop_png if bad ifg or bad ifg_cand is included
        looppngfile = os.path.join(loop_pngdir, '{0}_{1}_{2}_loop.png'.format(imd1, imd2, imd3))
        badlooppngfile = os.path.join(bad_loop_pngdir, '{0}_{1}_{2}_loop.png'.format(imd1, imd2, imd3))
        badloopcandpngfile = os.path.join(bad_loop_cand_pngdir, '{0}_{1}_{2}_loop.png'.format(imd1, imd2, imd3))

        badloopflag1 = ' '
        badloopflag2 = '  '
        if ifgd12 in bad_ifg1 or ifgd23 in bad_ifg1 or ifgd13 in bad_ifg1:
            badloopflag1 = '*'
            if do_pngs and os.path.exists(looppngfile):
                shutil.move(looppngfile, badlooppngfile)
        elif ifgd12 in rm_ifg or ifgd23 in rm_ifg or ifgd13 in rm_ifg:
            badloopflag1 = '+'
            if do_pngs and os.path.exists(looppngfile):
                shutil.move(looppngfile, badlooppngfile)
        elif ifgd12 in noref_ifg or ifgd23 in noref_ifg or ifgd13 in noref_ifg:
            badloopflag2 = '**'
            if do_pngs and os.path.exists(looppngfile):
                shutil.move(looppngfile, badlooppngfile)
        elif ifgd12 in bad_ifg2 or ifgd23 in bad_ifg2 or ifgd13 in bad_ifg2:
            badloopflag2 = '***'
            if do_pngs and os.path.exists(looppngfile):
                shutil.move(looppngfile, badlooppngfile)
        elif ifgd12 in bad_ifg_cand_res or ifgd23 in bad_ifg_cand_res or ifgd13 in bad_ifg_cand_res:
            badloopflag1 = '/'
            if do_pngs and os.path.exists(looppngfile):
                shutil.move(looppngfile, badloopcandpngfile)

        if type(loop_ph_rms_ifg2[i]) == np.float32:
            str_loop_ph_rms_ifg2 = "{:.2f}".format(loop_ph_rms_ifg2[i])
        else:  ## --
            str_loop_ph_rms_ifg2 = loop_ph_rms_ifg2[i]

        print('{0} {1} {2}    {3:5.2f} {4}  {5:5s} {6}'.format(imd1, imd2, imd3, loop_ph_rms_ifg[i], badloopflag1,
                                                               str_loop_ph_rms_ifg2, badloopflag2), file=f)

    f.close()

    # %% Saving coh_avg, n_unw, and n_loop_err only for good ifgs
    print('\nSaving coh_avg, n_unw, and n_loop_err...', flush=True)


    ### Calc coh avg and n_unw
    coh_avg = np.zeros((length, width), dtype=np.float32)
    n_coh = np.zeros((length, width), dtype=np.int16)
    n_unw = np.zeros((length, width), dtype=np.int16)

    btemps = tools_lib.calc_temporal_baseline(ifgdates_good)
    thisbtemp = max(set(btemps), key=btemps.count)
    coh_avg_freq = np.zeros((length, width), dtype=np.float32)
    n_coh_freq = np.zeros((length, width), dtype=np.int16)
    ii = 0
    for ifgd in ifgdates_good:
        ccfile = os.path.join(ifgdir, ifgd, ifgd + '.cc')
        if os.path.getsize(ccfile) == length * width:
            coh = io_lib.read_img(ccfile, length, width, np.uint8)
            coh = coh.astype(np.float32) / 255
        else:
            coh = io_lib.read_img(ccfile, length, width)
            coh[np.isnan(coh)] = 0  # Fill nan with 0

        coh_avg += coh
        n_coh += (coh != 0)
        if btemps[ii] == thisbtemp:
            coh_avg_freq += coh
            n_coh_freq += (coh != 0)
        ii = ii + 1
        unwfile = os.path.join(ifgdir, ifgd, ifgd + PHASE_SUFFIX) # after nullification
        #unwfile_ori = os.path.join(ifgdir, ifgd, ifgd + '.unw.ori')
        #if os.path.exists(unwfile_ori):
        #    unwfile = unwfile_ori
        unw = io_lib.read_img(unwfile, length, width)
        unw[unw == 0] = np.nan # Fill 0 with nan
        n_unw += ~np.isnan(unw) # Summing number of unnan unw

    coh_avg[n_coh == 0] = np.nan
    n_coh[n_coh == 0] = 1  # to avoid zero division
    coh_avg = coh_avg / n_coh
    coh_avg[coh_avg == 0] = np.nan

    coh_avg_freq[n_coh_freq == 0] = np.nan
    n_coh_freq[n_coh_freq == 0] = 1  # to avoid zero division
    coh_avg_freq = coh_avg_freq / n_coh_freq
    coh_avg_freq[coh_avg_freq == 0] = np.nan

    ### Save files
    n_unwfile = os.path.join(resultsdir, 'n_unw')
    np.float32(n_unw).tofile(n_unwfile)

    coh_avgfile = os.path.join(resultsdir, 'coh_avg')
    coh_avg.tofile(coh_avgfile)

    coh_avgFfile = os.path.join(resultsdir, 'coh_avg_'+str(thisbtemp))
    coh_avg_freq.tofile(coh_avgFfile)

    n_loop_errfile = os.path.join(resultsdir, 'n_loop_err')
    np.float32(ns_loop_err).tofile(n_loop_errfile)

    # ML: store ratio, use instead of looperr?
    ns_loop_err_rat = ns_loop_err / n_loop
    n_loop_err_rat_file = os.path.join(resultsdir, 'n_loop_err_rat')
    np.float32(ns_loop_err_rat).tofile(n_loop_err_rat_file)

    if n_nullify is not None:
        # if save_ori_unw:   #ML: saving always
        n_nullify_file = os.path.join(resultsdir, 'n_nullify')
        np.float32(n_nullify).tofile(n_nullify_file)
        #
        # ML: store ratio (is similar to ns_loop_err_rat?)
        n_nullify_rat = n_nullify/(n_unw - len(no_loop_ifg))
        n_nullify_rat_file = os.path.join(resultsdir, 'n_nullify_rat')
        np.float32(n_nullify_rat).tofile(n_nullify_rat_file)

    ### Save png
    title = 'Average coherence'
    plot_lib.make_im_png(coh_avg, coh_avgfile + '.png', cmap_noise, title, cbar_label='coherence')

    title = 'Average {} days coherence'.format(str(thisbtemp))
    plot_lib.make_im_png(coh_avg_freq, coh_avgFfile + '.png', cmap_noise, title, cbar_label='coherence')

    title = 'Number of used unw data'
    plot_lib.make_im_png(n_unw, n_unwfile + '.png', cmap_noise, title, n_im)

    if nullify:
        strnul = ' (before nullification)'
    else:
        strnul = ''
    title = 'Number of unclosed loops'+strnul
    plot_lib.make_im_png(ns_loop_err, n_loop_errfile + '.png', cmap_noise_r, title)

    title = 'Ratio of unclosed loops vs all triplets'+strnul
    plot_lib.make_im_png(ns_loop_err_rat, n_loop_err_rat_file + '.png', cmap_noise_r, title)

    if n_nullify is not None:
        title = 'Number of nullified ifgs'
        plot_lib.make_im_png(n_nullify, n_nullify_file + '.png', cmap_noise_r, title)
        #
        title = 'Ratio of nullified pixels in unw data with loops'
        plot_lib.make_im_png(n_nullify_rat, n_nullify_rat_file + '.png', cmap_noise_r, title)

    # %% Link ras
    ### First, identify suffix of raster image (ras, bmp, or png?)
    unwfile = os.path.join(ifgdir, ifgdates[0], ifgdates[0] + PHASE_SUFFIX)
    if os.path.exists(unwfile + '.ras'):
        suffix = '.ras'
    elif os.path.exists(unwfile + '.bmp'):
        suffix = '.bmp'
    elif os.path.exists(unwfile + '.png'):
        suffix = '.png'
    elif os.path.exists(unwfile + '.jpg'):
        suffix = '.jpg'
    else:
        suffix = ''
    if suffix:
        for ifgd in ifgdates:
            rasname = ifgd + PHASE_SUFFIX + suffix
            rasorg = os.path.join(ifgdir, ifgd, rasname)
            ### Bad ifgs
            if ifgd in bad_ifg_all:
                os.symlink(os.path.relpath(rasorg, bad_ifgrasdir), os.path.join(bad_ifgrasdir, rasname))
            ### Remaining bad ifg candidates
            elif ifgd in bad_ifg_cand_res:
                os.symlink(os.path.relpath(rasorg, bad_ifg_candrasdir), os.path.join(bad_ifg_candrasdir, rasname))
            ### Good ifgs
            else:
                os.symlink(os.path.relpath(rasorg, ifg_rasdir), os.path.join(ifg_rasdir, rasname))
            if ifgd in no_loop_ifg:
                os.symlink(os.path.relpath(rasorg, no_loop_ifgrasdir), os.path.join(no_loop_ifgrasdir, rasname))

    # %% Plot network
    ## Read bperp data or dummy
    bperp_file = os.path.join(ifgdir, 'baselines')
    if os.path.exists(bperp_file):
        with open(bperp_file, 'r') as f:
            lines = [line.strip() for line in f if line.strip()]  # Remove empty lines
        if len(lines) >= len(imdates):  # Ensure enough entries
            bperp = io_lib.read_bperp_file(bperp_file, imdates)
        else:
            ##baselines file contain fewer entries than the number of ifgs, so dummy values will be used
            bperp = np.random.random(len(imdates)).tolist()
    else:  # Generate dummy baselines if file doesn't exist
        print(f"WARNING: Baselines file not found. Using dummy values.")
        bperp = np.random.random(len(imdates)).tolist()
    

    pngfile = os.path.join(netdir, 'network12_all.png')
    plot_lib.plot_network(ifgdates, bperp, [], pngfile)

    pngfile = os.path.join(netdir, 'network12.png')
    plot_lib.plot_network(ifgdates, bperp, bad_ifg_all, pngfile)

    pngfile = os.path.join(netdir, 'network12_nobad.png')
    plot_lib.plot_network(ifgdates, bperp, bad_ifg_all, pngfile, plot_bad=False)

    ### Network info
    ## Identify gaps
    G = inv_lib.make_sb_matrix(ifgdates_good)
    ixs_inc_gap = np.where(G.sum(axis=0) == 0)[0]

    ## Connected network
    ix1 = 0
    connected_list = []
    for ix2 in np.append(ixs_inc_gap, len(imdates_good) - 1):  # append for last image
        imd1 = imdates_good[ix1]
        imd2 = imdates_good[ix2]
        dyear = (dt.datetime.strptime(imd2, '%Y%m%d').toordinal() - dt.datetime.strptime(imd1,
                                                                                         '%Y%m%d').toordinal()) / 365.25
        n_im_connect = ix2 - ix1 + 1
        connected_list.append([imdates_good[ix1], imdates_good[ix2], dyear, n_im_connect])
        ix1 = ix2 + 1  # Next connection

    # %% Caution about no_loop ifg, remaining large RMS loop and gap
    ### no_loop ifg
    if len(no_loop_ifg) != 0:
        no_loop_ifgfile = os.path.join(infodir, '12no_loop_ifg.txt')
        with open(no_loop_ifgfile, 'w') as f:
            print("\nThere are {} ifgs without loop, recommend to check manually in no_loop_ifg_ras12".format(
                len(no_loop_ifg)), flush=True)
            for ifgd in no_loop_ifg:
                print('{}'.format(ifgd), flush=True)
                print('{}'.format(ifgd), file=f)

    ### Remaining candidates of bad ifgs
    if len(bad_ifg_cand_res) != 0:
        print("\nThere are {} remaining candidates of bad ifgs but not identified.".format(len(bad_ifg_cand_res)),
              flush=True)
        print("Check 12bad_ifg_cand_ras and loop/bad_loop_cand_png.", flush=True)
    #        for ifgd in bad_ifg_cand_res:
    #            print('{}'.format(ifgd))

    print('\n{0}/{1} ifgs are discarded from further processing.'.format(len(bad_ifg_all), n_ifg), flush=True)
    for ifgd in bad_ifg_all:
        print('{}'.format(ifgd), flush=True)

    ### Gap
    gap_infofile = os.path.join(infodir, '12network_gap_info.txt')
    with open(gap_infofile, 'w') as f:
        if ixs_inc_gap.size != 0:
            print("Gaps between:", file=f)
            print("\nGaps in network between:", flush=True)
            for ix in ixs_inc_gap:
                print("{} {}".format(imdates_good[ix], imdates_good[ix + 1]), file=f)
                print("{} {}".format(imdates_good[ix], imdates_good[ix + 1]), flush=True)

        print("\nConnected network (year, n_image):", file=f)
        print("\nConnected network (year, n_image):", flush=True)
        for list1 in connected_list:
            print("{0}-{1} ({2:.2f}, {3})".format(list1[0], list1[1], list1[2], list1[3]), file=f)
            print("{0}-{1} ({2:.2f}, {3})".format(list1[0], list1[1], list1[2], list1[3]), flush=True)

    print('\nIf you want to change the bad ifgs to be discarded, re-run with different thresholds before next step.',
          flush=True)

    # %% Finish
    elapsed_time = time.time() - start
    hour = int(elapsed_time / 3600)
    minite = int(np.mod((elapsed_time / 60), 60))
    sec = int(np.mod(elapsed_time, 60))
    print("\nElapsed time: {0:02}h {1:02}m {2:02}s".format(hour, minite, sec))

    print('\n{} Successfully finished!!\n'.format(os.path.basename(argv[0])))
    print('Output directory: {}\n'.format(os.path.relpath(tsadir)))


def generate_pngs(i):
    n_loop = Aloop.shape[0]

    ### Read unw
    unw12, unw23, unw13, ifgd12, ifgd23, ifgd13 = loop_lib.read_unw_loop_ph(Aloop[i, :], ifgdates, ifgdir, length, width, suffix=PHASE_SUFFIX)

    ### Skip if bad ifg is included
    if ifgd12 in bad_ifg or ifgd23 in bad_ifg or ifgd13 in bad_ifg:
        return

    ### Skip if noref ifg is included
    if ifgd12 in noref_ifg or ifgd23 in noref_ifg or ifgd13 in noref_ifg:
        return

    ## Skip if no data in ref area in any unw. It is bad data.
    ref_unw12 = np.nanmean(unw12[refy1:refy2, refx1:refx2])
    ref_unw23 = np.nanmean(unw23[refy1:refy2, refx1:refx2])
    ref_unw13 = np.nanmean(unw13[refy1:refy2, refx1:refx2])

    ## Calculate loop phase taking into account ref phase
    loop_ph = unw12 + unw23 - unw13 - (ref_unw12 + ref_unw23 - ref_unw13)

    # getting some average information
    if np.all(np.isnan(loop_ph)):
        bias = np.nan
        rms = np.inf
    else:
        if not sbovl:
            # 2pi*n / median bias removal is only meaningful for phase (rad), not for mm (--sbovl)
            if not sbovl:
                # 2pi*n / median bias removal is only meaningful for phase (rad), not for mm (--sbovl)
                loop_2pin = np.round(np.nanmedian(loop_ph) / (2 * np.pi)) * 2 * np.pi
                loop_ph = loop_ph - loop_2pin  # unbias 2pi x n

                if multi_prime:
                    bias = np.nanmedian(loop_ph)
                    loop_ph = loop_ph - bias  # unbias inconsistent fraction phase

        rms = np.sqrt(np.nanmean(loop_ph ** 2))

    ### Output png. If exist in old, move to save time
    imd1 = ifgd12[:8]
    imd2 = ifgd23[:8]
    imd3 = ifgd23[-8:]
    png = os.path.join(loop_pngdir, imd1 + '_' + imd2 + '_' + imd3 + '_loop.png')
    oldpng = os.path.join(loop_pngdir + '_old/', imd1 + '_' + imd2 + '_' + imd3 + '_loop.png')
    if os.path.exists(oldpng):
        ### Just move from old png
        shutil.move(oldpng, loop_pngdir)
    else:
        ### Make png. Take time a little.
        if sbovl:
            titles4 = ['{} ({})'.format(ifgd, PHASE_UNIT) for ifgd in (ifgd12, ifgd23, ifgd13)]
        else:
            titles4 = ['{} ({}*2pi/cycle)'.format(ifgd12, cycle),
                       '{} ({}*2pi/cycle)'.format(ifgd23, cycle),
                       '{} ({}*2pi/cycle)'.format(ifgd13, cycle), ]
        if multi_prime and not sbovl:
            titles4.append('Loop (STD={:.2f}rad, bias={:.2f}rad)'.format(rms, bias))
        else:
            titles4.append('Loop phase (RMS={:.2f}{})'.format(rms, PHASE_UNIT))

        loop_lib.make_loop_png(unw12, unw23, unw13, loop_ph, png, titles4, cycle, is_rad=not sbovl)


# %%
def loop_closure_1st_wrapper(i):
    '''
    ML:
    this will read all loops, calculate the loop closure phase, and then:
    - use median value of loop phase to unbias the 2pi x n (average) shift --- (is it really correct?)
    - use (unbiased) median to shift the overall offset (use of multi_prime -- recommended)
    - calculate RMSE as a sqrt(mean(loop phase ^2)) - perhaps ok for the first estimate..
    '''
    n_loop = Aloop.shape[0]

    if np.mod(i, 100) == 0:
        print("  {0:3}/{1:3}th loop...".format(i, n_loop), flush=True)

    unw12, unw23, unw13, ifgd12, ifgd23, ifgd13 = loop_lib.read_unw_loop_ph(Aloop[i, :], ifgdates, ifgdir, length, width, suffix=PHASE_SUFFIX)

    ## Calculate loop phase and check n bias (2pi*n)
    loop_ph = unw12 + unw23 - unw13

    if np.all(np.isnan(loop_ph)):
        bias = np.nan
        rms = np.inf
    else:
        if not sbovl:
            # 2pi*n / median bias removal is only meaningful for phase (rad), not for mm (--sbovl)
            if not sbovl:
                # 2pi*n / median bias removal is only meaningful for phase (rad), not for mm (--sbovl)
                loop_2pin = np.round(np.nanmedian(loop_ph) / (2 * np.pi)) * 2 * np.pi
                loop_ph = loop_ph - loop_2pin  # unbias 2pi x n

                if multi_prime:
                    bias = np.nanmedian(loop_ph)
                    loop_ph = loop_ph - bias  # unbias inconsistent fraction phase

        rms = np.sqrt(np.nanmean(loop_ph ** 2))

    '''
    # moved to the last stage, i.e. after multi-prime and nullify corrections
    ### Output png. If exist in old, move to save time
    imd1 = ifgd12[:8]
    imd2 = ifgd23[:8]
    imd3 = ifgd23[-8:]
    png = os.path.join(loop_pngdir, imd1+'_'+imd2+'_'+imd3+'_loop.png')
    oldpng = os.path.join(loop_pngdir+'_old/', imd1+'_'+imd2+'_'+imd3+'_loop.png')
    if os.path.exists(oldpng):
        ### Just move from old png
        shutil.move(oldpng, loop_pngdir)
    else:
        ### Make png. Take time a little.
        titles4 = ['{} ({}*2pi/cycle)'.format(ifgd12, cycle),
                   '{} ({}*2pi/cycle)'.format(ifgd23, cycle),
                   '{} ({}*2pi/cycle)'.format(ifgd13, cycle),]
        if multi_prime:
            titles4.append('Loop (STD={:.2f}rad, bias={:.2f}rad)'.format(rms, bias))
        else:
            titles4.append('Loop phase (RMS={:.2f}rad)'.format(rms))

        loop_lib.make_loop_png(unw12, unw23, unw13, loop_ph, png, titles4, cycle)
`   '''

    return rms


# %%
def loop_closure_2nd_wrapper(args):
    '''
    ML:
    working point-wise
    identify pixels with unw errors, i.e. if loop phase > pi (only working in squared)
    also calculating rms per pixel
    NOTE, here the reference is median of whole scene (if using multi-prime - super-recommended)
    '''
    i0, i1 = args
    n_loop = Aloop.shape[0]
    ns_loop_ph1 = np.zeros((length, width), dtype=np.float32)
    ns_bad_loop1 = np.zeros((length, width), dtype=np.float32)
    loop_ph_rms_points1 = np.zeros((length, width), dtype=np.float32)

    for i in range(i0, i1):
        if np.mod(i, 100) == 0:
            print("  {0:3}/{1:3}th loop...".format(i, n_loop), flush=True)

        ### Read unw
        unw12, unw23, unw13, ifgd12, ifgd23, ifgd13 = loop_lib.read_unw_loop_ph(Aloop[i, :], ifgdates, ifgdir, length, width, suffix=PHASE_SUFFIX)

        ### Skip if bad ifg is included
        if ifgd12 in bad_ifg or ifgd23 in bad_ifg or ifgd13 in bad_ifg:
            continue

        ## Calculate loop phase and rms at points
        loop_ph = unw12 + unw23 - unw13

        if not np.all(np.isnan(loop_ph)):
            if not sbovl:
                # 2pi*n / median bias removal is only meaningful for phase (rad), not for mm (--sbovl)
                loop_2pin = np.round(np.nanmedian(loop_ph) / (2 * np.pi)) * 2 * np.pi
                loop_ph = loop_ph - loop_2pin  # unbias 2pi x n

                if multi_prime:
                    bias = np.nanmedian(loop_ph)
                    loop_ph = loop_ph - bias  # unbias inconsistent fraction phase

        ns_loop_ph1 = ns_loop_ph1 + ~np.isnan(loop_ph)

        loop_ph_sq = loop_ph ** 2
        loop_ph_sq[np.isnan(loop_ph_sq)] = 0
        loop_ph_rms_points1 = loop_ph_rms_points1 + loop_ph_sq

        ns_bad_loop1 = ns_bad_loop1 + (loop_ph_sq > nullify_threshold ** 2)  # suspected unw error
    #        ns_bad_loop = ns_bad_loop+(np.abs(loop_ph)>loop_thre)
    ## multiple nan seem to generate RuntimeWarning

    return ns_loop_ph1, ns_bad_loop1, loop_ph_rms_points1


# %%
def loop_closure_3rd_wrapper(i):
    '''
    ML
    using previously set reference point, recalculate loop errors and return standard deviation (as RMS) per pixel
    '''
    n_loop = Aloop.shape[0]

    if np.mod(i, 100) == 0:
        print("  {0:3}/{1:3}th loop...".format(i, n_loop), flush=True)

    ### Read unw
    unw12, unw23, unw13, ifgd12, ifgd23, ifgd13 = loop_lib.read_unw_loop_ph(Aloop[i, :], ifgdates, ifgdir, length, width, suffix=PHASE_SUFFIX)

    ### Skip if bad ifg is included
    if ifgd12 in bad_ifg or ifgd23 in bad_ifg or ifgd13 in bad_ifg:
        return np.nan

    ### Skip if noref ifg is included
    if ifgd12 in noref_ifg or ifgd23 in noref_ifg or ifgd13 in noref_ifg:
        return np.nan

    ## Skip if no data in ref area in any unw. It is bad data.
    ref_unw12 = np.nanmean(unw12[refy1:refy2, refx1:refx2])
    ref_unw23 = np.nanmean(unw23[refy1:refy2, refx1:refx2])
    ref_unw13 = np.nanmean(unw13[refy1:refy2, refx1:refx2])

    if sbovl:
        # sbovl data are mm (not rad): no ref-area compensation
        loop_ph = unw12 + unw23 - unw13
    else:
        ## Calculate loop phase taking into account ref phase
        loop_ph = unw12 + unw23 - unw13 - (ref_unw12 + ref_unw23 - ref_unw13)
    return np.sqrt(np.nanmean((loop_ph) ** 2))


# %%
def loop_closure_4th_wrapper_NOTUSED(args):
    '''
    ML:
    same as 3rd wrapper, but calculate n_loop_err as number of loop errors > pi, per
    2024/1X: not used as we improve the nullification routine in the non-parallelised version
    '''
    i0, i1 = args
    n_loop = Aloop.shape[0]
    ns_loop_err1 = np.zeros((length, width), dtype=np.int16)
    for i in range(i0, i1):
        if np.mod(i, 100) == 0:
            print("  {0:3}/{1:3}th loop...".format(i, n_loop), flush=True)
        ### Read unw
        unw12, unw23, unw13, ifgd12, ifgd23, ifgd13 = loop_lib.read_unw_loop_ph(Aloop[i, :], ifgdates, ifgdir, length, width, suffix=PHASE_SUFFIX)
        ### Skip if bad ifg is included
        if ifgd12 in bad_ifg_all or ifgd23 in bad_ifg_all or ifgd13 in bad_ifg_all:
            # print('skipping '+ifgd13)
            continue
        ## Compute ref
        ref_unw12 = np.nanmean(unw12[refy1:refy2, refx1:refx2])
        ref_unw23 = np.nanmean(unw23[refy1:refy2, refx1:refx2])
        ref_unw13 = np.nanmean(unw13[refy1:refy2, refx1:refx2])
        ## Calculate loop phase taking into account ref phase
        loop_ph = unw12 + unw23 - unw13 - (ref_unw12 + ref_unw23 - ref_unw13)
        ## Count number of loops with suspected unwrap error (>pi)
        loop_ph[np.isnan(loop_ph)] = 0  # to avoid warning
        is_error = np.abs(loop_ph) > np.pi
        # da.loc[:,:,ifgd12] = da.loc[:,:,ifgd12]+is_error
        # da.loc[:,:,ifgd23] = da.loc[:,:,ifgd23]+is_error
        # da.loc[:,:,ifgd13] = da.loc[:,:,ifgd13]+is_error
        ns_loop_err1 = ns_loop_err1 + is_error  # suspected unw error
    return ns_loop_err1


# version without parallelism
def loop_closure_4th(args, da):
    ''' This function tries to identify loop closure errors related to a given ifg.
        Indeed, this has two steps resulting in updated da, so the first step might be paralelised.
        However... the parallelism would construct large datacubes of lines X pixels X noifgs that then would get merged
        So I (ML) instead leave this to one processor only, trying to save memory
    '''
    #nullify_threshold = np.pi
    i0, i1 = args
    n_loop = Aloop.shape[0]
    ns_loop_err1 = np.zeros((length, width), dtype=np.uint8)
    A = np.zeros((length, width, len(ifgdates)), dtype=np.int8)
    B = np.zeros((length, width, len(ifgdates)), dtype=np.int8)
    ns_loop_all = xr.DataArray(
        data=A,
        dims=["y", "x", "ifgd"],
        coords=dict(y=np.arange(length), x=np.arange(width), ifgd=ifgdates))
    ns_loop_bad = xr.DataArray(
        data=B,
        dims=["y", "x", "ifgd"],
        coords=dict(y=np.arange(length), x=np.arange(width), ifgd=ifgdates))
    one_array = np.ones((length, width), dtype=np.int8)
    loop_ph_wrapped_sum = np.zeros((length, width), dtype=np.float32)
    loop_ph_wrapped_sum_abs = np.zeros((length, width), dtype=np.float32)
    nonan_count = np.zeros((length, width), dtype=np.float32) # although int16 would also do if needed..
    for i in range(i0, i1):
        if np.mod(i, 100) == 0:
            print("  {0:3}/{1:3}th loop...".format(i, n_loop), flush=True)
        ### Read unw
        unw12, unw23, unw13, ifgd12, ifgd23, ifgd13 = loop_lib.read_unw_loop_ph(Aloop[i, :], ifgdates, ifgdir, length, width, suffix=PHASE_SUFFIX)
        #
        ### Skip if bad ifg is included
        if ifgd12 in bad_ifg_all or ifgd23 in bad_ifg_all or ifgd13 in bad_ifg_all:
            # print('skipping '+ifgd13)
            continue
        ## Compute ref
        ref_unw12 = np.nanmean(unw12[refy1:refy2, refx1:refx2])
        ref_unw23 = np.nanmean(unw23[refy1:refy2, refx1:refx2])
        ref_unw13 = np.nanmean(unw13[refy1:refy2, refx1:refx2])
        if sbovl:
            # sbovl data are mm (not rad): no ref-area compensation
            loop_ph = unw12 + unw23 - unw13
        else:
            ## Calculate loop phase taking into account ref phase
            loop_ph = unw12 + unw23 - unw13 - (ref_unw12 + ref_unw23 - ref_unw13)
        # once referred to point that is considered ok (high coh == probably no phase bias), check for unw error of ref
        if nullify_fix_ref and not sbovl:
            # the 2pi phase-ambiguity fix is only meaningful for rad, not for mm (--sbovl)
            # 2026/02 ML: allowing skipping this option, as this would result in aligning to the 'major connected component' that may not be the one we focus on
            peaks, k = np.histogram(loop_ph/2/np.pi, np.arange(-3.5, 4.5, 1)) # searching for k>=-3 to k<=+3 where k is the integer number of phase ambiguity
            loop_ph = loop_ph - round(k[np.argmax(peaks)]+0.1)*(2*np.pi)
        #
        one_array_loop = one_array.copy()
        one_array_loop[np.isnan(loop_ph)] = 0
        ns_loop_all.loc[:, :, ifgd12] = ns_loop_all.loc[:, :, ifgd12] + one_array_loop
        ns_loop_all.loc[:, :, ifgd23] = ns_loop_all.loc[:, :, ifgd23] + one_array_loop
        ns_loop_all.loc[:, :, ifgd13] = ns_loop_all.loc[:, :, ifgd13] + one_array_loop
        ## Count number of loops with suspected unwrap error (by default >pi)
        nonan_count = nonan_count + (1 * (~np.isnan(loop_ph)))
        loop_ph[np.isnan(loop_ph)] = 0  # to avoid warning
        ## Summing the phase closure values -> will get average (wrapped) phase
        ## (for --sbovl the inputs are mm, not rad: plain (absolute) mean, no phase wrapping)
        if sbovl:
            loop_ph_wrapped_sum = loop_ph_wrapped_sum + loop_ph
            loop_ph_wrapped_sum_abs = loop_ph_wrapped_sum_abs + np.abs(loop_ph)
        else:
            loop_ph_wrapped_sum = loop_ph_wrapped_sum + np.angle(np.exp(1j * loop_ph))
            loop_ph_wrapped_sum_abs = loop_ph_wrapped_sum_abs + np.abs(np.angle(np.exp(1j * loop_ph)))
        is_ok = np.abs(loop_ph) < nullify_threshold
        if nullify_aggressive:
            da.loc[:, :, ifgd12] = np.logical_and(da.loc[:, :, ifgd12], is_ok)
            da.loc[:, :, ifgd23] = np.logical_and(da.loc[:, :, ifgd23], is_ok)
            da.loc[:, :, ifgd13] = np.logical_and(da.loc[:, :, ifgd13], is_ok)
        else:
            da.loc[:, :, ifgd12] = np.logical_or(da.loc[:, :, ifgd12], is_ok)
            da.loc[:, :, ifgd23] = np.logical_or(da.loc[:, :, ifgd23], is_ok)
            da.loc[:, :, ifgd13] = np.logical_or(da.loc[:, :, ifgd13], is_ok)
        ns_loop_err1 = ns_loop_err1 + (1 * ~is_ok).astype(np.uint8)  # suspected unw error
        ns_loop_bad.loc[:, :, ifgd12] = ns_loop_bad.loc[:, :, ifgd12] + (1 * ~is_ok).astype(np.int8)
        ns_loop_bad.loc[:, :, ifgd23] = ns_loop_bad.loc[:, :, ifgd23] + (1 * ~is_ok).astype(np.int8)
        ns_loop_bad.loc[:, :, ifgd13] = ns_loop_bad.loc[:, :, ifgd13] + (1 * ~is_ok).astype(np.int8)
    #ns_loop_err1 = np.array(ns_loop_err1, dtype=np.int16)
    print('storing the average loop phase closure error')
    nonan_count[nonan_count==0] = np.nan # avoid infinity
    file = os.path.join(resultsdir, 'loop_ph_avg')
    #np.float32(loop_ph_wrapped_sum/n_loop).tofile(file)
    np.float32(loop_ph_wrapped_sum / nonan_count).tofile(file)
    title = 'Average phase loop closure error ({})'.format(PHASE_UNIT)
    # plot_lib.make_im_png(loop_ph_wrapped_sum_abs/n_loop, file + '.png', cmap_noise_r, title)
    try:
        plot_lib.make_im_png(loop_ph_avg, file + '.png', cmap_noise_r, title, cbar_label=PHASE_UNIT)
    except:
        print('WARNING, loop_ph_avg (without abs) is probably wrong')
    # and create preview only for the abs (for masking)
    file = os.path.join(resultsdir, 'loop_ph_avg_abs')
    #np.float32(loop_ph_wrapped_sum_abs/n_loop).tofile(file)
    loop_ph_avg_abs = np.abs(loop_ph_wrapped_sum_abs / nonan_count) # strange - there are negative values... fixing by abs as probably just numerical issue
    np.float32(loop_ph_avg_abs).tofile(file)
    title = 'Average phase loop closure error (abs) ({})'.format(PHASE_UNIT)
    #plot_lib.make_im_png(loop_ph_wrapped_sum_abs/n_loop, file + '.png', cmap_noise_r, title)
    plot_lib.make_im_png(loop_ph_avg_abs, file + '.png', cmap_noise_r, title, cbar_label=PHASE_UNIT)
    # for debugging as there are strange high values... very weird..
    file = os.path.join(resultsdir, 'debug_nonan_count')
    np.float32(nonan_count).tofile(file)
    file = os.path.join(resultsdir, 'debug_loop_ph_wrapped_sum_abs')
    np.float32(loop_ph_wrapped_sum_abs).tofile(file)
    file = os.path.join(resultsdir, 'loop_ph_wrapped_sum') # but the sum can be actually useful (!?)
    np.float32(loop_ph_wrapped_sum).tofile(file)
    del nonan_count
    del loop_ph_wrapped_sum_abs
    del loop_ph_wrapped_sum

    #
    # Lin Shen update ---- WARNING / TODO: 
    print('Updating the loop closure error matrix - identifying (in)correct ifgs')
    for i in range(i0, i1):
        if np.mod(i, 100) == 0:
            print("  {0:3}/{1:3}th loop...".format(i, n_loop), flush=True)
        ### Read unw
        unw12, unw23, unw13, ifgd12, ifgd23, ifgd13 = loop_lib.read_unw_loop_ph(Aloop[i, :], ifgdates, ifgdir, length, width, suffix=PHASE_SUFFIX)
        with np.errstate(divide='ignore', invalid='ignore'):
            ratio1 = np.divide(np.array(ns_loop_bad.loc[:, :, ifgd12], dtype=np.float32),
                               np.array(ns_loop_all.loc[:, :, ifgd12], np.float32))
        with np.errstate(divide='ignore', invalid='ignore'):
            ratio2 = np.divide(np.array(ns_loop_bad.loc[:, :, ifgd23], dtype=np.float32),
                               np.array(ns_loop_all.loc[:, :, ifgd23], np.float32))
        with np.errstate(divide='ignore', invalid='ignore'):
            ratio3 = np.divide(np.array(ns_loop_bad.loc[:, :, ifgd13], dtype=np.float32),
                               np.array(ns_loop_all.loc[:, :, ifgd13], np.float32))
        ratio1[np.isnan(ratio1)] = 0
        ratio2[np.isnan(ratio2)] = 0
        ratio3[np.isnan(ratio3)] = 0
        # ratio1[ratio1<0.1]=0
        # ratio2[ratio2<0.1]=0
        # ratio3[ratio3<0.1]=0
        ratio = np.stack((ratio1, ratio2, ratio3))
        n_index = np.nanargmax(ratio, axis=0)
        max_is_zero = np.nanmax(ratio, axis=0) == 0
        n_index1 = np.logical_and(n_index == 0, ~max_is_zero)
        da.loc[:, :, ifgd12] = np.logical_and(da.loc[:, :, ifgd12], ~n_index1)
        n_index2 = np.logical_and(n_index == 1, ~max_is_zero)
        da.loc[:, :, ifgd23] = np.logical_and(da.loc[:, :, ifgd23], ~n_index2)
        n_index3 = np.logical_and(n_index == 2, ~max_is_zero)
        da.loc[:, :, ifgd13] = np.logical_and(da.loc[:, :, ifgd13], ~n_index3)
    return ns_loop_err1, da


def nullify_unw(ifgd, mask):
    unwfile = os.path.join(ifgdir, ifgd, ifgd + PHASE_SUFFIX)
    if sbovl:
        unwinfile = unwfile  # no .ori backup for the sbovl mm file
    else:
        unwfile_ori = os.path.join(ifgdir, ifgd, ifgd + '.unw.ori')
        unwinfile = unwfile
        if os.path.exists(unwfile_ori):
            unwinfile = unwfile_ori # this one is to be read for nullification
        elif save_ori_unw:
            # copy to ori for backup
            shutil.copy(unwfile, unwfile_ori)
            if os.path.exists(unwfile+'.png'):
                shutil.move(unwfile+'.png', unwfile_ori+'.png')
            if os.path.exists(unwfile+'.ras'):
                shutil.move(unwfile+'.ras', unwfile_ori+'.ras')
    if os.path.exists(unwinfile):
        unw = io_lib.read_img(unwinfile, length, width)
        # unw[mask==False]=0  # should be ok but it appears as 0 in preview...
        unw[mask == False] = np.nan
        unw.tofile(unwfile)
        # here we nullified based on the mask, now let's generate preview as well
        unwpngfile = unwfile + '.png'
        if nullify_aggressive:
            unwpngfile = unwfile + '.aggressive_null.png'
        if not os.path.exists(unwpngfile):
            # use LiCSBAS preview generator
            cmap_wrap = cmc.romaO
            cycle = 3
            if sbovl:
                plot_lib.make_im_png(unw, unwpngfile, 'viridis', unwfile, cbar=True, cbar_label=PHASE_UNIT)
            else:
                plot_lib.make_im_png(np.angle(np.exp(1j * unw / cycle) * cycle), unwpngfile, cmap_wrap,
                                     unwfile, vmin=-np.pi, vmax=np.pi, cbar=True, cbar_label='rad')

# %% main
if __name__ == "__main__":
    sys.exit(main())
