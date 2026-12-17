#!/usr/bin/env python3
"""Legacy wrapper for the console entry point ``licsbas-15op-licsatmo``.

Kept for the traditional PATH-based workflow (see bashrc_LiCSBAS.sh).
Prefer the entry point, or ``python -m licsbas.steps._15op_licsatmo``.

NOTE: EXPERIMENTAL.  Requires the git-only ``licsatmo`` + ``licsalert``
packages (https://github.com/comet-licsar/LiCSAtmo and
https://github.com/comet-licsar/LiCSAlert) and a working GDAL install.
Install with ``pip install "licsbas[licsatmo]"``.
"""
import sys

from licsbas.steps._15op_licsatmo import main

sys.exit(main() or 0)
