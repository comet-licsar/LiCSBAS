"""
Track LiCSBAS2 (the SEPARATE upstream project, `https://github.com/yumorishita/LiCSBAS2`)
for changes that may be worth incorporating into LiCSBAS v3 (THIS repo).

READ-ONLY by design: this tool only fetches/lists/shows upstream commits and records
review state. It NEVER copies or merges code. The actual backporting is always a
semantic review done in this repo, because v3 was restructured (steps live in
`licsbas/steps/_NN_*.py` with argparse/`main()`, libraries in `licsbas/`), so a blind
diff/copy from the older LiCSBAS2 layout is unreliable on its own.

Commands (run from the repo root, or `python -m licsbas.tools.licsbas2_track ...`):
  status                          Baseline, upstream HEAD, how many commits are new
  updates [--limit N] [--diff N]  List commits since the baseline; per-commit changed
                                  files + likely v3 file (hint)
  show <sha> [--diff N]           One commit: files, v3 hints, optional diff (first N lines)
  mark <sha|head> --note "..."    Record a reviewed commit and set the baseline
  baseline <sha|head> --note "..."  Set the tracked baseline explicitly

State: `licsbas2_state.json` (local working file, gitignored - NOT for pushing).
       The committed, human-readable decision log is `LICSBAS2_UPDATES.md`
       (maintained by the reviewer; the skill `licsbas2-track` describes the routine).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone

DEFAULT_UPSTREAM = "https://github.com/yumorishita/LiCSBAS2.git"
CACHE_ENV = "LICSBAS2_CACHE_DIR"      # default: <repo_root>/_licsbas2_cache
STATE_ENV = "LICSBAS2_STATE_FILE"     # default: <repo_root>/licsbas2_state.json
DEPTH = "150"  # shallow clone / fetch depth (plenty of history + full diffs)


# --------------------------------------------------------------------------- #
# pure helpers (no network) - importable and unit-testable
# --------------------------------------------------------------------------- #
def repo_root_of(module_path):
    """<root>/licsbas/tools/licsbas2_track.py -> <root>."""
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(module_path))))


def map_licsbas2_to_v3(path, v3_root="."):
    """Map a LiCSBAS2 repo path to the LIKELY v3 file(s) it would touch.

    HINT ONLY - the two projects diverged structurally, so always verify by reading
    the code (see the skill `licsbas2-track`). Returns a list of candidate v3
    relative paths, flagged with `(NOT FOUND in v3)` where applicable.
    """
    norm = str(path).replace("\\", "/")
    base = os.path.basename(norm)
    cands = []

    # step: LiCSBAS<NN...>_<name>.py  (NN may be multi-digit or carry letters: 02, 03op, 13, 133)
    m = re.fullmatch(r"LiCSBAS([\da-z]+)_(.+)\.py", base)
    if m:
        hit = _find_ci(os.path.join(v3_root, "licsbas", "steps"), "_{}_{}.py".format(m.group(1), m.group(2)))
        cands.append("licsbas/steps/" + (hit if hit else "_{}_{}.py  (NOT FOUND in v3)".format(m.group(1), m.group(2))))

    # lib: LiCSBAS_lib/LiCSBAS_<x>_lib.py  (also old top-level LiCSBAS_<x>_lib.py)
    m = re.fullmatch(r"LiCSBAS_([a-z]+)_lib\.py", base)
    if m:
        cand = "{}_lib.py".format(m.group(1))
        hit = _find_ci(os.path.join(v3_root, "licsbas"), cand)
        cands.append("licsbas/" + (hit if hit else cand + "  (NOT FOUND in v3)"))

    # bin script: bin/LiCSBAS_<name>.py
    if "bin/" in norm:
        m = re.fullmatch(r"LiCSBAS_(.+)\.py", base)
        if m:
            name = m.group(1)
            if name == "tools":
                cands.append("licsbas/tools_lib.py")
            else:
                hit = _find_ci(os.path.join(v3_root, "licsbas", "scripts"), "_{}.py".format(name))
                cands.append("licsbas/scripts/" + (hit if hit else "_{}.py  (NOT FOUND in v3)".format(name)))
                if "get_geotiff" in name:
                    cands.append("licsbas/steps/_01_get_geotiff.py")

    if base == "LiCSBAS_tools.py":
        cands += ["licsbas/tools_lib.py", "licsbas/io_lib.py", "licsbas/meta.py"]
    if base == "batch_LiCSBAS.sh":
        cands += ["batch_LiCSBAS.sh", "licsbas/batch.py"]

    seen, out = set(), []
    for c in cands:
        if c.split(" (NOT FOUND")[0] in seen:
            continue
        seen.add(c.split(" (NOT FOUND")[0])
        out.append(c)
    return out or ["? (manual check)"]


def _find_ci(dirpath, name):
    """Find `name` in `dirpath`, case-insensitively (v3 files differ in case from LiCSBAS2)."""
    if os.path.isfile(os.path.join(dirpath, name)):
        return name
    try:
        for f in os.listdir(dirpath):
            if f.lower() == name.lower():
                return f
    except OSError:
        pass
    return None


FS = "\x1f"


def parse_log_lines(text):
    """Parse `git log --pretty=format:%H%x1f%ad%x1f%an%x1f%s` lines into dicts."""
    out = []
    for ln in text.splitlines():
        if not ln.strip():
            continue
        parts = ln.split(FS)
        if len(parts) != 4:
            continue
        sha, date, author, subject = parts
        out.append({"sha": sha, "date": date, "author": author, "subject": subject})
    return out


# --------------------------------------------------------------------------- #
# cache / git (network)
# --------------------------------------------------------------------------- #
def _git(args, cwd=None):
    return subprocess.run(["git", "-C", cwd if cwd else os.curdir] + args,
                          check=True, capture_output=True, text=True).stdout.strip()


def ensure_cache(root, upstream=DEFAULT_UPSTREAM):
    cache = os.environ.get(CACHE_ENV, os.path.join(root, "_licsbas2_cache"))
    if not os.path.isdir(os.path.join(cache, ".git")):
        if os.path.exists(cache):
            raise SystemExit(f"cache exists but is not a git repo: {cache} (remove it?)")
        print(f"[licsbas2-track] cloning upstream (shallow, depth {DEPTH}) into {cache} ...")
        subprocess.run(["git", "clone", "--quiet", "--depth", DEPTH, upstream, cache], check=True)
    else:
        print(f"[licsbas2-track] fetching upstream into {cache} ...")
        _git(["fetch", "--quiet", "--depth", DEPTH, "origin"], cwd=cache)
        _git(["reset", "--hard", "--quiet", "origin/HEAD"], cwd=cache)
    return cache


def upstream_head(cache):
    return _git(["rev-parse", "--short=12", "origin/HEAD"], cwd=cache)


def log_commits(cache, since=None, maxn=300):
    rev = f"{since}..origin/HEAD" if since else "origin/HEAD"
    out = _git(["log", f"--max-count={maxn}", rev,
                f"--pretty=format:%H{FS}%ad{FS}%an{FS}%s", "--date=short"], cwd=cache)
    return parse_log_lines(out)


def commit_files(cache, sha):
    out = _git(["show", "--name-only", "--pretty=format:", sha], cwd=cache)
    return [ln.strip() for ln in out.splitlines()
            if ln.strip() and not ln.startswith(("commit", "Author:", "Date:"))]


def show_commit(cache, sha, root=".", maxdiff=0):
    head = _git(["log", "-1", "--pretty=format:%h  %ad (%an)  %s", "--date=short", sha], cwd=cache)
    lines = [head, "", "changed files (LiCSBAS2 -> likely v3 file):"]
    for f in commit_files(cache, sha):
        lines.append(f"  - {f}")
        for hint in map_licsbas2_to_v3(f, root):
            lines.append(f"      -> {hint}")
    if maxdiff > 0:
        files = commit_files(cache, sha)
        diff = _git(["show", "--pretty=format:", "--unified=3"] + files, cwd=cache) if files else ""
        if len(diff.splitlines()) > maxdiff:
            diff = "\n".join(diff.splitlines()[:maxdiff]) + f"\n... (truncated to {maxdiff} lines)"
        lines += ["", "diff (first {} lines):".format(maxdiff), diff]
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# state
# --------------------------------------------------------------------------- #
def state_path(root):
    return os.environ.get(STATE_ENV, os.path.join(root, "licsbas2_state.json"))


def load_state(root):
    p = state_path(root)
    if not os.path.isfile(p):
        return {"baseline": None, "baseline_note": None, "reviewed": []}
    with open(p) as f:
        st = json.load(f)
    st.setdefault("baseline", None)
    st.setdefault("reviewed", [])
    return st


def save_state(root, st):
    st["updated"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    p = state_path(root)
    with open(p, "w") as f:
        json.dump(st, f, indent=1)
        f.write("\n")
    return p


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def main(argv=None):
    root = repo_root_of(__file__)
    ap = argparse.ArgumentParser(
        prog="licsbas2-track", description="Track LiCSBAS2 (upstream) commits for backport into LiCSBAS v3.")
    ap.add_argument("--upstream", default=DEFAULT_UPSTREAM, help="upstream LiCSBAS2 git URL")
    sub = ap.add_subparsers(dest="cmd")

    sub.add_parser("status", help="baseline vs upstream HEAD")

    p = sub.add_parser("updates", help="list commits since the baseline")
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--diff", type=int, default=0, help="also print first N diff lines per commit")
    p.add_argument("--since", help="override the tracked baseline (upstream sha)")

    p = sub.add_parser("show", help="one upstream commit")
    p.add_argument("sha")
    p.add_argument("--diff", type=int, default=60, help="max diff lines (0 = no diff)")

    p = sub.add_parser("mark", help="record a reviewed commit + set the baseline")
    p.add_argument("sha", help="upstream sha, or 'head'")
    p.add_argument("--note", default="", help="decision / note")

    p = sub.add_parser("baseline", help="set the tracked baseline explicitly")
    p.add_argument("sha", help="upstream sha, or 'head'")
    p.add_argument("--note", default="", help="why this becomes the baseline")

    args = ap.parse_args(argv)
    if not args.cmd:
        ap.print_help()
        return 2

    cache = ensure_cache(root, args.upstream)
    head = upstream_head(cache)

    if args.cmd == "status":
        st = load_state(root)
        if st["baseline"]:
            try:
                n = len(log_commits(cache, since=st["baseline"]))
            except subprocess.CalledProcessError:
                n = "?"
        else:
            n = "(baseline not set yet)"
        print(f"upstream HEAD : {head}")
        print(f"baseline      : {st['baseline'] or '(not set yet)'}   {st.get('baseline_note') or ''}")
        print(f"new commits   : {n}")
        print(f"state file    : {state_path(root)}")
        print(f"cache         : {cache}")
        print("decision log  : LICSBAS2_UPDATES.md")
        return 0

    if args.cmd == "updates":
        st = load_state(root)
        baseline = args.since or st["baseline"]
        try:
            rows = log_commits(cache, since=baseline)
        except subprocess.CalledProcessError:
            raise SystemExit(
                f"baseline {baseline!r} is not in the shallow cache (depth {DEPTH}) - "
                f"set it with `baseline <sha>` or increase DEPTH in licsbas/tools/licsbas2_track.py")
        if args.limit:
            rows = rows[:args.limit]
        if not rows:
            print(f"Baseline {str(baseline)[:12]} == upstream HEAD {head}: no new commits.")
            return 0
        print(f"Baseline : {str(baseline)[:12] if baseline else '(none - showing shallow history)'}")
        print(f"Upstream : {head}   ({len(rows)} commit(s) listed, newest first)\n")
        for r in rows:
            print(f"  {r['sha'][:12]}  {r['date']}  {r['subject']}")
            for f in commit_files(cache, r["sha"]):
                hints = map_licsbas2_to_v3(f, root)
                print(f"      - {f}   ->  {'; '.join(hints)}")
            if args.diff:
                print("      " + "-" * 72)
                for ln in show_commit(cache, r["sha"], root=root, maxdiff=args.diff).splitlines()[1:]:
                    print("      " + ln)
                print("      " + "-" * 72)
            print()
        print(f"(state: {state_path(root)}; decision log: LICSBAS2_UPDATES.md)")
        if not baseline:
            print("\nFirst run: choose the boundary between 'already reviewed' and 'new', then record it:")
            print("  python -m licsbas.tools.licsbas2_track baseline <sha> --note '...'")
        return 0

    if args.cmd == "show":
        print(show_commit(cache, args.sha, root=root, maxdiff=args.diff))
        return 0

    if args.cmd in ("mark", "baseline"):
        target = upstream_head(cache) if args.sha == "head" else args.sha
        _git(["cat-file", "-e", f"{target}^{{commit}}"], cwd=cache)  # validate the sha
        subj = _git(["log", "-1", "--pretty=format:%h %ad %s", "--date=short", target], cwd=cache)
        st = load_state(root)
        if args.cmd == "mark":
            now = datetime.now(timezone.utc).isoformat(timespec="seconds")
            for e in st["reviewed"]:
                if e["sha"].startswith(target[:12]):
                    e["note"] = args.note
                    e["marked_at"] = now
                    break
            else:
                st["reviewed"].append({"sha": target, "summary": subj,
                                       "note": args.note, "marked_at": now})
        st["baseline"] = target
        if args.note:
            st["baseline_note"] = args.note
        p = save_state(root, st)
        print(f"baseline set to: {subj}")
        print(f"state written to: {p}")
        print("Reminder: append/refresh the matching decision line in LICSBAS2_UPDATES.md,")
        print("          then commit that file (the state json itself stays local).")
        return 0

    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
