# Benchmark report: radar × combined-video sync and matching

Date: 2026-12-03. Code: `fusion/`. Raw numbers: `metrics.json` (top level) and `fusion_out/*.json`.

**Split (session-level):**
- Dev: 120213, 120644, 120947 (16 captures).
- Held-out: 121921, 122945 (5 captures), never used for tuning.

**Radar source:** the local runs use the Eagle overlay MP4 through `EagleRadarSource`. HDF files are not local; `HdfRadarSource` runs the same code on HPCC.

**No human labels exist.** Every quality number below is either a label-free proxy or a visual spot-check, and is named as such.

## 1. Headline: before → after

| | Before (`infer_kpi_video_hdf.py`) | After, dev | After, held-out (clean run 1) |
|---|---|---|---|
| Split | alphabetical 15/6, sessions leak | session split | session split |
| Radar↔video sync | none (viewer: "clock unverified") | 12/16 captures have a usable offset (75 %) | 4/5 captures (80 %) |
| … from ego motion alone | — | 3/16 (18.75 %) | 3/5 (60 %) |
| Radar↔video match % | not available | 24 / 40 visible-eligible radar objects = **60 %** (pooled) | 5 / 32 = **15.6 %** (pooled) |
| Reference (DGPS) target matched | — | 20 / 21 scored sensor rows | 2 / 8 scored sensor rows |
| Possible ghost / occluded (unmatched eligible radar) | — | 16 | 27 (14 of them in one clip, see §4) |
| Possible radar miss (video track in radar FOV, unmatched) | — | 14 | 6 |
| Abstained sensor rows (never scored) | — | 10 / 31 | 2 / 10 |
| Cabin boxes counted as targets / frame | 1.09 | 0 (cabin pane excluded) | 0 |
| Pane labels | none | LEFT / RIGHT / CABIN / REAR, all 16 | the same, all 5 (no tuning) |

**How to read match %:** match % = matched ÷ *visible-eligible*. Visible-eligible radar objects are the moving radar tracks plus the reference target, kept only when they sit inside an exterior camera's field of view and visual range, inside the synced time window. Per-capture denominators are small (often 1–2), so the pooled number is the honest one.

## 2. Detector shootout (dev only, every 4th frame, 16 captures)

| Variant | ms / frame | VRAM Δ (nvidia-smi) | Recall vs consensus | Precision vs consensus | Flicker | Cabin boxes / frame |
|---|---|---|---|---|---|---|
| yolo26n@640 composite (old baseline) | 39 | 215 MB | 0.149 | 0.824 | 0.94 | 1.09 (counted as targets) |
| yolo26s@1280 composite | 45 | 386 MB | 0.643 | 0.984 | 0.23 | 2.35 (counted as targets) |
| yolo26n@640 pane | 19 | 54 MB | 0.812 | 0.902 | 0.45 | excluded |
| **yolo26s@640 pane (chosen)** | **27** | **102 MB** | **0.810** | **0.960** | **0.37** | excluded |
| yolo11s@640 pane | 26 | 100 MB | 0.842 | 0.920 | 0.16 | excluded |
| yolo26s@960 pane † | 44 | 222 MB | 0.931 | 0.984 | 0.29 | excluded |
| yolo11s@960 pane † | 41 | 222 MB | 0.995 | 0.815 | 0.24 | excluded |
| RF-DETR nano ONNX fp32 pane | 65 | 164 MB | 0.948 | 0.538 | 0.24 | excluded |
| RF-DETR nano ONNX fp16 pane | 74 | 98 MB | 0 (no output) | 0 | — | — |
| RF-DETR base ONNX fp32 pane † | 158 | 416 MB | 0.880 | 0.702 | 0.24 | excluded |
| RF-DETR base ONNX fp16 pane | 159 | 224 MB | 0.204 | 0.467 | 0.41 | excluded |

**Columns and markers:**
- † marks a consensus reference model. Consensus = boxes found by ≥ 2 of the 3 references. It is biased toward those three models, so use it only for relative comparison.
- *Flicker* = the share of kept boxes that never join a confirmed track.
- *VRAM Δ* = peak minus idle for the whole GPU (torch-allocated peak ≤ 245 MB everywhere). Every variant is far under the 3.5 GB budget. No nvcc was used: ONNX Runtime CUDA for RF-DETR, PyTorch for YOLO.

**Findings:**
- **Per-pane crops matter more than model choice.** On the same model, going from the composite to per-pane recall rises from 0.15 to 0.81 and flicker falls from 0.94 to 0.45.
- **RF-DETR (Apache-2.0, NMS-free)** has the highest non-reference recall, but it is 2–6× slower here and lower in precision against this YOLO-heavy consensus. The precision gap is partly the consensus bias.
- **The HF fp16 ONNX exports are broken:** nano gives no output, and base loses 77 % recall. Use fp32, or export it yourself.
- **Choice:** yolo26s@640 per-pane gives the best precision/latency trade-off. It is AGPL-3.0, though. If the licence is a blocker, RF-DETR-nano fp32 ONNX is the drop-in alternative (`RfdetrOnnxBackend`), at about 2.4× latency.

## 3. Sync (Track C)

**Model:** video_t = α·scan + β.

**α (same-span hypothesis):** α = T_video / N_scans, i.e. the video and the Eagle render cover the same wall time.
- Supported on dev: ego start/stop events line up across panes once this α is used.
- This is still a hypothesis. On HPCC, `VehicleInfo/ego_Sec` replaces it with a measured clock.

**Stage 1 (ego motion):**
- Signals: the radar ego speed (ICP on Eagle static returns) and the video ground-band flow, per pane.
- Method: detect start/stop events and take the Gaussian product with the prior β ~ N(0, 0.5²).
- Abstains when the clip is ego-static, has no event, or is ambiguous.

**Stage 2 (moving targets):**
- A frozen per-pane bearing map scores β candidates over ±1.5 s, combined with the same prior.
- Accepted only if evidence ≥ 10, posterior SD ≤ 0.5 s, and SD < 0.8 × prior SD.
- Fully static scenes switch to a time-invariant match. It is labelled as such and never presented as a measured offset.

| | Dev | Held-out |
|---|---|---|
| Stage-1 statuses | 10 abstain_static, 3 abstain_no_event, 3 synced_coarse | 1 abstain_static, 1 abstain_no_event, 2 synced_coarse, 1 synced_fine |
| Sync mode per sensor row | moving_target 15, static-scene 6, ego_motion 4, unresolved 6 | ego_motion 6, moving_target 2, static-scene 2 |
| Typical σ_t | 0.17–0.39 s | 0.12–0.34 s |
| Inter-pane disagreement (stage 1) | up to 0.4 s | 0.09–0.41 s |

**Interpretation:** an inter-pane spread of up to 0.4 s means the panes inside one combined video do not share a perfectly common clock, or the flow event detector is that noisy. This is why stage-1 results are "coarse" and not "fine".

## 4. Matching quality (Track D)

**Visual spot-check (dev, by hand):** each pair renders the matched video box next to the radar-predicted bearing line and the Eagle frame at the synced scan.

| Round | Pairs | Correct | Wrong | Undecided |
|---|---|---|---|---|
| 1 (before REF merge and FOV gate) | 9 | 6 | 2 | 1 |
| 2 (after merge and FOV gate) | 29 | 21 | 5 | 3 |
| 3 (only the pairs changed by the scale term) | 9 | 5 | 3 | 1 |

After round 3, three fixes removed two of the three remaining wrong pairs, each now replaced by SRR:REF ↔ the white target car. One known wrong pair remains: 120947_0002 SRR:65 ↔ P1:1, conf 0.33. The final state was not re-tallied tile by tile.
- **Gate before Hungarian:** a real bug. Out-of-gate pairs used to take part in the assignment, so the reference target could be pushed off its correct box.
- **REF-anchored calibration:** the per-pane bearing map is fitted to the DGPS reference target first.
- **Physical scale term:** the box-scale constant comes from dev-learned calibration, not from a self-referential median.

**Held-out spot-check (4 pairs, evaluation only):**
- Correct: 121921_0001 SRR and MRR REF ↔ the left-pane target car.
- Correct object, different radar ID: 121921_0002 MRR:39 ↔ the white car next to ego (a probable REF duplicate track).
- Doubtful: MRR:42 ↔ a small distant box, conf 0.19.

**Why held-out match % is low (15.6 %), diagnosed but not tuned:**
- **121921_0000 SRR** contributes 14 of the 32 eligible objects.
  - The ego stands still until the last ~1 s, and the cameras show an empty test track.
  - The Eagle view is zoomed out to a 362 m span, which makes the extracted rear "movers" at 30–77 m pixel-quantisation noise or radar clutter.
  - The metric reports them as *possible ghost* (correct behaviour for a ranking tool), but they inflate the denominator.
  - On HPCC, the HDF `f_moving` flag and over-ground velocities remove this failure mode.
- **121921_0000 and 122945_0000 have 0 confirmed video tracks** (no vehicle visible). Their remaining eligible radar objects cannot match by construction.
- **Excluding 121921_0000 SRR:** 5 / 18 = 28 %. This is post-hoc and reported only for diagnosis.

**Post-hoc held-out run 2** (after the dev-driven fixes above; *not independent*): numbers identical to run 1 (5 / 32). The fixes changed no held-out pair.

## 5. Disclosures

1. **Accidental held-out status print:** during development, the first-pass sync status strings for held-out captures were printed once. No parameter was changed in response.
2. **Matcher changed after held-out run 1:** run 1 (`fusion_out/metrics_heldout_run1_clean.json`) is the clean held-out number. Run 2 is post-hoc.
3. **Small denominators:** many per-capture match % values are 100 % or 0 % on 1–2 objects. Rank captures with `rank_score` (match % × √confidence × e^−σ), not raw match %.
4. **REAR label is conditional:** BR shows contraction while the radar says the ego moves forward. That makes BR a rear camera, *if* Eagle "up" = forward. On HPCC, `f_reverse_gear` / `prndl` remove the ambiguity.
5. **Eagle ego-motion is noisy:** it comes from ICP on rendered pixels, and the moving-object threshold is max(1.5 m/s, 3σ). Slow movers below ~2 m/s are invisible to this pipeline locally.
6. **Learned pane calibration** (`fusion_out/pane_calibration.json`) uses dev matches only. Only pane 0 had ≥ 3 unambiguous REF matches; pane 1 inherits its scale constant through same-modality sharing.

## 6. HPCC plan

1. **Point the code at the HDFs:** `KVH_DATA=<dir>`. `discover()` picks up the HDF paths from `manifest.json`, and `stages.radar_clips` prefers `HdfRadarSource` automatically.
2. **Replace the α hypothesis with the measured clock:** α comes from `ego_Sec + ego_FractionalSec`. Keep β estimation as the check: an |β| > 3σ disagreement is a log-quality flag.
3. **Use `f_moving`, `existence_probability ≥ 0.5` and over-ground `vcs_x/yvel`** for eligible objects. This removes the Eagle extraction noise behind most held-out "ghosts".
4. **Use `f_reverse_gear`** to confirm the REAR pane.
5. **When per-camera ("bus") videos are available:** add a `CameraSource` that yields the same `Pane` objects. Everything downstream is pane-based already.
6. **Pseudo-label fine-tuning:** radar-confirmed tracks with confidence > 0.7 can seed an RF-DETR fine-tune on these fisheye panes.

## 7. How to run

```
env -u PYTHONPATH /media/pope/projecteo/venvs/radvid/bin/python fusion/validate.py            # dev (+ learns pane calibration, pass 2)
env -u PYTHONPATH /media/pope/projecteo/venvs/radvid/bin/python fusion/validate.py --heldout  # held-out, uses frozen dev calibration
env -u PYTHONPATH /media/pope/projecteo/venvs/radvid/bin/python fusion/bench_detectors.py     # detector shootout (dev)
env -u PYTHONPATH /media/pope/projecteo/venvs/radvid/bin/python serve_kpi_video_hdf.py        # http://127.0.0.1:8765/fusion.html  (Shift+V = Validate table)
```
