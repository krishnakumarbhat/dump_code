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

## Run 8: synthetic projection and counterexample

- Assume coordinates already calibrated in meters, a shared clock in seconds, undistorted pinhole intrinsics in pixels, and camera axes right/down/forward. For a proper rotation `R` and translation `t` mapping radar to camera, `(X,Y,Z) = R p + t`; for `Z > 0`, `u = fx X/Z + cx`, `v = fy Y/Z + cy`. Require `R Rᵀ ≈ I` and `det(R) ≈ +1`. The time gate `|t_r-t_v| ≤ Δ` assumes a common clock; it does not estimate clock offset or compensate target/ego motion. A projection within the image is a **candidate**, not evidence of visibility, association or an unoccluded object.
- Numerical checks: identity maps `(1,-2,10)` with `(fx,fy,cx,cy)=(100,100,50,40)` to `(60,20)` px; translation `(1,1,0)` gives `(70,30)` px; the proper forward/left/up-to-right/down/forward rotation maps `(10,-1,2)` to the same `(60,20)` px. Three independently checked inverse relations recover `X=(u-cx)Z/fx`, `Y=(v-cy)Z/fy`. The 26 synthetic cases also exercise negative/zero depth, mismatched time, reflections, shears, nonfinite and extreme inputs, half-open image boundaries and a configurable border margin; 7/26 return candidates and 19/26 abstain. These hand-picked proportions are not accuracy or coverage estimates.
- Fault found and variation: at `X=-4.9`, `Z=10`, `fx=100`, `cx=50`, the mathematical pixel `u=1` rounds slightly below 1 in this environment, so a one-pixel inclusive safety boundary rejects it. The fixture records this conservative finite-precision outcome; an exactly representable boundary verifies inclusivity. This does not certify robustness near edges, seams or zero depth. A margin is a fixed synthetic gate, **not** a calibrated uncertainty interval. Lens distortion, motion, clock errors, radar beam width, occlusion and real frames/units remain unvalidated; no association performance is measured.

## Run 9: synthetic pane consensus

- Let an externally supplied hypothesis be `(axis, s, label₀, label₁)` with integer split `s`, nonnegative integer seam margin `m`, and `0 < s-m ≤ s+m < D_axis`. The image is the half-open rectangle `[0,W) × [0,H)`. For coordinate `q` along the split axis, abstain if `s-m ≤ q ≤ s+m`; otherwise its side is 0 for `q < s`, 1 for `q > s`. If any hypothesis has an unknown orientation, abstain. A candidate is returned only if all 1–8 hypotheses have exactly the same `(axis, side, supplied label)`; otherwise abstain. Inputs and labels are assumptions, not estimated pane positions or validated orientations.
- The runnable table checks 31 hand-labeled cases and their reverse hypothesis order. Independently enumerating all 8,000 integer pixel locations of a 100 × 80 image for vertical splits 50 and 60, margin 1, checks the piecewise oracle: first-side candidate at x=0..48 (3,920 points), seam at x=49..51 or 59..61 (480), ambiguity at x=52..58 (560), and second-side candidate at x=62..99 (3,040). No discrepancies occurred in two identical executions. These grid points are highly dependent and are not real-data accuracy or coverage estimates.
- Counterexample: at `(55,20)`, splits 50 and 60 give opposite pane memberships even though both are plausible; choosing a single split would invent certainty. Equal front labels on vertical and horizontal hypotheses also do not establish the same pane, so the axis must agree. `nextafter(49,50)` lies inside the inclusive seam and `nextafter(49,0)` outside it for this environment. No floating-point error bound is proven; margins are fixed pixel exclusion bands, not calibrated measurement uncertainties. Actual layouts, orientations, clocks, visibility and association remain unknown.

## Run 10: owner-gate truth table

- The saved-record lookup predicate is `(owner != empty) ∧ (record.id = requested_id) ∧ (record.owner = owner)`. The current owner is the existing server-side authenticated-user or session identity; this predicate alone does not establish authentication, CSRF protection or authorization for future validation results. A visibility query is not an operand.
- Before the change, four of eight synthetic unit tests failed: an absent owner yielded delete status 200 and empty-overlay status 400, with and without a visibility query; the delete effects were mocks. The corrected lookup returned 404 in all four cases, returned 404 for two cross-owner cases, and preserved an owner's delete 200 and empty-overlay validation 400. A ninth test used actual ORM records in an explicitly in-memory SQLite database: no-owner and different-owner deletes returned 404 and the record remained, then its owner deleted it with 200. This is a finite authorization truth table, not a formal proof or a real-user test; no radar equation or real-data performance was measured.

## Run 11: retired comment route safety check

- The old route accepted an absolute path or a relative parent escape without an owner predicate. For the synthetic truth table `(path kind, query)` in `{absolute, parent escape} × {absent, present}`, each of four combinations permitted a read and an overwrite of the temporary outside-cache fixture. A visibility query did not authorize or prevent these operations. This is a local counterexample, not an assessment of deployed reachability.
- After retirement the return status is 410, independent of route, path, session identity and visibility query. The test enumerates `2 × 3 × 2 × 2 = 24` synthetic combinations; all leave both inside- and outside-cache fixtures unchanged and do not return their contents. This finite check is not a proof of broader access control; no new association equation, real-data metric or speed claim is introduced.

## Run 12: synthetic completed-result gate

- Proposed necessary read condition: `enabled ∧ authorized ∧ trusted_producer ∧ completed ∧ same_positive_pair_id ∧ same_ordered_asset_hashes`. The Boolean terms must be trusted server-side facts, never request parameters or producer self-assertions. The ordered hashes represent report and video roles and must refer to the current immutable pair snapshot; hashes do not by themselves prove identity, authorization, valid analysis or trusted origin.
- The runnable in-memory truth table checked all `2^4 = 16` combinations of the first four exact Boolean facts: exactly one passed when the other facts matched. Thirteen additional negative cases covered incorrect pair ID, Boolean/zero IDs, changed or swapped role digests, malformed hashes and truthy non-Booleans. Two runs agreed with zero mismatches. Counterexample: pair-ID equality alone accepts stale results after either asset changes; ordered hashes can detect the constructed change, not establish that the hashes or producer are trustworthy. This is a finite contract check, not an implementation, proof, browser test, race analysis or real-data metric. Snapshot acquisition, atomic result publication and asset/result TOCTOU defenses remain unspecified.

## Run 13: abstract precondition ordering

- For an existing representation and GET/HEAD, let `M,U,N,D,R,I` be already-evaluated If-Match, If-Unmodified-Since, *matching* If-None-Match, If-Modified-Since, applicable requested Range and If-Range facts. Conditional facts are true, false or absent/ignored; Range is Boolean. Put `F = (M=false) ∨ (M=absent ∧ U=false)` and `C = (N=true) ∨ (N=absent ∧ D=false)`. Select 412 for `F`; else 304 for `C`; else 206 for GET with `R ∧ I≠false`; else 200. This last 206 is an assumed choice to honor an applicable, satisfiable Range, not an assertion that every server must honor Range. Inputs are trusted abstract facts, not parsed HTTP headers.
- The runnable table checks `2 × 3^5 × 2 = 972` combinations. An independent count gives 412: `972×4/9=432`; 304: `972×5/9×4/9=240`; 206: `972×5/9×5/9×1/6=50`; 200: 250. All counts and 14 explicit cases agree twice, alongside five invalid-fact checks. The model omits 416, multipart/invalid ranges, dates and tag parsing, actual headers/bodies and resource mutation. The proportions are exhaustive synthetic combinations, not traffic rates.
- Fault and variation: checking a requested Range before a matching If-None-Match predicts 206, whereas precondition ordering selects 304; checking stale If-Range first is equally wrong if a prior If-None-Match already selects 304. The corrected abstract order still does not determine whether an HTTP-date is a strong validator or whether ETags compare strongly/weakly; those are separate unvalidated parsing and representation problems. No real-data association or speed metric was measured. [RFC 9110 §§13.1.5, 13.2.2, 14.2](https://www.rfc-editor.org/rfc/rfc9110.html#section-13.2.2).

## Run 14: whole-set byte-range satisfiability

- For a valid range set `S` on a representation of length `N`, satisfiability is `OR` over its members, not just the first member. For integer interval `[a,b]`, require valid `0 ≤ a ≤ b` and `a < N`; a valid suffix is satisfiable when its length is nonzero. An origin can ignore Range and return the full representation; this is not a requirement to implement multipart. See [RFC 9110 §§14.1.1–14.2](https://www.rfc-editor.org/rfc/rfc9110.html#section-14.1.1).
- Numerical counterexample: `N=16`, `bytes=16-17,-1`: `16 < 16` is false while suffix length `1 > 0` is true, hence the set is satisfiable. The route returned 416 for this set in both mocked site settings; its first-range-only predicate is insufficient. The executable fixture checked five request cases per setting twice; eight of ten site-case observations matched the limited expected contract and two exposed this counterexample. These are deliberately selected cases, not a traffic error rate. The alternative 200 full response is accepted, and selected 206 responses are checked against exact fixture bytes and Content-Range. The script does not check all legal multipart responses, empty representations, large numerals, validator combinations, byte caps or concurrent mutation. No real-data metric or speedup was measured.

## Run 15: cap arithmetic and suffix observation

- For a nonempty synthetic representation of size `N`, start `a` and end `b`, the handler's observed capped end is `min(b, N-1, a+C-1)` for mocked cap `C`; response length is end minus start plus one. Fourteen byte/header checks over two caps passed twice. For `N=1,573,120` and `C=262,144`, `bytes=7-(N-1)` returned `[7,262150]`, length 262,144. The larger mocked cap was 1,048,576 bytes. This is a finite fixture check, not a deployed cap measurement.
- For suffix length `C+17 < N`, the requested suffix starts at `N-C-17`; the handler returns `[N-C-17,N-18]`, exactly `C` bytes, leaving the last 17 bytes of the requested suffix out. Both mocked settings exhibited this behavior and exact response bytes were verified. This is a counterexample to assuming that any capped suffix response includes the final byte, not by itself a finding of RFC nonconformance or browser failure. No association equation, real-data metric or throughput result was measured.

## Run 16: representation mutation counterexamples

- For a single 206 response declaring inclusive `Content-Range: bytes a-b/N`, the represented interval has `b-a+1` bytes. The forced truncation fixture records `a=1`, `b=7`, `N=8` but a 2-byte body and `Content-Length: 2`, whereas `7-1+1=7`. Both mocked site settings exhibit the same discrepancy; an unchanged 8-byte control returned 7 bytes. [RFC 9110 §14.4](https://www.rfc-editor.org/rfc/rfc9110.html#section-14.4) defines Content-Range as the range enclosed by the response.
- Variation: replace the 8-byte path atomically with a generated 10-byte file between the size lookup and open. Both mocked settings returned bytes from the replacement with `Content-Range: bytes 1-7/8`, mixing size from the old representation with the new bytes. The probe verifies returned bytes against the current synthetic fixture without logging them. Each forced ordering passed identically twice; this is not a concurrency probability, real-client impact, security proof or assessment of site filesystems. Opening before `fstat` avoids this particular path-replacement mix only; it does not prevent concurrent in-place writes or truncation. No association or real-data metric was measured.

## Run 17: tracker projection and sampled-run accounting

- Given explicit scale and offset, `t_s = scale * t_raw + offset`; `p_cam = R p_tracker + T`, `u = fx * X/Z + cx`, `v = fy * Y/Z + cy`. For a normalized pane `[l,t,r,b]`, composite coordinates are `(l + u(r-l)/width, t + v(b-t)/height)`. Synthetic radar point `(10,-1,2)` gives camera `(1,-2,10)`, pixel `(60,20)` and pane coordinate `(0.8,0.25)` for the fixture calibration. The executable HDF test verifies this, clock conversion, invalid calibration, padding and scorer integration. Six synthetic observations include four in-image and two outside, giving coverage `4/6`. Behind-camera and outside-image points remain outside, not misses.
- Sampling variation: a contiguous full-rate detector-positive run is covered iff at least one of its frame indices is sampled. The runnable independent oracle checks all 64 Boolean sequences on six timestamps and selection `[0,3,5]`; a one-frame positive at 0.1 s is missed by the 2 FPS schedule while a positive at 0.5 s is covered. This is a finite fixture, not true event recall: flicker splits runs, adjacent objects can merge, detector errors persist and no latency is measured. Real clock equivalence, calibration, motion, distortion, occlusion, detector and data remain unvalidated.

## Run 18: sampling phase sensitivity

- For period `P=1/fps`, phase `0≤φ<P` and strictly increasing frame times, select the first frame at or after the pending deadline; after selecting time `t`, advance to `φ+(floor((t−φ)/P)+1)P`, skipping missed deadlines. For positive index-runs `R_j` and selected index set `S_φ`, coverage is `sum_j 1[R_j∩S_φ≠∅]/number_of_runs`, undefined for zero runs. The test independently checks all 64 Boolean sequences on six timestamps for phases 0 and 0.1 s at 2 FPS (128 phase cases); selected sets are `{0,3,5}` and `{1,4}`. In a separate synthetic example, a single positive at 0.1 s has coverage 0 versus 1 for those phases. This is not an event-recall or speed estimate, nor a distribution over phases. Strict deadline comparisons differ from the existing scorer's tolerance; floating-point boundary and real-clock equivalence are not established. The prior synthetic HDF adapter's four tests were rerun, not new calibration or HPCC validation.

## Run 19: sampled positive-run delay

- For a full-rate detector-positive index run R with first index a and selected indices S, the run is observed iff R intersects S; when observed, its delay is t[min(R intersect S)] - t[a]. A missed run has no delay rather than zero. This uses full-rate detector output as a reference, not ground-truth onset, and excludes decoding and inference latency. The synthetic example has a run starting at 0.1 s first sampled at 0.5 s, giving 0.4 s, and a second missed run. A separate grouping oracle checked all 64 Boolean sequences on six timestamps with sample indices [0, 3, 5]. No detector, real video, calibration or HPCC performance was measured.

## Run 20: sampled detector-call cost accounting

- For recorded nonnegative per-frame detector-call durations c_i and sampled index set S, full cost C = sum_i c_i and counterfactual sampled cost C_S = sum_{i in S} c_i; C_S/C is undefined for C=0. In the synthetic test S={0,2,3}, c=(0.1,0.2,0.4,0.8), so C=1.5 s, C_S=1.3 s and the fraction is 13/15. Finite, nonnegative input, overflow, length mismatch and zero cost are checked. This arithmetic excludes decoding, scheduling, warm-up, batch effects and a separate sampled run, and does not measure speedup, event recall or real data.

## Run 21: supplied clock-anchor residual audit

- For given anchors `(r_i,v_i)`, supplied scale `a>0` and offset `b`, residual `e_i=a*r_i+b-v_i`; the finite anchor test passes iff `max_i |e_i| <= tolerance`. In 75 synthetic integer cases, anchors `(0,10),(4,14+d)` and offset `10+c` give maximum `max(|c|,|c-d|)`; an independent expression agreed for `c,d` in -2..2 and tolerance in 0..2. The first test run accidentally used a non-increasing video clock at one boundary and failed; the corrected oracle passed. Floating-point comparisons use no tolerance beyond the caller-provided threshold. Two matching anchors cannot prove synchronization between or beyond them, and supplied clock units and anchor correspondence remain unverified.

## Run 22: integer clock conversion precision

For integer tick r and binary64 parameters a,b, the exact reference is q=r*Fraction(a)+Fraction(b); the adapter computes fl(fl(float64(r)*a)+b). The audit reports max absolute difference from q and counts true tick increases lost after conversion. For synthetic ticks 2^53 and 2^53+1 with a=1,b=0, both convert to 2^53, maximum error is 1 s, and the existing adapter rejects the non-increasing clock without creating an output file. A separate large-offset fixture demonstrates addition rounding even for small ticks. This verifies finite synthetic arithmetic, not physical clock error, synchronization, units or calibration; no real captures were tested.

## Run 23: bounded landmark-to-projection integration

The existing fit maps scan `s` to first-frame-relative video PTS `t=a*s+b` and supplies an inlier scan interval `[L,H]`. The bridge requires an increasing integer scan dataset wholly in `[L,H]`, representable through `2^53`, and finite, nonnegative, strictly increasing mapped PTS; it rejects the entire output rather than extrapolate. For synthetic anchors `(0,0),(10,1),(20,2)`, `a=0.1`, `b=0`, yielding `[0,1,2]`; identity camera geometry maps `(0,0,10)` to normalized `(0.5,0.5)`. The synthetic scorer matches all three constructed points to their constructed boxes. This is not a real accuracy result.

Counterexample: nonnegative landmarks `(0,0),(10,0),(20,0.01)` yield least-squares `a=0.0005`, `b=-1/600` seconds; acceptable anchor residuals alone need not guarantee nonnegative fitted boundary PTS. The synthetic test rejects that output. Independent review of provenance, synchronization between anchors, timestamp convention, immutable snapshots, camera calibration and projection uncertainty remains necessary; no mathematical novelty or floating-point error bound is claimed.

## Run 23: blocked integration assessment

The pre-existing untracked synthetic fixture checks the supplied landmark mapping `t = 0.1 scan` at scans 0, 10 and 20, giving 0, 1 and 2 seconds, and checks a synthetic projected point against the scorer. The focused run passed 18 tests and 4 subtests, including that existing fixture; this is a finite test, not independently verified capture synchronization. The video detector reads OpenCV timestamps plus the caller's offset, whereas the landmark manifest declares first-frame-relative PTS; the code inspection alone does not establish that these domains coincide. Establish and test the actual timestamp basis before using the bridge with the video workflow. No new mathematical result or evidence of calibration is claimed.

## Run 24: sparse anchors do not establish intermediate timing

For synthetic scan coordinates `s` in [0,20], compare `f(s)=s` and `g(s)=s+s(20-s)/40`. Exact rational arithmetic verifies they agree at 0 and 20 but differ by 5/2 at 10; both increase at all 21 integer samples. Indeed `g'(s)=3/2-s/20` is positive throughout [0,20]. Thus endpoint agreement and monotonicity alone do not prove an affine clock or its intermediate values. The test does not characterize real clocks, and an independently supported model or additional held-out anchors is still required. Existing landmark and tracker tests passed 7 tests and 4 subtests; no real synchronization or calibration was tested.

Reproduce: `python -c "from fractions import Fraction as F; f=lambda s:s; g=lambda s:s+F(1,40)*s*(20-s); assert all(f(F(s))==g(F(s)) for s in (0,20)); assert g(F(10))-f(F(10))==F(5,2); assert all(g(F(s+1))>g(F(s)) for s in range(20))"`.

## Run 25: synthetic score does not identify clock offset

For three radar observations at times 1, 2, 3 and identical synthetic points, five video frames at times 0 through 4 with identical enclosing boxes, and a zero time tolerance, adding any of the offsets -1, 0, or +1 seconds to all radar times yields three matches using the existing scorer. The discrete timestamp sets overlap under each offset and all spatial tests succeed. Thus the same match count can arise under distinct clock offsets; this finite counterexample does not establish anything about real sensor timing or scores. Executed locally against `radar_video_score.score`; observed `(-1,3), (0,3), (1,3)`. Real alignment still requires independent timing evidence; do not optimize sync from this score alone.

Reproduce: `python ALL_KPI/auto_research_results/scorer_offset_counterexample_5009.py`.

## Run 26: timestamp-basis integration gate

The existing landmark bridge outputs first-frame-relative PTS, while the video scorer uses OpenCV `CAP_PROP_POS_MSEC / 1000 + video_start_s`. Equality of these quantities is an external precondition, not established by either expression or by the synthetic byte-string video fixture. No new mathematical model or timing estimate was validated. The existing synthetic bridge, clock and tracker tests passed 18 tests and 4 subtests; they do not establish the decoded-video timestamp basis, immutable snapshots, real synchronization or calibration.

## Run 27: blocked offline integration

No new timing equation or estimator was proposed. The existing clock-landmark and tracker projection tests passed 7 tests and 4 subtests on synthetic inputs; they do not verify physical calibration, timing provenance or the decoded timestamp basis. The existing bridge and its fixture belong to another workstream and were not altered. Real scoring remains blocked pending independent evidence.

## Run 28: integration evidence gate reassessment

No new equation or estimator was validated. The existing synthetic clock-landmark and tracker-projection tests passed 7 tests and 4 subtests; they do not establish independently verified capture timing, decoder timestamp basis, immutable snapshots or physical calibration. The pre-existing bridge and its fixtures were not modified.

## Run 29: existing offline bridge reassessment

No new equation or estimator was proposed. The existing generated-fixture bridge, landmark and tracker tests passed 18 tests and 4 subtests. The bridge's video fixture is not decodable; its affine map and constructed geometry do not independently establish a real decoder timestamp basis, synchronization, immutable snapshots or calibration. No real score or novelty claim follows.

## Run 30: blocked independent evidence gate

No new equation or estimator was validated. The existing synthetic bridge, clock-landmark and tracker tests passed 18 tests and 4 subtests; the identity-byte video fixture does not test decoded PTS. Independent timing, snapshot immutability and physical calibration are not established. The pre-existing bridge and its fixture remain untouched. No real score, synchronization, novelty or performance claim follows.

## Run 31: blocked offline timing and calibration gate

No new equation or estimator was introduced. The existing synthetic bridge, landmark and tracker tests passed 18 tests and 4 subtests; the fixture does not establish decoded timestamp basis, independently verified physical synchronization, immutable snapshots or calibration. The pre-existing bridge and its fixture remain untouched. No real score, novelty or speed claim follows.

## Run 32: blocked landmark integration assessment

The existing synthetic landmark bridge, clock and tracker tests passed 18 tests and 4 subtests. No new equation, estimator, or independent real-clock evidence was established. The synthetic video identity fixture does not verify decoded PTS; hashing does not establish immutable inputs or calibration. No real score, calibration, novelty or speed claim follows.

## Run 33: blocked offline evidence gate

No new equation or estimator was introduced. The pre-existing synthetic landmark bridge, clock and tracker tests passed 18 tests and 4 subtests. The synthetic video identity fixture does not establish decoded timestamp basis; independent timing, immutable snapshots and physical calibration remain unverified. No real score, synchronization, novelty or speed claim follows.

## Run 34: blocked offline landmark integration reassessment

No new equation or estimator was introduced. The existing synthetic bridge, clock-landmark and tracker tests passed 18 tests and 4 subtests. The fixture video is not decoded; no independently verified capture timing, decoder timestamp basis, immutable snapshots or physical calibration were established. The existing untracked bridge and fixtures were not modified. No real score, synchronization, novelty or speedup claim follows.

## Run 35: offline integration evidence remains insufficient

No new equation or estimator was validated. The existing bridge, landmark and tracker fixture suite passed 18 tests and 4 subtests. The synthetic video identity fixture does not establish decoded timestamp semantics, physical calibration, timing provenance or snapshot immutability. No real scoring or synchronization inference follows.

## Run 36: decoded synthetic PTS basis check

For the generated four-frame 2 Hz clips, ffprobe presentation timestamps were [0, 0.5, 1, 1.5] and [2, 2.5, 3, 3.5] seconds. In this environment the scorer's OpenCV FFmpeg backend reported [0, 0.5, 1, 1.5] for both, equal to p_i - p_0 for these fixtures. This finite numerical check does not prove that the relationship holds for other media, decoder versions, missing timestamps, variable frame rates, or real captures; it does not establish synchronization, calibration, or immutable inputs. No new estimator or novelty claim is made.

## Run 37: independent-evidence gate

No new equation or estimator was introduced. The existing synthetic decoder, landmark bridge, clock and tracker tests passed 20 tests and 4 subtests. Those finite tests do not establish independently verified capture timing, decoded PTS semantics for real media, immutable snapshots, or physical calibration. The pre-existing bridge was not modified. No real score, synchronization, novelty or speedup claim follows.

## Run 38: offline evidence gate reassessment

No new equation or estimator was introduced. The existing synthetic decoder, landmark, bridge and tracker tests passed 20 tests and 4 subtests. These finite fixtures do not verify real timing, decoded PTS semantics, immutable snapshots, or physical calibration. The pre-existing bridge remains untouched. No real score, synchronization, novelty or speedup claim follows.

## Run 39: blocked offline evidence gate

No new equation or estimator was introduced. The existing synthetic decoder, landmark bridge, clock and tracker tests passed 20 tests and 4 subtests; the bridge and its fixture were pre-existing untracked files. These fixtures do not establish independently verified capture timing, decoded PTS semantics for real media, immutable snapshots, or physical calibration. No real score, synchronization, novelty or speedup claim follows.

## Run 40: blocked independent evidence gate

No new equation or estimator was proposed. The existing synthetic decoder, landmark bridge, clock and tracker tests passed 20 tests and 4 subtests. The bridge and its fixture were pre-existing untracked work; neither was modified. Generated inputs do not establish capture timing, decoded PTS semantics for real media, immutable snapshots or physical calibration. No real score, synchronization, novelty or speedup claim follows.

## Run 41: blocked independent offline integration gate

No new equation or estimator was introduced. The synthetic decoded-PTS, pre-existing untracked landmark bridge, clock and tracker tests passed 20 tests and 4 subtests. These fixtures do not establish independent capture timing, decoded PTS semantics for real media, immutable snapshots or physical calibration. The bridge was not modified; no real scoring, synchronization, novelty or speed claim follows.

## Run 42: offline evidence gate

No new equation or estimator was proposed. The synthetic decoded-PTS, existing untracked landmark bridge, clock and tracker tests passed 20 tests and 4 subtests. This finite check does not establish real capture timing, decoder semantics, immutable snapshots or physical calibration. The existing bridge was left untouched. No real score, synchronization, novelty or speed claim follows.

## Run 43: offline integration gate

No new equation or estimator was proposed. The existing synthetic decoder, untracked landmark bridge, clock and tracker tests passed 20 tests and 4 subtests. These tests do not independently verify actual timing, decoder PTS semantics, snapshot immutability or physical calibration. Real scoring and any novelty claim remain unvalidated.

## Run 44: blocked offline integration evidence

No new equation or estimator was proposed. The existing synthetic decoded-PTS, landmark bridge, clock and tracker tests passed 20 tests and 4 subtests, including pre-existing untracked work. They do not independently verify real capture timing, decoder PTS semantics, immutable snapshots or physical calibration. The bridge was left untouched. No real score, synchronization, novelty or speed claim follows.
