# Phase 1 audit and experiment ledger

## OpenCV + YOLO26n pilot

`score_hdf_video.py` requires approved local weights and files; it never sends frames to a hosted model. `--hdf` can be repeated to compare DGPS-on and DGPS-off using the same decoded video and detection pass. From `ALL_KPI`:

```bash
python auto_research_results/score_hdf_video.py --video composite.mp4 \
  --hdf dgps-on-projected.h5 --hdf dgps-off-projected.h5 --weights yolo26n.pt \
  --clock-key /clock_s --points-key /radar_xy_norm --video-start-s 0 \
  --panes layout.json --sample-fps 2 --max-seconds 30
```

Replace the example HDF keys and offset with verified values. Timestamps must be finite, increasing and in seconds. Projection shape is `[frames, objects, 2]`, in normalized composite image coordinates; `[NaN, NaN]` means padding, and points outside the configured panes do not count as misses. `layout.json` is a list of nonoverlapping `[left, top, right, bottom]` rectangles normalized to the composite; omit it only for single-view video. The pilot does not auto-calibrate, identify panes, or interpret unknown raw HDF signal names. Supply one projection per radar observation. For the pilot use official COCO-format weights; the class filter assumes car, motorcycle, bus, and truck. `.onnx` expects a compatible YOLO26 detection export sized at 640 and processes panes individually. Ultralytics is AGPL-3.0 or Enterprise; confirm clearance before company-data or deployment use.

Score is `100 × matched / eligible` on sampled, timestamp-aligned observations. Spatial matching is one-to-one (point inside box); the score is null without eligible points. Cross-check `eligible`, `sampled_point_coverage`, and `aligned_video_frames / sampled_video_frames` before comparing logs. Coverage is for paired samples only, not the full recording. These are frame observations, not unique vehicles; disagreement is not a ghost rate. Frame sampling reduces detector calls, but OpenCV still grabs sequential frames, so measure elapsed time and recall before claiming a speedup.

Local CPU smoke test: OpenCV 5.1.0, Ultralytics 8.4.223, official YOLO26n weights, PyTorch 2.12 and torchvision 0.27. A one-second clip made from the public Ultralytics bus image was sampled twice. Deliberately inside-box and outside-box HDF fixtures scored **100 (2/2)** and **0 (0/2)** from one video pass. This checks integration, not real paired-data accuracy or throughput.

VPN retest: authenticated to both sites using the configured deployment credentials and existing trusted host keys. The Krakow mount was readable; Southfield could not read the same roots. On Krakow, the report roots contained generated HTML, PT47 video included four `bus9100{1–4}` streams and `_combined.mp4`, and the two run roots contained nested `HDF_Input` and `HDF_Output` files. An exact shared capture, `20261016_120947_0001` (SRR), was copied to `Desktop/data_dir` with SHA-256 verification: four HDFs, one composite MP4 and one contextual overlay. Overlay DGPS provenance is unknown.

Both HDF pairs have 197 equal scan indices; the input reports contain `unique_id` and 64 position slots, the output reports contain `trkID` and 128 position slots. Tested tracker and detection time candidates were constant across scans, so do not equate scan number with video PTS: the composite is 157 frames at 25 FPS, and the overlay is 196 frames at 10 FPS. The radar/video score remains unavailable without an independent time mapping and calibration. The existing normalized Hungarian tracker KPI ran against both real HDF pairs: DGPS-on matched 0 of 197 eligible reference observations; DGPS-off had zero eligible reference observations, so reference agreement is unavailable. Neither result is a ghost rate or a radar/video score.

Login-node `/local` was ext4 at both sites, with 13 GiB available in Krakow (21 GiB total) and 7.2 GiB available in Southfield (11 GiB total) at probe time. Use profile timings to size transient caches; neither disk throughput nor an HPCC performance gain has been measured.

Baseline: `4cc15786` on `branch_5009`. The handoff branch was not present locally. Local regression harness: from `ALL_KPI`, on Windows PowerShell:

```powershell
$env:PYTHONPATH = "$PWD;$PWD/main_html"
python -m pytest -q tests/test_port_5009.py tests/test_runtime_store_concurrency.py tests/test_hyperlink_matching.py tests/test_hyperlink_reliable_add.py tests/test_hpcc_broker_hardening.py tests/test_research_probe.py
node --test tests/test_hyperlink_viewer_add.cjs
```

| Check | Result | Scope |
|---|---:|---|
| Existing focused Python tests | 66 passed | Port safety, runtime DB, broker logic, matching/download, streaming |
| Existing JS viewer checks | 1 passed | Add viewer regression |
| New inventory regression | 1 passed | Synthetic HDF descriptors, entry cap and missing directory |
| HPCC assets, models, and 10/25/50-user before/after | Not measured | Both SSH attempts timed out; `/net/8k3` and `/mnt/usmidet` absent in WSL |

## Code evidence vs. operational hypotheses

- `main_html/gunicorn_config.py:10–24` already selects `gthread` (2–4 workers by default, 8 threads each). `main_html/app.py:1804–1867` already has conditional and bounded video range behavior, and `:1911–1965` can initiate FFmpeg synchronously. Inspect cold-seek queueing and worker recycling; do not attribute stalls to the thread model without traces. Preserve cluster-specific range caps until both sites are measured.
- `main_html/app.py:1873–1887,2514–2537` already has a process-local transcode lock and atomic cache publication for SFTP files. Atomic publication does not deduplicate transfers across processes. Measure duplicate bytes, cache hit ratio, disk headroom and report tree-walk costs before changing policy. Saved-log artifacts must not be reaped by transient-cache eviction.
- `main_html/runtime_store.py:90–108` and `main_html/temp_dir/hpcc_runtime_store.py:110–144` already configure busy timeouts/WAL. Confirm actual PRAGMA and resolved runtime paths on each cluster before tuning. Per-process status memoization can briefly return stale results. `main_html/hpcc_broker_client.py:28–43` makes new blocking connections; instrument connect/read/queue times and SLURM lookup/launch separately.
- `main_html/app.py:2563–2599,2688–2697` already matches capture IDs and rejects insufficiently distinct HDF candidates. Treat report HTML, radar HDF and an overlay render as distinct roles, not interchangeable capture evidence.

## Authorized inventory roots

When a cluster session is available, run `python ALL_KPI/auto_research_results/probe_assets.py ROOT [ROOT ...]` on the following paths under `/net/8k3/e0fs01/irods/PLKRA-PROJECTS/CEER-PROGRAM/2-Sim/USER_DATA`. Store sensitive inventory output outside Git. The probe lists names and HDF dataset descriptors and can read headers via `ffprobe`; it doesn't decode or stage recordings.

- `3we243/Video_out/out_jpeg`, `3we243/PT47Video/out_jpeg`, `f5bqgx/Eagle_nongui/output`
- `3we243/MareklogsGTvsTracker`, `3we243/DGPSFinalPLotsMarekLogs`
- `3we243/RESULTS-RESIM/2026-11-03/11-40-12-108993/output` (DGPS enabled, user supplied)
- `3we243/RESULTS-RESIM/2026-11-03/16-56-50-340097/output` (DGPS disabled, user supplied)

Check `sinfo` from the login node and verify CPU, flags, memory, filesystem and accelerators on representative allocated nodes; login-node hardware is not compute-node hardware. Copy only reviewed, exact matches to `Desktop/data_dir/<capture>/dgps_enabled` and `.../dgps_disabled` with source and checksum manifest; do not fill missing entries by similarity or by crossing DGPS modes.

## Experiment acceptance criteria

Compare pane boundary error, orientation macro-F1 and abstention rate; association event precision/recall, eligible-visible coverage, and ghost/miss adjudication; detector/VLM agreement, FPS and peak RAM/VRAM; sampling event recall vs wall time. Hold out entire sessions, not neighboring frames. For web, use the same local dataset, Range mix, path mix, 10/25/50 users, cold/warm state and worker allocation for each revision; record p50/p95, HTTP error and invalid-range rates, completed requests/s, RSS and cache bytes. Re-run on both approved 5009 instances before selecting a deployment winner.

## Run 2: in-process synthetic Range pilot

From `ALL_KPI` run `python auto_research_results/local_range_baseline.py` with `PYTHONPATH` including this directory and `main_html`. It uses generated bytes, a Flask test client per thread, a sandboxed in-memory application DB and temporary runtime DB, and no server or network traffic. Do not pass real data. The Southfield Range cap is selected; browser transcode is intentionally bypassed. It measures the existing video route, not Gunicorn, proxy, HTTP transport, representative storage/network performance, or the real sites. Artifact: `local_range_baseline.json`; it pins the application revision and LF-normalized harness SHA-256.

Each client makes one request in the first fixture pass and six in the warm pass; five fixed Range cases include a deliberate 416. Responses are checked for status, exact bytes and Content-Range; 595/595 were valid for those cases. The single first pass at 10 users includes first-process initialization, unlike 25/50; fresh files were just written and OS cache state is unknown. Thus none is an OS-cold measurement and the configurations are not comparable cold runs. Reported RSS is process RSS after all runs, not peak. p50/p95 and completions/s are exploratory only; the fixed case mix, small sample and possible local contention prohibit a bottleneck or winner claim.

Separate probes returned 206 for a stale If-Range validator, for Range with a matching If-None-Match validator, and for HEAD with Range. These appear inconsistent with [RFC 9110 §§13.1.2, 13.1.5 and 14.2](https://www.rfc-editor.org/rfc/rfc9110.html); reproduce with targeted tests before changing service code. No service code was changed. The required true cold/warm local HTTP and 5009 two-site benchmarks remain unmeasured.

## Run 3: conditional Range diagnostics

`tests/test_video_range_preconditions.py` adds two passing synthetic controls and five strict expected failures. Run the focused suite above plus this test file using an isolated in-memory application DB, a temporary runtime DB, and `HPC_TOOLS_DISABLE_DEFAULT_ADMIN=1`. `python -m pytest -q --runxfail --tb=line tests/test_video_range_preconditions.py` is an intentionally failing diagnostic (exit 1): two controls pass, five standards assertions fail. A normal run reports 69 passed, 5 xfailed, plus one JS test passed. See `conditional_range_diagnostics.json` for the pinned revision, test hash and observations.

The new checks confirm stale If-Range, matching If-None-Match, failed If-Match, missing ETag on 206, and HEAD Range handling, not a performance bottleneck. HEAD is GET's only defined Range method under [RFC 9110 §14.2](https://www.rfc-editor.org/rfc/rfc9110.html#section-14.2), so Range must be ignored on HEAD. No correction is shipped; no model, real-data result, live HTTP measurement, or performance winner is claimed.

## Run 4: repeated loopback fixture HTTP

From `ALL_KPI`, set `PYTHONPATH` to this directory and `main_html`, then run `python auto_research_results/local_http_range_baseline.py`. The script makes its own sandboxed databases and generated 256 KiB fixture, serves only its fixture route on an ephemeral loopback port, and shuts the server down. It neither contacts nor restarts a 5009 service. Transcode is bypassed. The seed fixes randomized trial order and case offsets. Each of three trials tests 10, 25 and 50 concurrent clients, one fresh-written-file pass followed by four requests per client in an immediate repeat. All 1,275 responses were correct against their case; 255 were intentionally unsatisfiable 416s. The artifact `local_http_range_baseline.json` pins the application revision and LF-normalized harness SHA-256, with per-batch latencies and rates.

This is loopback HTTP through Werkzeug's threaded development server, **not Gunicorn, a proxy, real media, or HPCC**. Freshly written does not mean OS-cold; immediate-repeat does not prove a specific cache state. Neither is an independently verified cold/warm measurement. Connection setup and application startup can affect latency; first 10-client first-pass p95 was 1,155.369 ms but later repetitions were 26.126 and 27.961 ms. Process RSS after completion is not peak RSS; no cache-size measurement or bottleneck attribution is available. The conditional-header failures from Run 3 remain. Read-only local hardware inspection found 14 cores, 20 logical CPUs and about 31.7 GiB total memory before this benchmark; no shared-disk benchmark was run. No production optimization, SOTA claim or winner follows from these numbers.

## Run 5: stock framework replacement counterexample

From `ALL_KPI`, run `python auto_research_results/werkzeug_range_probe.py`. The self-checking script constructs a standalone Flask application, generates its own bytes, and never imports the application, contacts a service or opens network sockets. It records status, lengths, selected header presence and byte comparisons, not fixture data. Two runs produced identical output; the pinned base revision, script hash, installed versions and per-case observations are in `werkzeug_range_probe.json`.

On Flask 3.1.3 and Werkzeug 3.1.3, a small ordinary range, matching/stale strong If-Range, matching date If-Range and ordinary unranged conditional controls behaved as recorded. Five of 12 cases instead produced 206 when the RFC-oriented expectations were 304, 412, 304, 200 and 200 respectively: matching If-None-Match, failed If-Match, weak matching If-None-Match, weak If-Range and HEAD, each with Range. A sixth case returned 1,048,832 bytes for an open-ended range instead of the 262,144-byte Krakow cap. A weak If-Range should not be generated by clients, but must not be accepted as a strong entity-tag match by the recipient. See [RFC 9110 §§13.1.5, 13.2.2 and 14.2](https://www.rfc-editor.org/rfc/rfc9110.html). The 412 body was not compared; the probe does not test the current app, actual proxies, Southfield cap or every header combination.

**Decision:** keep this diagnostic evidence and reject stock `send_file(conditional=True)` alone as a production replacement. The 69-pass/5-xfail Python suite and 1 JS test passed, with no production edits. A safe correction still requires explicit precondition ordering, exact validator semantics, both site caps, 416 handling and independent regression testing. HPCC outcomes and verified cold/warm measurements remain unknown.

## Run 6: ordinary preconditions before Range remediation

From `ALL_KPI`, set `PYTHONPATH` to this directory and `main_html`, then run `python auto_research_results/unranged_precondition_probe.py`. The self-checking in-process probe creates generated bytes and sandboxed databases, patches the video fixture route, disables transcode and makes no network requests. Two independent executions produced identical observations. The committed artifact pins the application base revision, LF-normalized harness hash, dependency versions and 14 cases. This is a correctness diagnostic, not a load benchmark.

For this fixture on Flask 3.1.3/Werkzeug 3.1.3, the ordinary no-Range path returned 412 rather than 200 for `If-Match: *` on an existing representation, 200 rather than 304 for matching `If-Match` and `If-None-Match`, and 200 rather than 412 for a failed `If-Unmodified-Since`. Expectations follow [RFC 9110 §§13.1.1–13.1.4 and 13.2.2](https://www.rfc-editor.org/rfc/rfc9110.html#section-13.2.2). The remaining 11 statuses matched this finite table. The 412 body is not prescribed; no proxy, production service, site-specific runtime or real data was tested.

**Decision:** keep the diagnostic evidence, not a production patch. A Range-only fix cannot be assumed to fix full-response preconditions. The focused suite passed 69 Python, 5 expected failures and 1 JS. HPCC, true cold/warm states, throughput improvements and deployed behavior remain unknown.

## Run 7: synthetic exact-key pairing seam

From the repository root, run `python ALL_KPI/auto_research_results/synthetic_pairing_probe.py`. The standalone self-check uses only generated in-memory descriptors, without scanning, application imports, networking or saved-pair writes. It requires exact session, capture and known DGPS mode, rejects malformed batches, and abstains if either side has multiple records for a session, even across modes or capture keys. The 13 hand-labeled cases, their reverse-order checks and five malformed-batch checks all passed in two identical executions; `synthetic_pairing_probe.json` records the base revision, script hash and aggregate decision counts.

Among 15 synthetic session decisions, 4 paired, 5 collided, 2 mismatched and 4 were missing, with no label mismatches. These are deliberately selected fixtures, not accuracy estimates or provenance verification. The existing viewer is unchanged: its current matching rules must not be interpreted as implementing this new contract. Descriptor schemas, geometry, real data and HPCC remain unverified. The focused suite passed 69 Python, 5 expected failures and 1 JS; conditional Range defects remain.

## Run 8: synthetic projection seam

From the repository root, run `python ALL_KPI/auto_research_results/synthetic_geometry_probe.py`. The standalone in-memory probe exercises proper rotation and translation, pinhole projection, clock-difference gating, positive depth, half-open image boundaries and an optional fixed edge margin. It contains no production integration or sensor/recording access. The 26 labeled cases and three inverse-projection checks passed in two identical executions; `synthetic_geometry_probe.json` records the base revision, script hash and results. The expanded existing suite, including `tests/test_runtime_map_customer_resim.py` and `tests/test_video_range_preconditions.py`, passed 119 Python, 5 expected failures and 1 JS with sandboxed databases.

These are constructed point projections, not association or visibility measurements. The camera convention, common clock, proper extrinsics and undistorted intrinsics are assumed, not validated on hardware. No distortion, timing compensation, occlusion, seam geometry or calibrated uncertainty is modeled. An initially surprising near-margin rejection due to floating-point rounding is retained as a counterexample; see `equations.md`. Real calibration, capture provenance, HPCC, true cold/warm cache state and the existing Range defects remain unknown or unresolved. No performance winner or novelty claim follows.

## Run 9: synthetic pane split hypotheses

From the repository root, run `python ALL_KPI/auto_research_results/synthetic_pane_probe.py`. The standalone in-memory probe uses only externally supplied synthetic horizontal/vertical splits and orientation labels; it reads no images, sensors, recordings or manifests and does not connect to the application. It limits the hypothesis count to eight, validates dimensions and labels, excludes an inclusive seam band for every hypothesis, and abstains on any unknown orientation or axis/side/label disagreement. Thirty-one hand-labeled examples, their reversed hypothesis orders, and an independently defined 8,000-point grid oracle passed in two identical runs; `synthetic_pane_probe.json` records the base revision, script hash and results. The expanded suite passed 119 Python, 5 expected failures and 1 JS with sandboxed databases.

The result is a synthetic candidate only: no image-based split discovery, inferred orientation, occlusion or actual association was evaluated. A fixed pixel seam is not a calibrated uncertainty band. The grid is constructed and dependent, not a real-data performance sample. Real layouts, pane labels, HPCC and true cold/warm states remain unknown; no UI, saved-pair write, service or production integration was changed. No novelty or winner claim follows.

## Run 10: saved-pair owner safety prerequisite

`tests/test_hyperlink_saved_owner_scope.py` drives existing DELETE and overlay routes via in-process Flask requests, with fake records and mocked cache/database mutations. Before the fix, four absent-owner checks failed: DELETE returned 200 and empty overlay POST returned 400, with and without a visibility query. The corrected helper returns 404 before querying if the owner is absent and always filters by owner. Eight unit cases and an additional actual-ORM in-memory SQLite case passed. The latter is skipped unless the app is explicitly configured with `sqlite:///:memory:`; its fixture uses only synthetic records and cache operations are mocked. Evidence and the LF-normalized test hash are in `saved_owner_scope_evidence.json`.

Run the focused Python suite above, additionally including `tests/test_runtime_map_customer_resim.py`, `tests/test_video_range_preconditions.py` and `tests/test_hyperlink_saved_owner_scope.py`, with `FLASK_ENV=testing`, `DATABASE_URL=sqlite:///:memory:`, a temporary `CACHE_HTML_DIR` and `HPCC_RUNTIME_DB`, and `HPC_TOOLS_DISABLE_DEFAULT_ADMIN=1`. It passed 128 tests with five expected Range failures. `node --test tests/test_hyperlink_viewer_add.cjs Hyperlink_tool/code/html_online/tests/viewer.test.js` passed 18 tests. These are local synthetic checks, not a live-service security or browser E2E audit. The existing session identity fallback, CSRF and actual overlay transfer remain unverified; a default-off results UI and trusted completed-result store are not implemented. No real-data or throughput result follows.

## Run 11: retire unsafe legacy comment paths

The 5009 app's legacy comment endpoints accepted arbitrary absolute paths and cache-relative `..` paths without checking a saved-pair owner. Before the change, an in-process client with no owner read and overwrote a synthetic temporary file outside its synthetic video directory for both path types, with and without a visibility query (four read and four overwrite observations); the original eight deny tests failed. No actual user files were accessed. `main_html/app.py` now returns 410 for both legacy endpoints without inspecting requests or touching files. This intentionally disables comments for **all** clients, including external legacy API consumers; the checked-in viewer tests already assert its comment UI and API calls are absent. The separate standalone Hyperlink app was not changed or audited.

Run the Run 10 sandboxed suite plus `tests/test_hyperlink_legacy_comments.py`: 152 passed, five expected Range failures; both Node suites passed 18 tests. The 24 new tests cover both endpoints, absent/present session identities, absolute/traversal/in-cache synthetic paths and visibility query presence. They do not prove authentication or CSRF safety, audit other endpoints, or exercise an actual browser/deployment. Evidence and the test hash are in `legacy_comment_retirement_evidence.json`. Restoring comments requires a separately designed authorized saved-pair storage API and CSRF controls, not user-supplied paths. No UI, AI Description, real data, service, HPCC or throughput result was changed or measured.

## Run 12: synthetic result-provenance read gate

From the repository root, run `python ALL_KPI/auto_research_results/synthetic_result_gate_probe.py`. The standalone synthetic probe checks 16 combinations of server-trusted feature, authorization, producer and completion facts and 13 malformed, stale, swapped-role or cross-pair cases. Two runs agree; `synthetic_result_gate_probe.json` pins the base revision and LF-normalized probe hash. The existing sandboxed suite passed 152 Python, five expected Range failures and 18 Node tests. The probe does not establish how to authenticate facts, compute hashes on immutable snapshots, handle concurrent changes, publish results atomically or safely display them. No production code, UI, browser, real data, HPCC, deployment or benchmark was exercised.

## Run 13: abstract conditional ordering

From the repository root run `python ALL_KPI/auto_research_results/synthetic_precondition_order_probe.py`. This self-checking standalone program evaluates 14 named examples, 972 combinations of pre-evaluated conditional facts and five invalid inputs. Two executions agreed; `synthetic_precondition_order_probe.json` pins the base revision and LF-normalized harness hash. The sandboxed 5009/Hyperlink/runtime suite passed 152 Python, five expected failures and 18 Node tests. No production handler was changed.

The probe assumes an existing representation and a valid, applicable, satisfiable Range which the server elects to honor. It does not parse HTTP, validate ETag/date strength or wildcards, test 416, generate headers/bodies, implement site byte caps, account for representation races, or compare dependency versions. The existing five Range expected failures remain. No actual 5009 traffic, service restart, hardware benchmark, real media, HPCC data, performance winner or novelty result follows.

## Run 14: synthetic multi-range satisfiability

From `ALL_KPI`, set `PYTHONPATH` to this directory and `main_html`, then run `python auto_research_results/multi_range_probe.py`. The isolated in-process fixture uses generated 16-byte content, sandboxed databases and no networking or transcode. Five named requests are checked under each mocked site setting; two runs produced identical observations, pinned in `multi_range_probe.json`. The focused suite passed 152 Python, five expected Range failures and 18 Node tests.

For `bytes=16-17,-1`, the first range is unsatisfiable but the nonzero suffix is satisfiable; the route returned 416 in both mocked site settings because it considers only the first range. The eight other checks matched this finite fixture contract. RFC 9110 [§14.1.1](https://www.rfc-editor.org/rfc/rfc9110.html#section-14.1.1) defines a valid set as satisfiable when any member is; a server can also ignore Range and send 200. This is a correctness counterexample, not a measured bottleneck or a production fix. Both mocked settings use a small file and do not test their distinct caps. Multi-part output, malicious ranges, proxies, true cache states, real media and HPCC remain unverified. No service traffic or restart occurred.

## Run 15: synthetic site-cap boundaries

From `ALL_KPI`, set `PYTHONPATH` to this directory and `main_html`, then run `python auto_research_results/site_range_cap_probe.py`. The in-process fixture generates 1,573,120 bytes, isolates databases, bypasses transcode, mocks site detection and makes no network requests. Seven cases per mocked site check exact response bytes, inclusive Content-Range and Content-Length; all 14 matched twice identically. `site_range_cap_probe.json` records the base revision, LF-normalized probe hash, dependency versions and observations. The sandboxed 5009/Hyperlink/runtime suite passed 152 Python, five expected failures and 18 Node tests.

For `bytes=-(cap+17)`, the handler returned the first capped portion of the suffix, omitting the final 17 bytes. This is an observed client-compatibility question, not a proven protocol violation or tested browser failure; investigate client expectations and RFC requirements before changing it. The two caps are tested only as mocked settings on one local dependency version, not deployed site configuration. The sample does not cover conditional headers, multipart ranges, zero-length files, concurrent mutation, proxies or actual video. HPCC, real data and verified cold/warm measurements remain unknown; no throughput measurement, production change or winner is claimed.

## Run 16: synthetic representation mutation

From `ALL_KPI`, set `PYTHONPATH` to this directory and `main_html`, then run `python auto_research_results/range_mutation_probe.py`. The isolated in-process fixture uses generated temporary files, sandboxed databases and no networking or transcode. A test hook deterministically mutates the generated file after its size is read and before it is opened; stable, truncated and atomic-replacement cases are checked under both mocked site settings. Two runs agree; `range_mutation_probe.json` pins the base revision, LF-normalized probe hash, dependency versions and metadata-only observations. The sandboxed suite passed 152 Python, five expected Range failures and 18 Node tests.

With an original 8-byte file and request `bytes=1-7`, truncation to 3 bytes led to `Content-Range: bytes 1-7/8` and a 2-byte body, not the advertised 7-byte interval. Atomic replacement with a 10-byte file returned replacement bytes but still advertised the original 8-byte size. This is a forced-order counterexample, not a measurement of whether or how often deployed files change. Opening and fstat-ing the same descriptor prevents the demonstrated path-replacement mix but alone cannot freeze in-place mutations; immutable snapshots or equivalent synchronization need separately validated design. No production change, real data, service, HPCC, throughput or winner is claimed.
