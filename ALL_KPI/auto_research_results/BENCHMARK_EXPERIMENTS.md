# Phase 1 audit and experiment ledger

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
