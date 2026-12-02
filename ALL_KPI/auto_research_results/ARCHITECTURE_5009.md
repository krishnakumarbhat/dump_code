# 5009 validation and performance architecture

## Validation: one video pass, separate DGPS evidence

1. **Pair and fingerprint.** Build a manifest with exact capture ID, sensor, DGPS mode, report and overlay provenance, and source checksums. Reuse video detections across DGPS variants only if their shared video identity is verified. Ambiguous assets remain unpaired.
2. **Decode and characterize.** OpenCV decodes sampled frames once. Prefer a known layout or corroborate pane boundaries across multiple frames. Verify orientation with labels/known camera streams or motion evidence; allow unknown orientation. Feed YOLO26n pane crops in one batch where the backend permits; keep outputs cached by content, layout, sampling parameters, detector and checkpoint revision. No VLM in the scoring path. Use the HPCC-approved model/license only.
3. **Establish clock and geometry.** Require verified paired timing landmarks or verified source timestamps; reject inconsistent clocks. A radar scan count, composite frame count, and overlay frame count alone cannot identify sync. Transform radar observations into vehicle coordinates and project into every calibrated, supported pane. Gate on positive depth, lens projection, valid image region, and time residual. Without calibration, sector/azimuth-rate candidates may assist review but are not scored as calibrated evidence.
4. **Associate and summarize.** Apply one-to-one matching in synchronized frames across all eligible panes. Resolve cross-pane detector identities before making unique-object or track claims; a single radar observation with two candidate panes counts once. Use temporal track evidence and manual review for occlusion and ghost adjudication. Expose radar–video agreement and coverage separately; do not collapse into a composite quality score until all component metrics and an aggregation policy are validated. Lack of evidence is not a zero.
5. **Publish asynchronously.** An operator-controlled job writes a bounded summary tied to the saved owner, asset identity and version. The authenticated request serves only completed, nonstale summaries. Keep normal viewing and `AI Description` independent of detector health. Compare the same verified capture at several sample rates against a dense reference before choosing an interactive default.

## Performance: isolate and measure before tuning

- Maintain fixed UI/broker ports 5009/9209, fail on conflict, and leave 5007/5008 untouched. Smoke test from the login node and from VPN; differentiate application startup from ingress failure. After the initial bundle passes, stage source-only updates separately to avoid retransmitting unchanged images.
- Time authorization/mapping lookup, remote directory listing, file transfer, FFmpeg preparation, first byte, range read, and broker queue/connect/read separately. Report cache hits, duplicate generation/copy bytes, active preparation jobs, RSS and scratch usage. Compare variants on an approved fixture and render mix at 10/25/50 users; check bytes and status as well as p50/p95. Record warm-up, sample count, cache state and byte caps.
- If duplicate cold preparation is observed, use a per-asset cross-process lock on node-local storage and a verified atomic replacement. Transient media identities include source version and derivation parameters. Keep SQLite/runtime and saved artifacts outside the eviction policy; never remove a file actively being served. Size the cache based on the smaller site and measured free space; do not benchmark by flushing shared caches or stressing live nodes.
- Priority gate: fix reproducible Range precondition and mutation failures without regressing seeking or exceeding either site's cap. Move transcode off the request path only with bounded admission, clear pending status and an unchanged compatible-video path. Do not select an optimization from a loopback-only result.

## Parallel implementation during image transfer

| Workstream | Output | Gate before integration |
|---|---|---|
| Synchronization | Robust clock fit from verified scan/video landmarks | Reject absent, inconsistent or ambiguous landmark sets; real capture still needs independent anchors |
| Cross-pane association | Bounded candidate graph and overlap tests | Do not claim unique vehicles until video identities are deduplicated |
| Node-local preparation | Atomic single-flight cache primitive | Multiprocess fixture; no route change until duplication is measured |
| Deployment and experiments | 5009 smoke and baseline-versus-candidate trace plan | Verified SHA-256, HTTP/owner checks and startup logs at both sites |

## Offline landmark-to-projection seam

`landmark_projection_5009.project_with_landmarks` accepts local immutable HDF/video snapshots, reviewed manifest bytes, an explicit residual tolerance, a scan dataset path and the explicit geometry parameters of `tracker_projection_5009.project_tracker`. It hashes the supplied artifacts, uses the existing landmark fit, and rejects the whole output if the integer scan clock falls outside the fit's inlier interval or maps to invalid PTS. The output HDF retains `/clock_s` and `/radar_xy_norm` for the existing scorer. Test with `python -m pytest -q ALL_KPI/tests/test_landmark_projection_5009.py`; the video fixture is an identity byte string, not a decoded video.

Operator verification of immutable snapshots, actual scan correspondence, review provenance, first-frame-relative video PTS and physical calibration remains mandatory; hashing does not establish any of these or prevent concurrent mutation. This seam neither runs detection nor enables a viewer or service. No real score or synchronization claim follows.
