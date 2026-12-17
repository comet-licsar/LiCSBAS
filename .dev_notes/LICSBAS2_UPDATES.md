# LiCSBAS2 (upstream) update tracking — decision log

> **Projects (mind the names!)**
> - **LiCSBAS** = *this* repo (`comet-licsar/LiCSBAS`, branch `towards-v3`) — the one we maintain (→ v3).
> - **LiCSBAS2** = the *separate upstream* project (`yumorishita/LiCSBAS2`) — developed on the **old** layout.
>
> Because v3 was structurally reorganised (steps in `licsbas/steps/_NN_*.py` with argparse +
> `main()`, libraries in `licsbas/`, two maintained batch mechanisms), LiCSBAS2 changes are
> **always reviewed semantically** — a blind diff/copy from the old layout is unreliable.
> See the skill `licsbas2-track` (.agents/skills/licsbas2-track/SKILL.md) for the routine.

## Tooling
- Tracker (read-only, no auto-merge): `./track_licsbas2.sh status | updates | show <sha> | mark <sha|head> --note "..." | baseline <sha> --note "..."`
- Local state (gitignored, not pushed): `licsbas2_state.json` — baseline + review marks.
- Local cache: `_licsbas2_cache/` (shallow clone of LiCSBAS2).
- **This file (`LICSBAS2_UPDATES.md`) is the committed decision log.** Every reviewed commit
  lands as one row. Decisions: `already-in-v3` | `incorporated` | `pending` | `skipped`.

## Round 1 — 2026-12-21 (first tracked round, LiCSBAS2 up to `f0bbc8b`)

| LiCSBAS2 commit | date | change (topic) | decision | note (evidence in v3) |
|---|---|---|---|---|
| `2627e50` (#169) | 2026-09-08 | step 02: fix "invalid value encountered in cast" when writing uint8 cc | **already-in-v3** | `_02_ml_prep.py` L686: explicit clip to 0–255 before the uint8 cast |
| `eb2a1f8` (#171) | 2026-09-29 | end-to-end tests of steps 11–16 (synthetic data) | **skipped** | test-only; v3 has its own suite (`tests/`) |
| `fe09588` (#175) | 2026-10-02 | end-to-end tests of steps 02/04/05 (synthetic data) | **skipped** | test-only; v3 has its own suite (`tests/`) |
| `51f09b6` (#173/#176) | 2026-10-03 | step 02: `--freq` was always overwritten by metadata.txt read | **already-in-v3** | `_02_ml_prep.py` L140: `radar_freq = None ## --freq > radar_freq in metadata.txt > default (51f09b6 #173)` |
| `98cd3a8` (#174/#177) | 2026-10-03 | step 02: `EQA.dem_par` corner off when multilooking | **already-in-v3** | `_02_ml_prep.py` L439–508: half-ML-pixel corner shift (comments cite `LiCSBAS2 98cd3a8 #174`) |
| `fcd0b6d` (#178/#179) | 2026-10-06 | step 03op-GACOS: resampling grid shrunk by one pixel | **already-in-v3** | `_03op_gacos.py` L267–272: dem_par corner treated as grid registration and expanded |
| `be6a95f` (#180) | 2026-10-06 | steps 14/15: make `vstd` optional + **off by default** | **pending** | GAP: v3 step 14 always computes vstd (`dovstd` only skipped if the file exists). Recommend: adopt (bootstrap is heavy; step 15 default threshold must follow). Decision: **__TO DECIDE__** |
| `ab3f6e5` (#119/#182) | 2026-10-08 | step 12: add `--keep_ifg_list` (keep listed ifgs even if flagged as bad) | **pending** | GAP: v3 step 12 only has `--rm_ifg_list`. Recommend: adopt (small, complementary to what we have). Decision: **__TO DECIDE__** |
| `f0bd592` (#184) | 2026-10-30 | step 16: LP-in-time = linear LSQ fit over a fixed number of epochs (`--n_lsq_t`, default 9); `-y` switches back to the gaussian | **pending** | GAP: v3 step 16 still uses the gaussian time filter (uneven for irregular sampling, biased at edges). Recommend: adopt (medium effort; touches `_16_filt_ts.py`, `plot_ts` legend, both batch files, `cum_filt.h5` keys). Decision: **__TO DECIDE__** |
| `caf29de` (#185) | 2026-10-30 | step 16: reference the TS to the stable ref with the **unfiltered** cum | **pending** | GAP (real bug in v3): `_16_filt_ts.py` L844 subtracts the *filtered* ref value — the correct line is only present commented out. Recommend: adopt (small, clear correctness fix). Decision: **__TO DECIDE__** |
| `f0bbc8b` (#186) | 2026-11-26 | tools_lib: retry network requests; write downloads **atomically** | **pending** | PARTIAL: v3 `download_data` already retries + size-checks, but writes straight to the target file (no tmp+rename) → a partial file can be treated as complete on a later run. Recommend: adopt the atomic-write part (small robustness fix in `licsbas/tools_lib.py`). Decision: **__TO DECIDE__** |

**Summary of round 1 — recommendations (await user decision):**
- Adopt (small, clear wins): `caf29de` (#185 unfiltered-cum ref) · `ab3f6e5` (#182 `--keep_ifg_list`) · `f0bbc8b` (#186 atomic download).
- Adopt (behavior change, needs a joint step-14 + step-15 + batch adjustment): `be6a95f` (#180 vstd off by default).
- Consider (larger, step-16 redesign): `f0bd592` (#184 LSQ time filter).
- Nothing else to do in this round (the rest is already in v3 or test-only).

After each decision: update the row (`decision` → `incorporated`/`skipped`, fill `note` with the
v3 commit sha), then `./track_licsbas2.sh mark <sha> --note "..."` and commit **both** this file and the code.

## Historical (before tracking started)
- v3 was kept in sync with LiCSBAS2 as of the previous manual reviews (see skill section
  "LiCSBAS2 backports" in `.agents/skills/licsbas/SKILL.md` and `CHANGELOG.md` — e.g. the
  steps 02/03/05/02to05 work, `--sbovl`, `02op_phasebias`). Exact commit boundary not
  recorded then — that's why this log now exists.
