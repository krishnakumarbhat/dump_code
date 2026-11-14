// A-PRISM synthetic multi-scan radar stream harness (host, deterministic, no external data).
//
// Generates small dummy radar frames - moving vehicles, a guardrail, a second sensor whose
// clock is 25 ms off, specular multipath ghosts - and drives the real A-PRISM kernels:
//   1. track-conditioned occupancy-aware CFAR with reference-cell exclusion
//   2. deterministic CDC priority top-K packing
//   3. preflight alignment seed injection with header validation
//   4. kinematic deskew position correction
//   5. ghost/source mirror-pair association and the mis-association guard
// Everything here is SYNTHETIC. It shows the kernels do what they are specified to do on
// generated scenes; it is not a measurement of radar performance on a vehicle.
// Writes stream_e2e_metrics.json (argv[1]) for the figure generator.
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <vector>

extern "C" {
#include "appl_adaptive_cfar.h"
#include "cdc_priority.h"
}
#include "aprism_dc_hooks.h"
#include "aprism_ot_hooks.h"
#include "aprism_test.h"
using namespace f360_variant_A;

static double expo(double mean) { return -mean * std::log(aprism_uni() + 1e-300); }

// ---------------------------------------------------------------- 1. CFAR --------------------
struct CfarRes { double pd_base, pd_occ, pfa_base, pfa_occ, pfa_near_base, pfa_near_occ; long n_frames; };
static CfarRes run_cfar() {
  const int N = 64, GUARD = 1, HALF = 8, FRAMES = 20000;
  const float PFA = 1e-3f;
  const int STRONG = 30, WEAK = 34;                 // weak untracked target 4 cells from a tracked one
  const double snr_strong = std::pow(10.0, 30.0 / 10), snr_weak = std::pow(10.0, 15.0 / 10);
  uint64_t bits[4]; AprismOccMask_T mask = {bits, 4};
  uint8_t free_m[N], all_free[N]; float pi[N], row[N];
  for (int i = 0; i < N; ++i) all_free[i] = 1;
  long det_b = 0, det_o = 0, fa_b = 0, fa_o = 0, fa_trials = 0, fan_b = 0, fan_o = 0, fan_trials = 0;
  for (int f = 0; f < FRAMES; ++f) {
    for (int i = 0; i < N; ++i) row[i] = (float)expo(1.0);
    for (int i = STRONG - 1; i <= STRONG + 1; ++i)   // tracked vehicle, energy spread over 3 cells
      row[i] = (float)expo(1.0 + snr_strong * (i == STRONG ? 1.0 : 0.25));
    row[WEAK] = (float)expo(1.0 + snr_weak);        // Swerling-1 weak target
    // tracker prediction from the previous scan: +-1 cell error, 5-cell box. The weak target is
    // NOT tracked, so the mask carries no information about it.
    const int pred = STRONG + (int)(aprism_uni() * 3.0) - 1;
    Aprism_OccClear(&mask);
    Aprism_OccMark(&mask, 0, 0, pred - 2, pred + 2);
    Aprism_OccRow(&mask, 0, free_m, pi, N, 0.9f);
    for (int cut = 0; cut < N; ++cut) {
      int nb = 0, no = 0;
      const float rb = Aprism_OccAwareRef(row, all_free, N, cut, GUARD, HALF, 4, &nb);
      const float ro = Aprism_OccAwareRef(row, free_m, N, cut, GUARD, HALF, 4, &no);
      const bool db = row[cut] > Aprism_CaAlpha(nb, PFA) * rb;
      const bool d_o = row[cut] > Aprism_CaAlpha(no, PFA) * ro;
      if (cut == WEAK) { det_b += db; det_o += d_o; }
      else if (cut < 12 || cut > 52) { fa_b += db; fa_o += d_o; ++fa_trials; }         // empty, far away
      else if ((cut >= 36 && cut <= 41) || (cut >= 20 && cut <= 25)) { fan_b += db; fan_o += d_o; ++fan_trials; }  // empty, beside the track
    }
  }
  return {(double)det_b / FRAMES, (double)det_o / FRAMES, (double)fa_b / fa_trials, (double)fa_o / fa_trials,
          (double)fan_b / fan_trials, (double)fan_o / fan_trials, FRAMES};
}

// ---------------------------------------------------------------- 2. CDC ---------------------
struct CdcRes { int n, k, kept_near_strong, n_near_strong, deterministic, perm_invariant, tie_stable; };
static CdcRes run_cdc() {
  const int n = 400, k = 120;
  std::vector<float> snr(n), rng(n), score(n);
  std::vector<int32_t> idx(n), idx2(n);
  int near_strong = 0;
  for (int i = 0; i < n; ++i) {
    const bool guard = i % 4 != 0;                       // 75 % guardrail clutter: far, weak
    rng[i] = guard ? 60.0f + 90.0f * (float)aprism_uni() : 8.0f + 40.0f * (float)aprism_uni();
    snr[i] = guard ? 8.0f + 6.0f * (float)aprism_uni() : 18.0f + 15.0f * (float)aprism_uni();
    score[i] = CdcPriorityScore(snr[i], rng[i]);
    near_strong += !guard;
  }
  CdcSelectTopK(score.data(), n, k, idx.data());
  CdcSelectTopK(score.data(), n, k, idx2.data());
  int det = std::memcmp(idx.data(), idx2.data(), sizeof(int32_t) * k) == 0;
  int kept_ns = 0;
  std::vector<char> kept(n, 0);
  for (int i = 0; i < k; ++i) { kept[idx[i]] = 1; kept_ns += (idx[i] % 4 == 0); }
  // permutation invariance of the kept SET (scores are distinct here)
  std::vector<int> perm(n); for (int i = 0; i < n; ++i) perm[i] = i;
  for (int i = n - 1; i > 0; --i) { int j = (int)(aprism_uni() * (i + 1)); std::swap(perm[i], perm[j]); }
  std::vector<float> sp(n); for (int i = 0; i < n; ++i) sp[i] = score[perm[i]];
  CdcSelectTopK(sp.data(), n, k, idx2.data());
  int inv = 1; for (int i = 0; i < k; ++i) inv &= kept[perm[idx2[i]]];
  // ties: all-equal scores must keep the first k inputs in input order
  std::vector<float> eq(n, 1.0f);
  CdcSelectTopK(eq.data(), n, k, idx2.data());
  int tie = 1; for (int i = 0; i < k; ++i) tie &= (idx2[i] == i);
  return {n, k, kept_ns, near_strong, det, inv, tie};
}

// ---------------------------------------------------------------- 3. preflight seed ----------
struct SeedRes { int no_header_unseeded, qf0_ignored, out_of_range_rejected, valid_accepted, bad_does_not_clear_good; };
static SeedRes run_seed() {
  SeedRes r{};
  Aprism_Seed_State() = {0.0F, 0.0F, 0U, 0U};
  r.no_header_unseeded = Aprism_Seed_State().valid == 0U;                       // no static fallback
  r.qf0_ignored = Aprism_DC_Seed_From_Header(-0.8F, 0.05F, 0U, 3U) == 0U && Aprism_Seed_State().valid == 0U;
  r.out_of_range_rejected = Aprism_DC_Seed_From_Header(7.5F, 0.1F, 3U, 3U) == 0U && Aprism_Seed_State().valid == 0U;
  r.valid_accepted = Aprism_DC_Seed_From_Header(-0.8F, 0.05F, 3U, 3U) == 1U &&
                     std::fabs(Aprism_Seed_State().az_deg + 0.8F) < 1e-6F;
  // a later header with QF 0 keeps the latched seed
  r.bad_does_not_clear_good = Aprism_DC_Seed_From_Header(3.0F, 1.0F, 0U, 0U) == 1U &&
                              std::fabs(Aprism_Seed_State().az_deg + 0.8F) < 1e-6F;
  return r;
}

// ---------------------------------------------------------------- 4. deskew ------------------
struct DeskewRes { double static_raw, static_corr, moving_raw, moving_corr, stale_passthrough; int n; };
static DeskewRes run_deskew() {
  // Ego: 20 m/s, yaw rate 0.12 rad/s. Sensor 1 samples 25 ms after the fused epoch (clock drift).
  const double V = 20.0, W = 0.12, DT = 0.025;
  Aprism_DC_Deskew_Sidecar_T &sc = Aprism_DC_Deskew_Sidecar();
  sc.n = 3; sc.dt_s[0] = 0.0F; sc.dt_s[1] = (float)DT; sc.dt_s[2] = 0.5F; sc.ego_speed = (float)V; sc.yawrate = (float)W;
  // exact ego motion over DT (constant speed and yaw rate): pose of frame(t_s) in frame(t_f)
  const double th = W * DT;
  const double ex = (std::fabs(W) > 1e-9) ? V / W * std::sin(th) : V * DT;
  const double ey = (std::fabs(W) > 1e-9) ? V / W * (1 - std::cos(th)) : 0.0;
  double s_raw = 0, s_cor = 0, m_raw = 0, m_cor = 0; int n = 0;
  for (int i = 0; i < 400; ++i) {
    // guardrail scatterer, fixed in the world, given in frame(t_f)
    const double fx = 5.0 + 70.0 * aprism_uni(), fy = 4.0 + 0.2 * aprism_gauss();
    // what sensor 1 measures at t_s, in frame(t_s)
    const double dx = fx - ex, dy = fy - ey;
    const double mx = std::cos(th) * dx + std::sin(th) * dy, my = -std::sin(th) * dx + std::cos(th) * dy;
    float ox, oy;
    Aprism_DC_Deskew_Apply(1, (float)mx, (float)my, 0.0F, 0.0F, 1U, ox, oy);
    s_raw += std::hypot(mx - fx, my - fy); s_cor += std::hypot(ox - fx, oy - fy);
    // vehicle moving at (26, 1.5) m/s over ground (ego frame axes at t_f), position at t_f = (fx, 1.0)
    const double tvx = 26.0, tvy = 1.5, px = fx, py = 1.0;
    const double qx = px + tvx * DT - ex, qy = py + tvy * DT - ey;          // world motion, then into frame(t_s)
    const double nx = std::cos(th) * qx + std::sin(th) * qy, ny = -std::sin(th) * qx + std::cos(th) * qy;
    Aprism_DC_Deskew_Apply(1, (float)nx, (float)ny, (float)(tvx - V), (float)tvy, 0U, ox, oy);
    m_raw += std::hypot(nx - px, ny - py); m_cor += std::hypot(ox - px, oy - py);
    ++n;
  }
  float ox, oy;
  const double stale = Aprism_DC_Deskew_Apply(2, 10.0F, 2.0F, 0.0F, 0.0F, 1U, ox, oy) == 0U && ox == 10.0F && oy == 2.0F;
  return {s_raw / n, s_cor / n, m_raw / n, m_cor / n, stale, n};
}

// ---------------------------------------------------------------- 5. ghost pairing -----------
struct GhostRes { double tp_old, tp_new, fp_geom_only, fp_guarded, tp_guarded; int scans; };
static GhostRes run_ghost() {
  // Guardrail: line y = D (n = (0,1), d = D) in the vehicle frame. A real vehicle S drives in
  // the next lane; its multipath ghost G appears mirrored behind the rail. A second REAL
  // vehicle C drives on the far side of the rail close to where a ghost could be (the
  // mis-association hazard), with a different speed.
  const float D = 5.5F, NX = 0.0F, NY = 1.0F;
  const int SCANS = 4000;
  long tp_old = 0, tp_new = 0, fp_geom = 0, fp_guard = 0, tp_guard = 0;
  uint8_t seen[8] = {0};
  for (int k = 0; k < SCANS; ++k) {
    const float sx = 15.0F + 45.0F * (float)aprism_uni(), sy = 1.5F + 2.0F * (float)aprism_uni();
    const float svx = 4.0F + 2.0F * (float)aprism_gauss(), svy = 0.2F * (float)aprism_gauss();
    // true ghost: mirror image, mirrored velocity, measurement noise 0.25 m / 0.15 m/s
    const float gx = sx + 0.25F * (float)aprism_gauss();
    const float gy = (2.0F * D - sy) + 0.25F * (float)aprism_gauss();
    const float gvx = svx, gvy = -svy;
    // real vehicle beyond the rail, near the mirror position, different speed
    const float cx = sx + 0.6F * (float)aprism_gauss(), cy = (2.0F * D - sy) + 0.6F * (float)aprism_gauss();
    const float cvx = svx + (aprism_uni() < 0.5 ? -1.0F : 1.0F) * (3.0F + 3.0F * (float)aprism_uni()), cvy = 0.0F;
    // geometry tests
    const bool old_g = Aprism_Rank1_Residual(gx, gy, sx, sy, NX, NY, D) <= APRISM_OT_RANK1_TOL;
    const bool new_g = Aprism_Mirror_Residual(gx, gy, sx, sy, NX, NY, D) <= APRISM_OT_RANK1_TOL;
    const bool new_c = Aprism_Mirror_Residual(cx, cy, sx, sy, NX, NY, D) <= APRISM_OT_RANK1_TOL;
    tp_old += old_g; tp_new += new_g; fp_geom += new_c;
    // guard: Doppler consistency against the MIRRORED source velocity along the candidate's
    // line of sight, plus two-scan confirmation (each pair observed on two consecutive scans)
    auto doppler_ok = [&](float px, float py, float vx, float vy) {
      const float r = std::sqrt(px * px + py * py), ux = px / r, uy = py / r;
      const float vr_meas = ux * vx + uy * vy + 0.15F * (float)aprism_gauss();
      return Aprism_Doppler_Gate(vr_meas, ux, uy, svx, -svy, 0.15F, 0.05F);
    };
    for (int rep = 0; rep < 2; ++rep) {                 // two consecutive scans of the same pair
      const bool gg = new_g && doppler_ok(gx, gy, gvx, gvy);
      const bool gc = new_c && doppler_ok(cx, cy, cvx, cvy);
      const int cg = Aprism_Confirm_Update(seen, 0, 8, gg);
      const int cc = Aprism_Confirm_Update(seen, 1, 8, gc);
      if (rep == 1) { tp_guard += cg; fp_guard += cc; }
    }
    seen[0] = seen[1] = 0;
  }
  return {(double)tp_old / SCANS, (double)tp_new / SCANS, (double)fp_geom / SCANS, (double)fp_guard / SCANS,
          (double)tp_guard / SCANS, SCANS};
}

int main(int argc, char **argv) {
  const CfarRes c = run_cfar();
  const CdcRes d = run_cdc();
  const SeedRes s = run_seed();
  const DeskewRes k = run_deskew();
  const GhostRes g = run_ghost();

  // 1. CFAR: exclusion must recover the masked weak target without raising the false-alarm rate
  APRISM_CHECK(c.pd_occ > c.pd_base + 0.15);
  APRISM_CHECK(c.pfa_occ < 3e-3 && c.pfa_base < 3e-3);
  APRISM_CHECK(c.pfa_near_occ < 5e-3);
  // 2. CDC
  APRISM_CHECK(d.deterministic && d.perm_invariant && d.tie_stable);
  APRISM_CHECK(d.kept_near_strong == d.n_near_strong);
  // 3. seed
  APRISM_CHECK(s.no_header_unseeded && s.qf0_ignored && s.out_of_range_rejected && s.valid_accepted && s.bad_does_not_clear_good);
  // 4. deskew
  APRISM_CHECK(k.static_raw > 0.3 && k.static_corr < 0.02);
  APRISM_CHECK(k.moving_raw > 0.1 && k.moving_corr < 0.02);
  APRISM_CHECK(k.stale_passthrough == 1.0);
  // 5. ghost
  APRISM_CHECK(g.tp_new > 0.95);
  APRISM_CHECK(g.tp_old < 0.05);                 // documents the defect in the original residual
  APRISM_CHECK(g.fp_guarded < 0.25 * g.fp_geom_only);
  APRISM_CHECK(g.tp_guarded > 0.85);

  FILE *fh = std::fopen(argc > 1 ? argv[1] : "stream_e2e_metrics.json", "w");
  if (fh) {
    std::fprintf(fh,
      "{\n \"data\": \"synthetic host harness, deterministic xorshift64 seed, not vehicle data\",\n"
      " \"cfar\": {\"frames\": %ld, \"pfa_design\": 0.001, \"weak_snr_db\": 15, \"strong_snr_db\": 30, \"pd_weak_baseline_ca\": %.4f, \"pd_weak_occupancy_aware\": %.4f, \"pfa_far_baseline\": %.5f, \"pfa_far_occupancy_aware\": %.5f, \"pfa_beside_track_baseline\": %.5f, \"pfa_beside_track_occupancy_aware\": %.5f},\n"
      " \"cdc\": {\"records\": %d, \"cap\": %d, \"near_strong_records\": %d, \"near_strong_kept\": %d, \"deterministic\": %d, \"permutation_invariant\": %d, \"ties_keep_input_order\": %d},\n"
      " \"seed\": {\"no_header_unseeded\": %d, \"qf0_ignored\": %d, \"out_of_range_rejected\": %d, \"valid_accepted\": %d, \"later_invalid_keeps_latched\": %d},\n"
      " \"deskew\": {\"n\": %d, \"dt_ms\": 25, \"ego_speed_mps\": 20, \"yaw_rate_radps\": 0.12, \"static_err_raw_m\": %.4f, \"static_err_corrected_m\": %.5f, \"moving_err_raw_m\": %.4f, \"moving_err_corrected_m\": %.5f, \"stale_dt_passthrough\": %d},\n"
      " \"ghost\": {\"scans\": %d, \"true_pair_accept_original_residual\": %.4f, \"true_pair_accept_mirror_residual\": %.4f, \"real_vehicle_misassoc_geometry_only\": %.4f, \"real_vehicle_misassoc_with_guard\": %.4f, \"true_pair_confirmed_with_guard\": %.4f}\n}\n",
      c.n_frames, c.pd_base, c.pd_occ, c.pfa_base, c.pfa_occ, c.pfa_near_base, c.pfa_near_occ,
      d.n, d.k, d.n_near_strong, d.kept_near_strong, d.deterministic, d.perm_invariant, d.tie_stable,
      s.no_header_unseeded, s.qf0_ignored, s.out_of_range_rejected, s.valid_accepted, s.bad_does_not_clear_good,
      k.n, k.static_raw, k.static_corr, k.moving_raw, k.moving_corr, (int)k.stale_passthrough,
      g.scans, g.tp_old, g.tp_new, g.fp_geom_only, g.fp_guarded, g.tp_guarded);
    std::fclose(fh);
  }
  std::printf("cfar  pd weak: CA %.3f -> occupancy-aware %.3f | pfa far %.5f -> %.5f | pfa beside track %.5f -> %.5f\n",
              c.pd_base, c.pd_occ, c.pfa_base, c.pfa_occ, c.pfa_near_base, c.pfa_near_occ);
  std::printf("cdc   kept %d/%d near-strong of cap %d | det %d perm %d tie %d\n", d.kept_near_strong, d.n_near_strong, d.k, d.deterministic, d.perm_invariant, d.tie_stable);
  std::printf("seed  %d %d %d %d %d\n", s.no_header_unseeded, s.qf0_ignored, s.out_of_range_rejected, s.valid_accepted, s.bad_does_not_clear_good);
  std::printf("deskew static %.3f m -> %.4f m | moving %.3f m -> %.4f m\n", k.static_raw, k.static_corr, k.moving_raw, k.moving_corr);
  std::printf("ghost true pair accepted: original %.3f, mirror %.3f | misassoc: geometry only %.3f, guarded %.3f | confirmed %.3f\n",
              g.tp_old, g.tp_new, g.fp_geom_only, g.fp_guarded, g.tp_guarded);
  std::printf("%s test_stream_e2e (%d failures)\n", aprism_fail ? "FAIL" : "PASS", aprism_fail);
  return aprism_fail ? 1 : 0;
}
