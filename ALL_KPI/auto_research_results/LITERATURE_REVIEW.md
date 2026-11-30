# Phase 1 literature and license review

Verified against publisher/index records, arXiv abstracts and upstream model cards. Counts below are OpenAlex observations, not Semantic Scholar counts. The web-search integration returned HTTP 402; targeted OpenAlex searches and direct primary-source retrieval worked. No SOTA or novelty claim is made.

| Problem | Source | Implication for the trial |
|---|---|---|
| Candidate fusion | [Lin et al., RCBEVDet, CVPR 2024, arXiv:2403.16440](https://arxiv.org/abs/2403.16440) | Trainable BEV fusion is a reference point, not a prerequisite for an auditable validator with sparse labels. |
| Calibration | [RC-AutoCalib, CVPR 2025, DOI:10.1109/CVPR52734.2025.00628](https://doi.org/10.1109/CVPR52734.2025.00628) (17 OpenAlex citations); [Cheng & Cao, IEEE T-ITS, DOI:10.1109/TITS.2025.3624716, arXiv:2510.20794](https://arxiv.org/abs/2510.20794); [Targetless Radar–Camera Calibration via Trajectory Alignment, Sensors 2025](https://doi.org/10.3390/s25247574) | Compare supplied extrinsics against trajectory-based calibration. Require held-out sessions, enough motion diversity, and explicit abstention on degenerate geometry. |
| Pane orientation | [Estimating optical flow: A comprehensive review of the state of the art, CVIU 2024](https://doi.org/10.1016/j.cviu.2024.104160) (128 OpenAlex citations); [Flow-Anything, IEEE TPAMI, DOI:10.1109/TPAMI.2025.3576851](https://doi.org/10.1109/TPAMI.2025.3576851) | Compare sparse flow on static background with stronger flow, OCR and VLM. Verify signed flow with coordinate/mirroring convention; discard turning, reversing and stationary segments unless modeled. |
| Track association | [ByteTrack, ECCV 2022](https://arxiv.org/abs/2110.06864); [OC-SORT, CVPR 2023](https://arxiv.org/abs/2203.14360) | Older implementation baselines. Compare framewise gates vs. track-level agreement with unmatched outcomes. Deduplicate seam crossings before counting events. |
| Sampling | [LongVU, arXiv:2410.17434](https://arxiv.org/abs/2410.17434); [EventSTU, arXiv:2511.18920](https://arxiv.org/abs/2511.18920) | Measure full sweep vs. fixed-rate vs. event-triggered sampling; report event recall and wall time, not just model FPS. |
| HPC caching | [Benchmarking the Open Science Data Federation services to develop XRootD best practices, EPJ Web Conf. 2025](https://doi.org/10.1051/epjconf/202533701256) | Separate metadata, cold transfer and warm cache runs. Do not extrapolate node-local gains from published storage benchmarks. |
| Concurrency, HTTP | [SQLite WAL](https://sqlite.org/wal.html), [Gunicorn settings](https://docs.gunicorn.org/en/stable/settings.html), [RFC 9110 §14](https://www.rfc-editor.org/rfc/rfc9110.html#section-14) | WAL requires same-host filesystem semantics; `gthread` does not make blocking handler work disappear. Preserve valid `206`, `416`, validators, and private media-cache semantics. |

## Candidates and deployment checks

| Candidate | Verified upstream license/scope |
|---|---|
| [RF-DETR](https://github.com/roboflow/rf-detr) ([arXiv:2511.09554](https://arxiv.org/abs/2511.09554)), [D-FINE](https://github.com/Peterande/D-FINE) ([arXiv:2410.13842](https://arxiv.org/abs/2410.13842)), [RTMDet](https://arxiv.org/abs/2212.07784) via [MMDetection](https://github.com/open-mmlab/mmdetection), [OpenCV](https://github.com/opencv/opencv) | Apache-2.0 repositories; verify each downloaded checkpoint and its dataset/use terms separately. |
| [Ultralytics YOLO26](https://docs.ultralytics.com/models/yolo26/) and YOLO11 | [AGPL-3.0 repository](https://github.com/ultralytics/ultralytics); enterprise deployment needs a license review before adoption. |
| [Qwen3-VL-2B-Instruct](https://huggingface.co/Qwen/Qwen3-VL-2B-Instruct) ([arXiv:2511.21631](https://arxiv.org/abs/2511.21631)), [SmolVLM2-2.2B-Instruct](https://huggingface.co/HuggingFaceTB/SmolVLM2-2.2B-Instruct), [ViT-GPT2 ONNX](https://huggingface.co/Xenova/vit-gpt2-image-captioning) | Model cards declare Apache-2.0. Use captioning only for descriptions or review assistance; not ground truth. |
| [Qwen2.5-VL-3B-Instruct](https://huggingface.co/Qwen/Qwen2.5-VL-3B-Instruct) ([arXiv:2502.13923](https://arxiv.org/abs/2502.13923)) | This exact 3B checkpoint declares **Qwen Research**, not Apache-2.0. Exclude from enterprise selection unless cleared. |

File pairing is a data-contract problem: compare exact capture/session keys, then schema-verified aliases; measure erroneous pairing, coverage and unresolved duplicates. No generic perceptual matcher can establish the provenance of two DGPS variants.

## Run 3 public prior-art check

An independent public-only search returned [Full-Velocity Radar Returns by Radar-Camera Fusion](https://arxiv.org/abs/2108.10637) and [CramNet: Camera-Radar Fusion with Ray-Constrained Cross-Attention for Robust 3D Object Detection](https://arxiv.org/abs/2210.09267); both arXiv titles and links were checked. They show radar–camera correspondence and geometric fusion are existing research, not a novelty claim for this work. Google Scholar, Papers with Code and OpenReview were not comprehensively searched; search/rate limits prevented a complete prior-art review. No checkpoints were selected or downloaded.

## Run 4 literature limitations

This iteration tests a standard HTTP systems baseline rather than proposing a new research method. A public-only prior-art worker reported that its web searches returned HTTP 402; another public literature worker was unavailable due to capacity. No comprehensive arXiv, Semantic Scholar, Google Scholar, Papers with Code or OpenReview search was completed, and no novelty or SOTA claim is made. [RFC 9110 §14.2](https://www.rfc-editor.org/rfc/rfc9110.html#section-14.2) remains the relevant Range semantics reference; the separately recorded conditional defects were not fixed by this benchmark.

## Run 5 public source check

[Long et al., Radar-Camera Pixel Depth Association for Depth Completion, CVPR 2021](https://arxiv.org/abs/2106.02778) learns radar-return-to-pixel association for depth completion; its public arXiv abstract was checked directly. It does not validate our deployment or establish a novelty gap. A public-only worker reported search quota/access failures for Semantic Scholar, Google Scholar, OpenReview and Papers with Code; its remaining suggestions were not independently verified. No complete novelty search or model selection was performed. For the systems counterexample, [RFC 9110 §§13–14](https://www.rfc-editor.org/rfc/rfc9110.html#section-13) supplies protocol expectations. Context7 returned documentation for Werkzeug 3.1.8 rather than installed 3.1.3; the evidence is the executed local probe, not an inference about other versions.

## Run 6 public source check

[Long et al., Full-Velocity Radar Returns by Radar-Camera Fusion, ICCV 2021](https://arxiv.org/abs/2108.10637) estimates radar-camera correspondences and uses camera optical flow for full-velocity radar estimates; its public abstract was verified independently. This is prior art, not proof of a novelty gap or local performance. Another public-only worker reported prior art in synchronization and uncertainty but did not complete all required databases; two workers were unavailable. No comprehensive novelty conclusion or model selection is made. [RFC 9110 §13.2.2](https://www.rfc-editor.org/rfc/rfc9110.html#section-13.2.2) defines precondition ordering for the separate systems diagnostic.

## Run 7 public prior art

[Dong et al., Radar Camera Fusion via Representation Learning in Autonomous Driving, CVPR 2021](https://arxiv.org/abs/2103.07825) describes noisy sparse radar measurements and 2D-box depth ambiguity, and uses learned feature interaction for object association. [Yao et al., Radar-Camera Fusion for Object Detection and Semantic Segmentation in Autonomous Driving: A Comprehensive Review, IEEE T-IV 2023](https://arxiv.org/abs/2304.10410) surveys fusion and datasets. Both public abstracts were checked directly. Neither validates capture provenance or the synthetic pairing contract here. arXiv, Semantic Scholar, Google Scholar, Papers with Code and OpenReview were not comprehensively searched; no novelty, SOTA or model-selection claim is made.

## Run 8 prior-art limitation

[Long et al., Radar-Camera Pixel Depth Association for Depth Completion, CVPR 2021](https://arxiv.org/abs/2106.02778) was rechecked: its abstract describes sparse radar, wide beams and geometric association ambiguity. A pinhole projection is an ordinary geometric baseline, not a new method or proof of visibility. Public web search returned HTTP 402; the requested cross-database novelty search remains incomplete. No model or checkpoint was selected or downloaded.

## Run 9 public prior-art limitation

[Vaseli et al., ProtoASNet, MICCAI 2023](https://arxiv.org/abs/2307.14433) uses abstention loss to represent ambiguity in echocardiography video classification, according to its independently checked abstract. This is general abstention prior art, not a validation of pane boundaries or camera labels. A public-only search worker reported incomplete arXiv results and unsuccessful Semantic Scholar, Google Scholar, Papers with Code and OpenReview access; two other workers were unavailable. No comprehensive novelty or SOTA claim, checkpoint selection or download was made.

## Run 10 public prior art and systems context

[Sun et al., CaFNet, IROS 2024](https://arxiv.org/abs/2407.00697) describes radar-point/object association to construct confidence targets and confidence-gated radar-camera depth fusion; its public abstract was independently checked. This is relevant prior work, not evidence that an untested association gate is novel or accurate. A public-only worker reported an incomplete arXiv search and unavailable web search/OpenReview; Semantic Scholar, Google Scholar and Papers with Code were not comprehensively checked. The retained work is an ordinary access-control correction, not a new research claim. [OWASP A01](https://owasp.org/Top10/2021/A01_2021-Broken_Access_Control/) describes deny-by-default and record ownership; this focused correction is not a complete OWASP audit. No checkpoint was selected or downloaded.

## Run 11 public prior-art limitation

[Geifman and El-Yaniv, Selective Classification for Deep Neural Networks](https://arxiv.org/abs/1705.08500), independently checked at arXiv, describes rejecting inputs to trade coverage against risk under its own assumptions; it does not validate our radar-video seams. Public-only workers reported incomplete arXiv searches, Semantic Scholar rate limiting and unavailable general search; Google Scholar, Papers with Code and OpenReview were not comprehensively searched. No novelty or SOTA claim is made. The retained change retires unsafe file-path APIs and is an ordinary access-control mitigation, not an association method or a whole-application OWASP audit.

## Run 12 public prior-art limitation

[Cao et al., A 4D Radar Camera Extrinsic Calibration Tool Based on 3D Uncertainty Perspective N Points](https://arxiv.org/abs/2507.19829) models spherical radar noise propagation for camera calibration, according to its independently checked abstract. This is relevant prior work, not a validation of the synthetic result gate. Public-only workers reported incomplete public-index searches and one worker was unavailable. No comprehensive novelty or SOTA claim is made; no checkpoint was selected or downloaded.

## Run 13 prior-art limitation

The retained work is a finite HTTP ordering diagnostic, not a radar association method or a novel research claim. [RFC 9110 §§13.1.5 and 13.2.2](https://www.rfc-editor.org/rfc/rfc9110.html#section-13.2.2) describes If-Range and precondition order; the synthetic table assumes conditions have already been evaluated. The public abstract of [Long et al., Radar-Camera Pixel Depth Association for Depth Completion](https://arxiv.org/abs/2106.02778) was rechecked: radar-pixel association and wide-beam ambiguity are existing work. Generic public OpenAlex and arXiv API requests succeeded, Semantic Scholar returned 429, OpenReview returned 403, and web search returned 402; Google Scholar and Papers with Code were not comprehensively searched. No novelty, SOTA, model or checkpoint claim is made.

## Run 14 public source and limitations

[RFC 9110 §§14.1.1–14.2](https://www.rfc-editor.org/rfc/rfc9110.html#section-14.1.1) defines satisfiability over the whole valid range set and permits ignoring Range. This established protocol is the basis for the finite systems diagnostic, not a novel research method. A public-only literature worker identified the RFC and HLS as prior art; two other workers failed due to provider quota. The [Long et al. CVPR 2021 abstract](https://arxiv.org/abs/2106.02778) was rechecked, but the radar-paper search is not comprehensive across arXiv, Semantic Scholar, Google Scholar, Papers with Code and OpenReview. No novelty, SOTA or model-selection claim is made. Context7 supplied Werkzeug 3.1.8 rather than installed 3.1.3; the local probe measures the installed version only.

## Run 15 public source and limitations

The diagnostic expands an existing HTTP correctness frontier, not a novel association method. [RFC 9110 §14](https://www.rfc-editor.org/rfc/rfc9110.html#section-14) defines byte-range semantics; a public-only worker reviewed whole-set satisfiability and resource-protection provisions. The [Long et al. CVPR 2021 abstract](https://arxiv.org/abs/2106.02778) was rechecked as existing radar-pixel association work. Web search returned 402; two public-only workers failed due to capacity/quota, and searches across arXiv, Semantic Scholar, Google Scholar, Papers with Code and OpenReview remain incomplete. No novelty, SOTA, model or checkpoint claim is made. The observed large-suffix truncation requires separate client-compatibility and protocol evaluation.

## Run 16 public sources and limitations

[RFC 9110 §14.4](https://www.rfc-editor.org/rfc/rfc9110.html#section-14.4) defines the interval reported by Content-Range; the synthetic systems counterexample is not a research novelty claim. The public [Long et al. CVPR 2021 abstract](https://arxiv.org/abs/2106.02778) was independently rechecked as existing radar-camera association work. One generic public-only worker returned other relevant references at abstract/metadata level; those have not been independently verified here and are not relied upon. Two workers lacked capacity and searches across arXiv, Semantic Scholar, Google Scholar, Papers with Code and OpenReview remain incomplete. No novelty, SOTA, model or checkpoint claim is made. Context7 returned Werkzeug 3.1.8 rather than installed 3.1.3; local executable observations are version-specific.
