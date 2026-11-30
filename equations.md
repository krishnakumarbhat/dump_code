# Validation math checks

Do not treat the absence of a detection as a ghost label. Future experiments must test unit/frame transforms, timestamps, wraparound angles, camera seams, occlusion, invalid depth and insufficient evidence numerically. Report numerator, eligible denominator, coverage and abstention separately for each agreement metric. No new equations or proofs have been validated as of Phase 1.

## Run 2: synthetic web measurement checks

- For an inclusive successful byte interval `[a,b]`, the expected body length is `b-a+1`, and the body must equal the corresponding synthetic fixture slice; an unsatisfiable request has status 416 and `Content-Range: bytes */N`. The harness checked all 595 requests, including 119 expected 416s; zero mismatches. This is not a proof of all Range behavior.
- Nearest-rank sample percentile is `sorted(samples)[ceil(p*n)-1]`, for `0 < p <= 1` and `n > 0`. Numerical checks on `[1,2,3,4,5]`: p50 = 3, p95 = 5. This estimator and its single-run values do not establish population percentiles.
- Completed requests/s is `number of completed requests / batch wall seconds`; this includes expected 416s and thread-pool startup. It is an in-process WSGI quantity, not HTTP throughput.
- The conditional-header probes returned 206 for stale If-Range, matching If-None-Match with Range, and HEAD with Range. Compare to RFC 9110 §§13.1.2, 13.1.5, 14.2; follow-up tests and a fix are unvalidated. No association equation or real-data metric was measured.

## Run 3: conditional Range truth-table checks

- Against a synthetic 16-byte representation, the runnable controls verify `[2,5]` equals `payload[2:6]`, with inclusive length `5-2+1=4`; this is the same byte-interval equation as Run 2. A matching If-Range is also exercised, but the control does not validate its response ETag.
- The diagnostic run with `--runxfail` verified five contrary observations: stale If-Range 206 vs 200; matching If-None-Match 206 vs 304; failed If-Match 206 vs 412; ordinary 206 ETag absent vs the full-response ETag; HEAD with Range 206 vs 200. No additional association equations were introduced. See RFC 9110 §§13.1.1–13.1.5, 13.2, 14.2, 15.3.7. The test stops at the first incorrect assertion in each case; downstream body/header expectations remain unverified where status already fails.
