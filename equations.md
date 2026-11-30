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

## Run 4: loopback HTTP fixture verification

- The five-case cyclic mix includes one unsatisfiable range and four satisfiable ranges. Each batch has a client count divisible by five, so offset rotation preserves the exact 20% expected-416 mix. Three trials of `(10+25+50) * (1+4) = 425` requests yield 1,275 checks, including 255 expected 416s; all statuses, Content-Range headers and successful response bytes/lengths passed. This does not cover conditional Range defects or all valid range syntax.
- The same nearest-rank percentiles and inclusive interval equation from Run 2 apply. Latencies include local connection setup and response reading; throughput divides completed HTTP responses, including expected 416s, by batch wall time. These are fixture measurements, not population estimates or evidence of HPCC speedup. The first-pass p95 in trial 1 at 10 users was 1,155.369 ms versus 26.126 and 27.961 ms in trials 2 and 3, illustrating uncontrolled startup/scheduling variability, not establishing a cause. No new association mathematics or real-data metric was validated.

## Run 5: stock conditional file-serving counterexample

- The generated fixture has `256 * 4097 = 1,048,832` bytes. A `bytes=0-` response under the Krakow reference cap would have at most `256 * 1024 = 262,144` bytes. Stock Flask/Werkzeug returned all 1,048,832 bytes with 206; the byte comparison against the capped prefix failed. This checks only this synthetic file and request, not the production route or actual site behavior.
- The request truth table in `ALL_KPI/auto_research_results/werkzeug_range_probe.json` uses byte-exact checks for 200, 206 and empty 304/HEAD responses. Five of twelve statuses differed from the RFC-oriented expectations; the cap case had a matching 206 status but an incorrect bounded body. The 412 body is deliberately not prescribed. Two independent executions yielded identical recorded results and checked the probe hash. No association equation, proof, speedup or real-data accuracy was established.

## Run 6: ordinary conditional-request truth table

- Against a synthetic `256 * 2 = 512` byte representation, the deterministic 14-case table checks RFC 9110 §§13.1.1–13.1.4 and 13.2.2 ordering. Three observed statuses differ: existing-representation `If-Match: *` gives 412 instead of 200; matching `If-Match` plus matching `If-None-Match` gives 200 instead of 304; a past `If-Unmodified-Since` gives 200 instead of 412. The file's timestamp was fixed before requests; the older and newer dates are 1999 and 2005 relative to 2000. Both executions agreed. The harness checks exact bodies where an expected 200 or 304 specifies one; it does not prescribe 412 bodies. This is a finite fixture truth table, not a proof of all HTTP conditions or evidence of deployed behavior. No association equation or real-data accuracy was validated.

## Run 7: exact pairing on synthetic descriptors

- Let `L_s` and `R_s` be report and video records for an exact session key `s`. Pair only if `|L_s| = |R_s| = 1` and both exact capture and DGPS-mode fields agree. A count greater than one on either side abstains even if a candidate otherwise matches; a missing side or unequal fields also abstains. Any malformed descriptor rejects the entire batch, preventing a malformed record from silently hiding a collision. This is a deliberately conservative synthetic contract, not a verified production schema.
- The runnable hand-labeled table checks 13 cases and their reverse order, plus five malformed-batch checks. Across the 15 session decisions, 4/15 were paired, 5/15 collided, 2/15 mismatched, and 4/15 were missing; all 15 agreed with the labels. On this constructed table only, paired precision is 4/4 and labeled-positive recall is 4/4; coverage is 4/15 and abstention is 11/15. Cases are selected examples, not independent samples or an estimate of real-world rates. No HDF data, spatial geometry, clocks, actual provenance or accuracy was validated.
