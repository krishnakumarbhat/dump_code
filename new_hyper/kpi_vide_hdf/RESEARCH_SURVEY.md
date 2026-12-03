# Research survey — radar (HDF/Eagle) × multi-pane video × sync & matching

Date: 2026-12-03 · Scope: what to use on a 4 GB RTX 3050 now and on HPCC later.
Licences are flagged because ultralytics YOLO is AGPL-3.0.

## 1. What the data actually is (audit, before any literature)

| Item | Finding | Consequence |
|---|---|---|
| `data_dir/*/` | 21 captures, **3 MP4s each**; the 8 HDFs per capture listed in `manifest.json` live on `/net/8k3/...` and are **not present locally** | Locally, radar = Eagle overlay. HDF path is implemented (`HdfRadarSource`) but only runnable on HPCC |
| Eagle overlay MP4 | 1280², 10 fps, **one frame per radar scan**, burned-in `frame NNNNN span=XXm`; ego-centred BEV, x-forward = up; magenta = detections, orange = tracks, green box + yellow circle = reference target (DGPS target car) | Eagle↔scan is exact (frame n = scan n, OCR agrees on 99–100 % of frames). Not a research problem |
| Eagle zoom | `span` changes per frame (300 → 61 m) — auto-zoom follows the target | Scale must be read per frame. Grid pitch is exactly 10 m at every zoom (66/88/137/209 px at 192/145/93/61 m) → independent scale check |
| Combined video | 1920×1080, 25 fps nominal, 2×2: **TL/TR circular fisheye, BL in-cabin, BR rectilinear rear camera** (contraction while ego drives forward) | Pane cropping, cabin exclusion and orientation must be automatic |
| Sessions | 5 sessions: 120213 (6), 120644 (5), 120947 (5), 121921 (4), 122945 (1) | Old "first 15 / last 6" split leaked sessions. New split holds out **121921 + 122945** |
| Motion | `_0000/_0003/_0004` are ego-stationary in every session; `_0001` = drive-off, `_0002` = stop | Ego-motion sync is impossible on most clips (10 of 16 dev clips are ego-static) → needs a second sync cue |
| HDF schema (from `report.json`) | `VehicleInfo/ego_Sec + ego_FractionalSec` (absolute clock), `f_reverse_gear`, `prndl`, VSE speed/yaw, `AllObjects` with `vcs_x/yposn`, `vcs_x/yvel`, `status`, `existence_probability`, `f_moving`, `unique_id` | On HPCC: real clock (α known), reverse flag (orientation disambiguation), over-ground track velocity (moving filter) |

## 2. Detection (4 GB, no nvcc)

| Model | Venue / year | Licence | Notes for this data |
|---|---|---|---|
| **RF-DETR N/S/M/L** | ICLR 2026 (arXiv 2511.09554) | **Apache-2.0** (XL/2XL: PML-1.0) | DINOv2 backbone, NMS-free; N = 2.3 ms T4 TRT-FP16, 48.4 AP COCO. `pip install rfdetr`; ONNX exports on HF (`onnx-community/rfdetr_{nano,base}-ONNX`, Apache-2.0) run on ONNX Runtime CUDA with **no PyTorch and no nvcc** |
| **DEIMv2** | arXiv 2509.20787 (2025) | repo licence not verified here | DINOv3 + Spatial Tuning Adapter; DEIMv2-S first <10 M-param model > 50 AP. Not benchmarked (no packaged weights reachable over this network) |
| D-FINE | ICLR 2025 | Apache-2.0 | Precursor of DEIM; same deployment story; not benchmarked |
| YOLO11 / YOLO26 | Ultralytics 2024/2026 | **AGPL-3.0** / Enterprise | Fast, pretrained, but licence needs org approval; used here as the baseline and as a candidate |
| Fisheye | FishEye8K (CVPRW 2023, arXiv 2305.17449); unified fisheye pipeline (arXiv 2510.20016) | — | Fisheye-trained weights target overhead traffic cameras, not vehicle-mounted side cameras; not adopted. Native-resolution pane crops gave the larger gain on our panes |

Trackers: **OC-SORT** (MIT, arXiv 2203.14360), **ByteTrack** (MIT per OC-SORT README), Roboflow `trackers` (Apache-2.0). We wrote a small ByteTrack-style two-stage IoU tracker (`detector_tracker.ByteTrackLite`) to avoid AGPL code paths.

## 3. Synchronization

| Work | Relevance |
|---|---|
| Wise, Cheng, Kelly — *Spatiotemporal Calibration of 3D mm-Wavelength Radar-Camera Pairs* (arXiv 2211.01871, T-RO 2023) | Closest prior art: joint extrinsic + time offset from **ego-velocity**, no shared FOV, proves identifiability needs sufficiently exciting motion. Our ego-motion stage is the 2-D, calibration-free analogue; identifiability failure on stationary clips is exactly what they predict |
| Štironja et al. — *Impact of Temporal Delay on Radar-Inertial Odometry* (arXiv 2503.02509, 2025) | Online time-offset in a factor graph (radar–IMU). Supports modelling offset as a Gaussian state |
| arXiv 2502.00661 (2025) | EKF radar–IMU time offset from radar ego-velocity |
| Durmaz & Cevikalp — *Targetless Radar–Camera Calibration via Trajectory Alignment* (Sensors, Dec 2025) | Uses a moving target seen by both sensors → our stage-2 "moving-target sync" |

Gap found: no 2024–2025 paper does **calibration-free** radar–camera time alignment from a rendered radar BEV + multi-pane video. Our two-stage design (ego-motion prior → moving-target refinement, both Gaussian, both abstaining) fills that gap for this tooling problem.

## 4. Association without calibration

| Work | Relevance |
|---|---|
| Cheng & Cao — *Radar-Camera Fused MOT: Online Calibration and Common Feature* (arXiv 2510.20794, 2025) | Online calibration from common features — supports learning the bearing map from co-moving pairs |
| Dong et al., CVPRW 2021; TransCAR (2023) | Learned soft association — needs labels we do not have |
| SAE 2022-01-7097 | Projection + Hungarian (needs calibration), 62.3 % matching on VTTI |

Adopted: bearing-only Mahalanobis cost with timing-inflated variance `σ² = σ_map² + σ_u² + (θ̇ σ_t)²`, an **inverse-range × box-height Gaussian term** (`log h + log r ≈ const` per pane), 1-to-1 Hungarian per pane, χ²(1, 0.99) gate, bounded self-calibration of (ψ, k) per pane, and a per-pane calibration learned only from unambiguous dev matches.

## 5. What we did *not* do and why

* **VLM verification tier (Qwen2.5-VL-3B / SmolVLM2)** — not run: the network could not fetch multi-GB weights reliably (RF-DETR weights needed 30+ min of retries). The pane labels it would verify were already unanimous across the three dev sessions from flow + cabin cues.
* **Fisheye de-warping** — not ablated; pane crops at native resolution were sufficient for the white target car; listed as next step.
* **Fine-tuning** — not attempted: no labels; the pseudo-label route (radar-confirmed tracks) is now possible using `fusion_out/*.json` matches with confidence > 0.7 (visual spot-check on dev, round 2: 21 of 26 decided pairs correct, 3 more undecided).

## Sources
- [RF-DETR (arXiv 2511.09554)](https://arxiv.org/abs/2511.09554v1) · [ICLR 2026 poster](https://iclr.cc/virtual/2026/poster/10007257) · [docs](https://rfdetr.roboflow.com/latest/)
- [DEIMv2 (arXiv 2509.20787)](https://arxiv.org/abs/2509.20787) · [repo](https://github.com/Intellindust-AI-Lab/DEIMv2)
- [FishEye8K (arXiv 2305.17449)](https://arxiv.org/abs/2305.17449v2) · [Unified fisheye pipeline (arXiv 2510.20016)](https://arxiv.org/pdf/2510.20016)
- [OC-SORT repo (MIT)](https://github.com/noahcao/OC_SORT) · [OC-SORT paper](https://arxiv.org/pdf/2203.14360) · [Roboflow tracker comparison](https://trackers.roboflow.com/latest/trackers/comparison/)
- [Wise et al. radar–camera spatiotemporal calibration (arXiv 2211.01871)](https://arxiv.org/abs/2211.01871v1)
- [Temporal delay in radar-inertial odometry (arXiv 2503.02509)](https://arxiv.org/html/2503.02509v1) · [arXiv 2502.00661](https://export.arxiv.org/pdf/2502.00661)
- [Targetless radar–camera calibration via trajectory alignment (Sensors 2025)](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC12737237/)
- [Radar-camera fused MOT with online calibration (arXiv 2510.20794)](https://arxiv.org/html/2510.20794v1)
- [Radar camera fusion via representation learning (CVPRW 2021)](https://openaccess.thecvf.com/content/CVPR2021W/MULA/papers/Dong_Radar_Camera_Fusion_via_Representation_Learning_in_Autonomous_Driving_CVPRW_2021_paper.pdf)
- [SAE 2022-01-7097 camera-radar fusion](https://saemobilus.sae.org/papers/a-concise-camera-radar-fusion-framework-object-detection-data-association-2022-01-7097)
- [onnx-community/rfdetr_nano-ONNX](https://huggingface.co/onnx-community/rfdetr_nano-ONNX)
