# Unverified claims — quarantine record

Status: **quarantined 2026-11-14** on branch `fable/aprism-verified-fixes`.
Authority: `APTIV_RADAR_VERIFICATION.md` §3 and §5.1.
Scope: paper, deck, portfolio and figure-generator sources only. Firmware C
files, `aprism_host_tests/`, `.env` and credentials were not touched.

Line numbers below refer to the **pre-quarantine revision** (`f35464ec`) so
they match the text quoted in the verification report. Three sources have a
byte-identical copy under `newv2/New folder (2)/`; every edit listed here was
applied to both copies.

## 1. The "155 Fleet Scans" figure

**Old behaviour (removed).** `newv2/aprism_figs/gen_plots_pptx_2.py:16-55`
drew a two-panel figure whose suptitle was:

> `Real Vehicle Log Verification — 155 Fleet Scans (71,779 Detections)`
> `A-PRISM: Verified Module-Level Benchmarks & Production Integration Flags Active`

The data were not measured:

| Old line | Call | Problem |
|---|---|---|
| 18 | `assoc_delta = np.random.normal(-2.2, 4.5, 155)` | unseeded random |
| 34 | `np.random.poisson(67, 155) + np.random.randint(30, 130, 155)` | unseeded random |
| 36 | `np.linspace(0, 10130, 155) + np.random.normal(0, 80, 155).cumsum()` | forced end-point, random path |
| 45 | `'10,130 ghosts\n151 / 155 scans'` | asserted annotation |
| 55 | figure suptitle | presented as real-log verification |

**New behaviour.** `gen_plots_pptx_2.py` now generates only an explicit
placeholder at the same output path. The image reads:

> **UNVERIFIED**
> synthetic illustration, not fleet data
> The retired "Real Vehicle Log Verification - 155 Fleet Scans" chart was
> drawn with unseeded numpy.random. No measured fleet series exists.
> See APTIV_RADAR_VERIFICATION.md section 3

The tracked artifact `newv2/aprism_figs/plot_fleet_replay.png` was regenerated
as that placeholder (2760 × 1200). The output path can be overridden with
`APRISM_FLEET_FIG_OUT`; the default Windows path is unchanged.

**Deck references updated.** `newv2/build_pptx_redesign.py` slide 4 (and its
duplicate) previously titled the slide "155 Real Fleet Scans — ... Ready for
IEEE & Patent Submission" and labelled the plot "FLEET REPLAY". It now says
"Line Counts Only — Headline Metrics UNVERIFIED — Not Submission-Ready" and
"FLEET PLOT — UNVERIFIED / Synthetic illustration, not fleet data". The
`plot_fleet_replay.png` path is retained so the placeholder is what appears
after regeneration.

**Residual binary artifacts.** The committed/prebuilt `APRISM_Executive_Demo.pptx`,
`Paper1_*.pdf`, `Paper2_*.pdf` and the two portfolio PDFs are outputs, not
generators. They still contain the old slide text and claims until rebuilt and
must not be circulated as verification. They were not deleted.

## 2. Flagged headline numbers

Legend: **replaced** = claim removed and replaced with honest wording;
**marked** = number kept but explicitly marked UNVERIFIED; **retained** =
line count kept with an explicit no-ground-truth caveat.

| # | file:line (canonical source) | Original text (excerpt) | Token(s) | Action |
|---|---|---|---|---|
| 1 | `newv2/generate_arxiv_paper1.py:95` | "achieving boresight convergence within 46 frames (less than 2.3 seconds) from a cold start" | 46 frames | replaced: targets 46 frames in simulation; gain not passed to the vendor library; lock not demonstrated [UNVERIFIED — see APTIV_RADAR_VERIFICATION.md §3] |
| 2 | `newv2/generate_arxiv_paper1.py:158` | "providing an initial seed that eliminates the first 46 frames of adaptation entirely" | 46 frames | replaced: "intended to skip ... model target"; marked UNVERIFIED |
| 3 | `newv2/generate_arxiv_paper1.py:204` | "(2) active dual-horizon gain schedules producing 46-frame lock detection" | 46-frame | replaced: "46-frame lock is a model target, not a measured firmware result"; marked UNVERIFIED |
| 4 | `newv2/generate_arxiv_paper2.py:53` | "achieving 99.6% recall" | 99.6 | replaced: "reported ... simulation claim with no traceable measurement"; marked UNVERIFIED |
| 5 | `newv2/generate_arxiv_paper2.py:54` | "Evaluated on 155 real vehicle fleet scans (71,779 detections), the framework reduces ... by 67.0% (1.969 m → 0.651 m)" | 155 fleet, 1.969, 0.651 | replaced: "On a 155-scan replay ... the generator reports ..."; marked UNVERIFIED |
| 6 | `newv2/generate_arxiv_paper2.py:74` | "raises the association precision from 88.0% ... to 99.6%" | 99.6 | replaced: "is reported to raise ... in simulation; the claim is untraceable"; marked UNVERIFIED |
| 7 | `newv2/generate_arxiv_paper2.py:93` | "evaluated on 155 consecutive fleet scans ... 9,478 ... 9,131 ... 151 of 155 scans" | 155 (fleet claim) | retained as counts; caveat added: raw CSVs absent, no ground truth, cannot establish false-association or tracking accuracy; marked UNVERIFIED |
| 8 | `newv2/generate_arxiv_paper2.py:94` | "The parent position RMSE dropped from 1.969 m ... to 0.651 m, confirming the 67.0% improvement" | 1.969, 0.651 | replaced: "generator reports ... a 67.0% claim that is not traceable"; marked UNVERIFIED |
| 9 | `newv2/generate_arxiv_paper2.py:98` | "achieves 99.6% cut-in recall ... verified on 155 real vehicle scans" | 99.6, 155 | replaced: "reported to achieve ... in simulation"; "not been verified on real vehicle scans"; marked UNVERIFIED |
| 10 | `newv2/generate_arxiv_paper2.py:127` | "fleet verification results are included" | 155-scan claim | replaced: counts reported, headline metrics UNVERIFIED |
| 11 | `newv2/generate_arxiv_paper2.py:138` | "This is confirmed empirically: the parent position RMSE drops from 1.969 m to 0.651 m" | 1.969, 0.651 | replaced: "This is asserted, not confirmed"; no archived source; marked UNVERIFIED |
| 12 | `newv2/generate_arxiv_paper2.py:140` | "(4) real-vehicle replay verification on 155 consecutive fleet scans" | 155 | replaced: "a 155-scan replay whose counts survive only as plot traces"; marked UNVERIFIED |
| 13 | `newv2/build_pptx_redesign.py:200` | "Exponential decay pulls gain from 0.05 → 0.0025 in 46 frames" | 46 frames | marked: "model schedule; lock unverified" |
| 14 | `newv2/build_pptx_redesign.py:208` | "EMPIRICAL RESULT — BORESIGHT LOCK" | framing of 46-frame claim | replaced: "MODEL PREDICTION — BORESIGHT LOCK (UNVERIFIED §3)" |
| 15 | `newv2/build_pptx_redesign.py:218` | "LOCK FRAME 46 \| 2.3 s / BASELINE: 400 frames (20 min) → 360k frames saved" | 46, 400, 360k | replaced: "MODEL: LOCK FRAME 46 \| 2.3 s / NOT MEASURED"; gain not passed to DABB library |
| 16 | `newv2/build_pptx_redesign.py:224` | "locks sensor boresight in 46 frames (<2.3 s) ... completely eliminating the 30-log cluster warm-up barrier" | 46 frames | replaced: "A 46-frame lock is NOT demonstrated in firmware"; marked UNVERIFIED |
| 17 | `newv2/build_pptx_redesign.py:270` | "Position RMSE: 1.969 m → 0.651 m (–67%)" | 1.969, 0.651 | replaced: "Position RMSE: not measured"; marked UNVERIFIED |
| 18 | `newv2/build_pptx_redesign.py:283` | "Cut-in recall: 88.0% (IMM) vs 99.6% (adaptive)" | 99.6 | replaced: "not measured (... claims are UNVERIFIED)" |
| 19 | `newv2/build_pptx_redesign.py:297` | "Cut-in recall 86.3% → 99.6%" | 86.3, 99.6 | replaced: "not measured on firmware ... no fleet KPI"; marked UNVERIFIED |
| 20 | `newv2/build_pptx_redesign.py:311` | "cuts position error by 67%, while adaptive gating raises cut-in recall to 99.6%" | 99.6, 67 | replaced: claims are UNVERIFIED |
| 21 | `newv2/build_pptx_redesign.py:327` | "155 Real Fleet Scans — Production Integration Flags Active — Ready for IEEE & Patent Submission" | 155 Fleet | replaced: "Line Counts Only — Headline Metrics UNVERIFIED — Not Submission-Ready" |
| 22 | `newv2/build_pptx_redesign.py:333` | "PRODUCTION INTEGRATION · 155 SCANS · 71,779 DETECTIONS" | 155 | marked: "REPLAY COUNTS (UNAUDITED) ... UNVERIFIED §3" |
| 23 | `newv2/build_pptx_redesign.py:339-341` | "Ghost Assimilation 10,130 (151/155)"; "Associations (155 scans) 9,478 / 9,131"; "Velocity Shift 0.910 / 3.743" | 155, associated counts | retained counts under "UNAUDITED"; velocity row replaced with "UNVERIFIED §3" |
| 24 | `newv2/build_pptx_redesign.py:342` | "Position RMSE \| 1.969 m \| 0.651 m \| –67.0%" | 1.969, 0.651 | replaced with "not measured" / "UNVERIFIED §3" |
| 25 | `newv2/build_pptx_redesign.py:386` | "verified on 155 real fleet scans ... ready for two IEEE and Patent submissions" | 155 | replaced: counts unaudited, metrics UNVERIFIED, "Not submission-ready" |
| 26 | `newv2/aprism_figs/gen_plots_pptx.py:29` | legend `Dual-Horizon K_DA(N) (46 frames)` | 46 frames | marked: "model, 46 frames (UNVERIFIED)" |
| 27 | `newv2/aprism_figs/gen_plots_pptx.py:31` | `Lock at Frame 46 / 2.3 s` | 46 | marked: "MODEL lock at frame 46 / 2.3 s (UNVERIFIED)" |
| 28 | `newv2/aprism_figs/gen_plots_pptx.py:36` | title "Cold-Start Calibration Barrier Eliminated" | framing | replaced: "MODEL PREDICTION — NOT A FIRMWARE MEASUREMENT" + footnote |
| 29 | `newv2/aprism_figs/gen_plots_pptx.py:43` | annotation `Lock\nFrame 46` | 46 | replaced: `MODEL\nFrame 46` |
| 30 | `newv2/New folder (2)/one.md:3431` | "Real fleet log replay - **measured, not projected**" | framing | replaced: "counts - internally consistent; headline metrics UNVERIFIED" |
| 31 | `newv2/New folder (2)/one.md:3432` | "rather than transcribed, so they are the actual replay output" | framing | replaced: raw CSVs/ground truth absent; derived metrics UNVERIFIED |
| 32 | `newv2/New folder (2)/one.md:3446` | "Track vx refinement \| 0.910 m/s mean, 3.743 m/s max" | 0.910, 3.743 (associated) | marked UNVERIFIED |
| 33 | `newv2/New folder (2)/one.md:3447` | "Parent position RMSE \| 1.969 m -> 0.651 m (**-67.0%**)" | 1.969, 0.651 | marked UNVERIFIED |
| 34 | `newv2/New folder (2)/one.md:3448` | "Cut-in recall (fixed gate gamma0=9.21) \| 86.3%" | 86.3 | marked UNVERIFIED |
| 35 | `newv2/New folder (2)/one.md:3449` | "Cut-in recall (adaptive gate) \| **99.6%** (maneuver RMSE -25.1%)" | 99.6 | marked UNVERIFIED |
| 36 | `newv2/New folder (2)/one.md:3450` | "Spray RMSE \| 0.911 m -> 0.315 m (**-65.4%**)" | 0.315 | marked UNVERIFIED |
| 37 | `newv2/New folder (2)/one.md:3459` | "Superseded by dual-horizon gain (46 frames)" | 46 frames | marked: "model target 46 frames, UNVERIFIED" |
| 38 | `newv2/New folder (2)/one.md:3531` | "Alignment convergence is 46 frames by construction" | 46 frames | replaced: "model target only — wrapper does not pass the gain to the DABB library"; marked UNVERIFIED |

**Count:** 38 canonical source locations documented above (rows 1-38); all 38
were changed or annotated. Including the byte-identical paper/deck copies, 63
source locations were edited. The list covers every exact occurrence of
`1.969`, `0.651`, `99.6`, `86.3`, `0.315`, `46 frames`, `46-frame` and
`155 Fleet` in the editable paper/deck/figure/markdown sources, plus the
associated `Frame 46`, `155 scans` and `0.910 / 3.743` claims.

## 3. Honest replacement wording

Use these sentences instead of the removed claims:

- **Alignment:** "The dual-horizon gain schedule is implemented and unit-tested
  on a PC. The gain is not passed to the vendor DABB alignment library, so the
  modelled 46-frame lock time has not been demonstrated on firmware."
- **Replay:** "A 155-scan replay produced 9,478 baseline associations and 9,131
  A-PRISM associations, with 10,130 ghost marks over 151 scans. These are line
  counts from one log set; the raw CSVs and ground truth are not archived, so
  they do not establish a reduction in false associations or an accuracy gain."
- **Tracking accuracy:** "Parent-position RMSE, cut-in recall and spray RMSE
  values in earlier drafts (1.969 → 0.651 m, 86.3 → 99.6%, 0.911 → 0.315 m)
  have no traceable source and are withdrawn."
- **Figure:** use the placeholder, or regenerate from archived raw logs with a
  fixed seed and state the data source in the caption. Do not reuse the old
  synthetic series.

## 4. Deliberately not changed

| Location | Why |
|---|---|
| `newv2/New folder (2)/one.md:1601` and `:1670` | Text inside verbatim `APRISM_Gen8_Full.patch` excerpts. Editing it would corrupt the patch and it is a source-code comment, not a paper claim. |
| `newv2/New folder (2)/APRISM_Gen8_Full.patch` | Same reason: patch must apply byte-for-byte. |
| `research/Core_Radar_Gen8_iND13400/CHANGES.md` | Honest engineering notes; several already state that the 46-frame recursion lives in the external DABB library and is not wired. |
| `research/Core_Radar_Gen8_iND13400/APRISM_GEN8_WORKORDER.md` | Acceptance criterion ("46-frame lock on replay"), not a result claim. |
| `empirical_research_harness/results/RESULTS.md`, `benchmarks/*` | Explicitly labelled synthetic/simulation outputs, including their own oracle caveats. Not paper claims. |
| `empirical_research_harness/benchmarks/hdf_track_out/*` | Values computed from HDF inputs; unrelated to the untraceable paper numbers. |
| Prebuilt `.pptx` / `.pdf` files | Binary outputs, not generators. Rebuild after the source fixes or withhold. |

## 5. Update 2026-11-14 (second pass)

- Old rendered decks, paper PDFs, portfolio PDFs and the claim-bearing figures were moved to
  `newv2/_withdrawn_unverified/` (kept as a record, not for presentation).
- Replacement material is in `newv2/verified/`: four figures and a six-slide deck generated
  from `aprism_host_tests/stream_e2e_metrics.json`. Every number is synthetic host-harness
  output and is labelled so on the slide.
- Three code defects found while building the harness, all fixed on this branch:
  1. `emb_tracker_wrapper.cpp`: commit 241fd707 had replaced the partner sensor's measured
     mid-dwell timestamp with `core_info.time_us`. The original logic is restored.
  2. `sil_wrapper.cpp`: the hard-coded fallback alignment seed (-1.145, -0.018) was still
     present. It is removed; no valid header now means no seed.
  3. `aprism_ot_hooks.h`: the header did not compile (`Aprism_Confirm_Store` used before its
     declaration), and `Aprism_Rank1_Residual` omitted the `n.s` term, so the ghost/source pair
     test rejected true pairs for any source off the ego centreline. `Aprism_Mirror_Residual`
     is the corrected test and the call site uses it.
- Still unverified: everything on firmware. `appl_cfar_ifc.c` (occupancy mask read and
  reference-cell exclusion) and the tracker call-site change were edited without an Xtensa or
  Bazel build. The HTML demo pages in `newv2/` were not regenerated.
