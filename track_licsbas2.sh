#!/usr/bin/env bash
# LiCSBAS2 (the SEPARATE upstream project) update tracker for LiCSBAS v3.
# Thin wrapper around `python -m licsbas.tools.licsbas2_track`.
#
#   ./track_licsbas2.sh status
#   ./track_licsbas2.sh updates [--limit N] [--diff N]
#   ./track_licsbas2.sh show <sha> [--diff N]
#   ./track_licsbas2.sh mark <sha|head> --note "decision"
#   ./track_licsbas2.sh baseline <sha|head> --note "..."
#
# The routine (semantic review, how to decide what to incorporate) is in:
#   .agents/skills/licsbas2-track/SKILL.md
# The committed decision log is LICSBAS2_UPDATES.md.
set -euo pipefail
cd "$(dirname "$0")"
PY="${LICSBAS2_TRACK_PYTHON:-${HOME}/micromamba/envs/insar/bin/python}"
[ -x "$PY" ] || PY=python3
exec "$PY" -m licsbas.tools.licsbas2_track "$@"
