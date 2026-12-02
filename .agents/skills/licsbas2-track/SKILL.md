---
name: licsbas2-track
description: Controlled routine to review NEW commits of the SEPARATE upstream project LiCSBAS2 (github.com/yumorishita/LiCSBAS2) and decide which changes to backport into LiCSBAS v3. Use when asked to "check LiCSBAS2 for new updates", "compare with upstream LiCSBAS2", or for periodic update rounds. IMPORTANT: report + recommend FIRST; code changes only after the user approves which commits to incorporate.
---

# LiCSBAS2 (upstream) update round — controlled routine

## Names (never mix these up)
- **LiCSBAS** = THIS repo (`comet-licsar/LiCSBAS`, branch `towards-v3`), the one we maintain → v3.
- **LiCSBAS2** = the **separate upstream** project (`yumorishita/LiCSBAS2`), developed on the OLD layout.
- Do not abbreviate either in a way that could confuse them. No "lish/lishes"-style names either.

## Why no blind diffs
v3 was restructured: steps live in `licsbas/steps/_NN_<name>.py` (argparse in `main(argv)`, in-process
importable, no module-level `sys.exit`), libraries in `licsbas/` (`io_lib`, `tools_lib`, `meta`, `plot_lib`,
`inv_lib`), scripts in `licsbas/scripts/`, batch in `batch_LiCSBAS.sh` **and** `licsbas/batch.py` (BOTH must
stay in sync). LiCSBAS2 still uses the old flat layout (`bin/LiCSBAS*_*.py`, `LiCSBAS_lib/`, getopt style in
parts). So every candidate is judged by **intent + whether the same gap exists in v3**, ported by hand in
v3 style — never by copying files.

## Tooling
From `~/PycharmProjects/LiCSBAS`:
```
./track_licsbas2.sh status                          # baseline vs upstream HEAD, # new
./track_licsbas2.sh updates [--limit N] [--diff N]  # new commits + changed files + v3 hints
./track_licsbas2.sh show <sha> [--diff N]           # one commit in detail
./track_licsbas2.sh mark <sha|head> --note "..."    # record a review decision, move the baseline
./track_licsbas2.sh baseline <sha|head> --note "..."# set the boundary manually
```
Local-only artifacts (gitignored, NOT pushed): `_licsbas2_cache/` (shallow clone), `licsbas2_state.json`.
Committed artifact: **`LICSBAS2_UPDATES.md`** — the decision log; one row per reviewed commit.

## A round (protocol - follow exactly)
1. **Update the cache & list**: `./track_licsbas2.sh status` then `updates`.
   If the list is empty → write "no new LiCSBAS2 commits since <baseline>" and stop.
2. **Per new commit, in oldest→newest order**:
   a. `show <sha>` — read WHAT it does (message + changed files; `--diff 120` if needed).
   b. **Verify against v3**: does v3 have the same gap? Grep/read the mapped v3 file.
      (v3 code sometimes already cites the upstream sha in comments, e.g. `## (51f09b6 #173)` — that
      means a previous round already ported it: mark `already-in-v3` with that evidence.)
   c. Classify: `already-in-v3` | worth it (recommend adopt, say effort) | not useful (recommend skip,
      say why) | tests-only (usually skip — v3 has its own suite).
3. **REPORT before touching any code** (this is a hard rule):
   present a table — commit | what it does | v3 status (evidence, file:line) | recommendation —
   and ask which ones to incorporate. Do NOT start coding until the user picks.
   ("Leave the user control" — incorporating a single commit = user said yes to that commit.)
4. **Incorporate the approved ones** in v3 style:
   - edit `licsbas/steps/_NN_*.py` (or the mapped v3 file), keep `main(argv)` importable, argparse;
   - mirror chain-level changes in **both** `batch_LiCSBAS.sh` and `licsbas/batch.py`;
   - `bin/LiCSBAS*.py` wrapper `main` keeps working (it just delegates);
   - add/extend `tests/test_*.py` (insar env: `~/micromamba/envs/insar/bin/python -m pytest tests/ -q`);
   - cite the upstream commit like: `## ported from LiCSBAS2 <sha> (#PR)`;
   - CHANGELOG.md + TODONEXT.md entries.
5. **Record**: for each reviewed commit, set the `LICSBAS2_UPDATES.md` row to
   `incorporated` (add the v3 commit sha) / `skipped` (reason) / keep `pending` if undecided;
   run `./track_licsbas2.sh mark <newest-sha-reviewed> --note "round N: <summary>"`;
   commit code + `LICSBAS2_UPDATES.md` (state json stays local) and push.
6. If the user wants, re-check later with `status`/`updates` — the baseline makes new work obvious.

## Pitfalls seen before
- `mark`/`baseline` validate shas in the shallow cache (depth 150) — older shas may not be present.
- The tracker's v3 path hints are case-insensitive and best-effort (e.g. `LiCSBAS03op_GACOS.py`
  → `licsbas/steps/_03op_gacos.py`); always confirm the real file.
- `tests/` commits in LiCSBAS2 target the old layout — do not port them as-is; they are reference only.
- If a LiCSBAS2 fix assumes a v2-era behaviour (getopt style, file formats), port the INTENT, not the code.
