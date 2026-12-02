# A-PRISM: reproduction of the 100-seed alignment study and the 80-seed virtual-aperture study

All numbers in this file are **synthetic simulation, not vehicle data, not firmware output**.

## 0. Protocol (written before any run; not changed afterwards)

This section was fixed on 2026-11-15 before either script was executed. Values marked
**[doc]** are taken from a repository document; values marked **[code]** from repository C
code; values marked **[assumed]** were not given anywhere and were chosen here without
looking at outcomes. Every [assumed] value has a row in the sensitivity sweep.

Where the claims come from. The numbers "41-46 frames vs 400 frames" and "2.86 m vs
0.28 m" are stated in the revised manuscripts
`newv2/_withdrawn_unverified/Newfolder2_Paper1_ArXiv_Extended.pdf` (section 7.1, Table 1,
Fig. 2) and `newv2/_withdrawn_unverified/Newfolder2_Paper2_ArXiv_Extended.pdf` (section
8.1, Table 1). Those PDFs describe the protocols in prose. The code and seeds that
produced the numbers are not in the repository.

### 0.1 Study A: dual-horizon alignment (100 seeds)

| Item | Value | Source |
|---|---|---|
| Estimator | scalar recursion `th[k+1] = th[k] + g[k]*(z[k]-th[k])` | [doc] Paper 1 eq. (2) |
| Gain | `g[k] = Ks + a[k]*Kf*exp(-alpha*N[k])`, `N[k]` = eligible frames up to and including k (first eligible frame has N=1) | [doc] eq. (1), (3), appendix A.3 |
| Gain implementation | eligible frames call the repository C function `DaDualHorizonGain(Kf, Ks, alpha, N)` from `software/bbe32/dyn_alignment/ghost_calib.c`, compiled with host gcc and called through `ctypes`. Ineligible frames use `Ks` (float32). A Python float32 mirror is compared with the C output on every (config, n) used. | [code] |
| Rejected frames | still receive the slow update (not skipped) | [doc] section 3 |
| "Two horizons" | fast startup term `Kf*exp(-alpha*N)` that decays per accepted update, plus a constant slow term `Ks` | [doc] |
| Truth | constant offset 1.2 deg, estimate starts at 0 deg | [doc] 7.1 |
| Observations | `z[k] = truth + noise`; blocks of ten frames, seven eligible with sigma 0.3 deg, three other with sigma 1.5 deg, Gaussian | [doc] 7.1 |
| Position of the 7 eligible frames in each block | first seven frames of the block | **[assumed]** |
| Horizon | 400 frames | [doc] |
| Convergence criterion | first tolerance entry: smallest number of processed frames T with `abs(th - truth) < 0.1 deg`; if none within 400, the run is right-censored (not counted as 400) | [doc] eq. (4), 7.1 |
| Frame index convention | T counts frames processed, 1-based (T=1 means in tolerance after the first update) | **[assumed]** (eq. (4) is ambiguous by one frame) |
| Fast arms | F1 `(Kf,Ks,alpha)=(0.15,0.004,0.05)`, F2 `(0.05,0.0025,0.08)`, F3 `(0.05,0.0025,0.10)` | [doc] Table 1. F3 is also the firmware default `APRISM_DA_K_FAST/K_SLOW/ALPHA` in `dyn_align_wrapper.c` [code] |
| Baseline ("slow") | same recursion with `Kf = 0`, i.e. constant gain `Ks`. Two baselines are run: `Ks = 0.004` (paired with F1) and `Ks = 0.0025` (`K0` of the original paper, paired with F2/F3) | recursion [doc]; which `Ks` the manuscript's "slow" arm used is **[assumed]**, so both are reported |
| Pairing | same seed gives the same observation sequence to every arm | [doc] "Both methods receive the same observations" |
| Seeds | 0..99, `numpy.random.default_rng(seed)`, one `standard_normal(400)` draw per seed, scaled by the per-frame sigma. The ten-seed subset is seeds 0..9 | **[assumed]** (original seeds and generator unknown) |
| Primary metrics | censored count; mean, median, IQR of first entry over uncensored runs; 95% percentile bootstrap CI (10 000 resamples of whole seeds, fixed bootstrap seed 20261115); paired difference slow minus fast with censored runs entered at the cap (a lower bound); exact sign test | this file |
| Secondary metrics (not in the claim) | persistent lock: first frame at which the error has been within tolerance for 10 consecutive frames, using the repository C `DaLockDetect` (which uses `<=`); fraction of runs that leave tolerance after first entry | [code] + this file |

Verdict rule, fixed in advance. The original seeds are unknown, so exact equality is not
expected.
- **Reproduced**: F1 has 0 censored runs and its 100-seed mean first entry is within 10% of
  41.14 frames (37.0 to 45.3); F2, F3 and the slow baselines are censored in at least 95 of
  100 runs.
- **Qualitatively supported, numbers differ**: F1 reaches tolerance in at least 95 runs and
  earlier than its paired slow baseline in at least 95 runs, F2/F3 mostly censored, but the
  F1 mean is outside 37.0 to 45.3.
- **Not reproduced**: anything else.
- The ten-seed value 46.2 is judged separately: it is consistent if 46.2 lies inside the
  central 95% range of ten-seed means drawn from the 100 simulated seeds.

Sensitivity sweep (one factor at a time, all other values as above, same seeds):
eligible sigma 0.15 / 0.3 / 0.6 deg; other-frame sigma 0.75 / 1.5 / 3.0 deg; tolerance
0.05 / 0.1 / 0.2 deg; initial offset 0.6 / 1.2 / 2.4 deg; eligible frames per block
5 / 7 / 10; eligible placement first / last / random per block; rejected frames skipped
(`g=0`) instead of slow-updated; exponent counted from 0 instead of 1; T index shifted by
one (reported analytically: subtract 1).

### 0.2 Study B: virtual-aperture EKF (80 seeds)

| Item | Value | Source |
|---|---|---|
| State | `x = (px, py, vx, vy)`, 2-D, sensor at the origin | [doc] Paper 2 section 4, 8.1 |
| "Virtual aperture" | a planar reflector `n.x = d` gives a second observation direction: the reflected leg seen from the mirrored sensor `s* = 2 d n`. The filter gets a second range / range-rate pair `rho_s = norm(p - 2 d n)`, `rhodot_s = u_s . v` | [doc] eq. (5), (6) |
| Truth | constant velocity from `x0 = (25, 1, 4, 0.4)`; wall `d = 3 m`, `phi = pi/2` (the line y = 3); 60 scans at 20 Hz | [doc] 8.1 |
| Truth generation (independence) | positions from the closed form `p0 + v0*t`, not from the filter's transition matrix. Direct range is `norm(p)`. The reflected-leg range is the physical broken-path length sensor -> specular contact point -> target, with the contact point found by intersecting the wall with the line from the sensor to the mirrored target (target-image construction; the filter uses the sensor-image formula). Range rates are central finite differences of those lengths along the truth trajectory (step 1e-4 s), so no Jacobian or measurement function is shared with the filter | **[assumed]** construction; "measurements are generated from the true reflector, never from the estimate supplied to the filter" is [doc] |
| Measurement noise | range 0.10 m, radial speed 0.05 m/s, Gaussian, independent, same for the direct and the reflected leg | 0.10 / 0.05 [doc]; equal noise on both legs **[assumed]** |
| Filter model | constant velocity, `Q = G G^T * 0.3^2`, `G = [0.5 dt^2 I; dt I]` | [doc] |
| Filter initialisation | truth plus Gaussian perturbation with sigma (1, 1, 2, 2); `P0 = diag(1, 1, 4, 4)` | [doc] |
| Scan 0 | the initial estimate is valid at scan 0; scan 0 is updated without a prediction step, scans 1..59 predict then update | **[assumed]** |
| Reflector estimate given to the filter | a fresh draw every scan: `d_hat = d + N(0, 0.15 m)`, `phi_hat = phi + N(0, 2 deg)` | [doc] |
| Update | fixed-prior iterated EKF, 3 iterations (eq. (9), (10)), `R` re-evaluated at each iterate, one Joseph-form covariance update using the gain and Jacobian of the third linearisation | 3 iterations and single Joseph update [doc]; which linearisation feeds the Joseph update **[assumed]** |
| Arm 1 (baseline) | direct only: one range / range-rate pair | [doc] |
| Arm 2 | dual, sensor noise only: `R = diag(R0, R0)` | [doc] |
| Arm 3 | dual, diagonal reflector propagation: reflected-leg block `R0 + diag(diag(J Sigma J^T))` | [doc] eq. (8) |
| Arm 4 | dual, coupled propagation: reflected-leg block `R0 + J Sigma J^T` | [doc] eq. (8) |
| Jacobians | `d rho_s/d d = -2 u_s.n`, `d rho_s/d phi = -2 d u_s.t`, rate rows with `w = (v - rhodot_s u_s)/rho_s` | [doc] section 5 |
| Pairing | all four arms share each seed's initial perturbation, measurement noise and reflector-estimate draws | [doc] |
| Seeds | 0..79, `numpy.random.default_rng(seed)`; draw order: initial perturbation (4), measurement noise (60 x 4), reflector noise (60 x 2) | **[assumed]** |
| Metric | per seed `sqrt(mean_k norm(p_hat_k - p_k)^2)` over the 60 post-update estimates; then mean over seeds; also median, IQR; 95% percentile bootstrap CI over whole seeds (10 000 resamples, bootstrap seed 20261115); paired ratio and paired difference direct vs dual; exact sign test | metric and seed bootstrap [doc]; the rest this file |
| Product code | the repository has no C implementation of this 4-state filter. The product tracker hook (`f360_msmt_update_obj_trks_cca_moveable.cpp`, `aprism_ot_hooks.h`) appends one range-rate row with a fixed inflation `Aprism_Reff_Inflate(r, 2.0, sigma)`. This script is therefore a **reimplementation of the method described in the manuscript, not a test of product code**. The two helper kernels that do exist in C++ (`Aprism_Virtual_Sensor`, `Aprism_Reff_Inflate`) are compiled with host g++ and compared with the Python used here | [code] |

Verdict rule, fixed in advance. The manuscript's Table 1 gives means and 95% intervals:
direct 2.858 [2.491, 3.232], dual sensor-noise 0.304 [0.281, 0.330], dual diagonal 0.284
[0.258, 0.313], dual coupled 0.284 [0.258, 0.313].
- **Reproduced**: the simulated 80-seed mean of the direct arm lies in [2.491, 3.232] and
  the mean of the coupled arm lies in [0.258, 0.313].
- **Qualitatively supported, numbers differ**: the coupled arm has lower RMSE than the
  direct arm in at least 90% of seeds and the ratio of means is at least 3, but one or both
  means fall outside the manuscript intervals.
- **Not reproduced**: anything else.

Sensitivity sweep (one factor at a time, same seeds): range noise 0.05 / 0.10 / 0.20 m;
rate noise 0.025 / 0.05 / 0.10 m/s; wall distance 1.5 / 3 / 6 m; target start lateral
position -2 / 1 / 2 m; reflector sigma (0.075 m,
1 deg) / (0.15 m, 2 deg) / (0.30 m, 4 deg); initial perturbation scale 0.5 / 1 / 2;
iterations 1 / 3; scan-0 convention (predict before the first update); truth with
unmodelled white acceleration 0.3 m/s^2 and truth with a 0.05 rad/s coordinated turn
(filter unchanged); reflector estimate drawn once per seed instead of per scan; path-class
mismatch (measurement generated as the mixed-path apparent range `(rho_d + rho_s)/2`
while the filter assumes a reflected leg).

Both scripts are run twice and the two JSON files must be byte-identical.

### 0.3 Protocol amendments made before the first run

These were found by checking the geometry by hand while writing the scripts, before any
filter had been run. They are validity fixes, not outcome-driven changes.

1. The nominal target moves from y = 1 m to y = 2.2 m in 3 s. A wall at d = 1.5 m would be
   crossed, and a start at y = 2 m would cross the wall at y = 3 m. The sweep therefore uses
   wall distance **2.5 / 3 / 6 m** and start lateral position **-2 / 1 / 1.5 m**.
2. The coordinated-turn truth turns **away** from the wall (-0.05 rad/s); a turn toward it
   would cross the wall.
3. With unmodelled white acceleration some seeds can still cross the wall. Those seeds are
   counted, reported, and excluded from that row for all arms.
4. The path-class mismatch row is also run for the direct arm (which ignores the reflected
   leg and so is unchanged) only as the paired reference.
