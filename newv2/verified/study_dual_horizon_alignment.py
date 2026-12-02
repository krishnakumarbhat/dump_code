#!/usr/bin/env python3
"""Study A: 100-seed dual-horizon alignment convergence (synthetic simulation).

Protocol: newv2/verified/STUDIES_REPRODUCTION.md section 0.1, which takes the
scenario from newv2/_withdrawn_unverified/Newfolder2_Paper1_ArXiv_Extended.pdf
section 7.1 (scalar race, 1.2 deg offset, 7 eligible + 3 other frames per block,
0.1 deg first-entry tolerance, 400-frame horizon, configurations F1/F2/F3).

The gain schedule and the lock detector are the repository's C functions
DaDualHorizonGain / DaLockDetect (software/bbe32/dyn_alignment/ghost_calib.c),
compiled with host gcc and called through ctypes. The scalar recursion around
them is the manuscript's equation (2); the production alignment filter is inside
the vendor DABB library and is NOT exercised here.

Usage:
  python3 study_dual_horizon_alignment.py            # run, write JSON, print table
  python3 study_dual_horizon_alignment.py --verify   # rerun and compare with stored JSON
  python3 study_dual_horizon_alignment.py --out FILE
"""
from __future__ import annotations

import argparse
import ctypes
import math
import subprocess
import sys
import tempfile
from pathlib import Path

import study_common as C
import numpy as np

HERE = Path(__file__).resolve().parent
GHOST_CALIB_C = (C.REPO_ROOT / "research" / "Core_Radar_Gen8_iND13400" / "software" / "bbe32"
                 / "dyn_alignment" / "ghost_calib.c")
DEFAULT_OUT = HERE / "study_dual_horizon_alignment_metrics.json"

SEEDS = list(range(100))
N_FRAMES = 400
BLOCK = 10

# (Kf, Ks, alpha). F3 equals the firmware defaults APRISM_DA_K_FAST/K_SLOW/ALPHA.
CONFIGS = {
    "F1": (0.15, 0.004, 0.05),
    "F2": (0.05, 0.0025, 0.08),
    "F3": (0.05, 0.0025, 0.10),
    "slow_Ks0.004": (0.0, 0.004, 0.0),
    "slow_Ks0.0025": (0.0, 0.0025, 0.0),
}
PAIRS = [("F1", "slow_Ks0.004"), ("F1", "slow_Ks0.0025"),
         ("F2", "slow_Ks0.0025"), ("F3", "slow_Ks0.0025")]

BASE = {
    "true_offset_deg": 1.2,
    "initial_estimate_deg": 0.0,
    "sigma_eligible_deg": 0.3,
    "sigma_other_deg": 1.5,
    "eligible_per_block": 7,
    "block_frames": BLOCK,
    "eligible_placement": "first",      # assumed
    "tolerance_deg": 0.1,
    "horizon_frames": N_FRAMES,
    "rejected_frame_policy": "slow_update",
    "exponent_starts_at": 1,
    "persistent_lock_need": 10,
}

CLAIM = {"F1_mean_100_seed": 41.14, "F1_mean_10_seed": 46.2, "censor_cap": 400,
         "F1_tolerance_rel": 0.10}


# --------------------------------------------------------------------------
# Repository C kernels
# --------------------------------------------------------------------------
def load_c_library():
    """Build ghost_calib.c as a shared object with host gcc. None if impossible."""
    try:
        tmp = Path(tempfile.mkdtemp(prefix="aprism_study_"))
        so = tmp / "libghost_calib.so"
        subprocess.run(["gcc", "-std=c99", "-O1", "-shared", "-fPIC", "-I", str(GHOST_CALIB_C.parent),
                        str(GHOST_CALIB_C), "-o", str(so), "-lm"], check=True, capture_output=True)
        lib = ctypes.CDLL(str(so))
        lib.DaDualHorizonGain.restype = ctypes.c_float
        lib.DaDualHorizonGain.argtypes = [ctypes.c_float, ctypes.c_float, ctypes.c_float, ctypes.c_int32]
        lib.DaLockDetect.restype = ctypes.c_bool
        lib.DaLockDetect.argtypes = [ctypes.c_float, ctypes.c_float,
                                     ctypes.POINTER(ctypes.c_int32), ctypes.c_int32]
        return lib
    except Exception:
        return None


def gain_mirror(kf: float, ks: float, alpha: float, n: int) -> float:
    """Line-for-line float32 mirror of DaDualHorizonGain."""
    if n < 0:
        n = 0
    f = np.float32
    return float(f(kf) * np.exp(f(-f(alpha)) * f(n), dtype=np.float32) + f(ks))


def lock_mirror(err: float, tol: float, hold: int, need: int):
    """Mirror of DaLockDetect (float32 compare, <=)."""
    e = np.float32(abs(np.float32(err)))
    hold = hold + 1 if e <= np.float32(tol) else 0
    return hold >= need, hold


def gain_table(lib, kf, ks, alpha):
    """g[n] for n = 0..N_FRAMES from the C function (or the mirror if no gcc)."""
    if lib is not None:
        return np.array([lib.DaDualHorizonGain(kf, ks, alpha, n) for n in range(N_FRAMES + 1)],
                        dtype=np.float64)
    return np.array([gain_mirror(kf, ks, alpha, n) for n in range(N_FRAMES + 1)], dtype=np.float64)


# --------------------------------------------------------------------------
# Scenario
# --------------------------------------------------------------------------
def unit_noise() -> np.ndarray:
    """One standard-normal row of 400 per seed; shared by every arm and scenario."""
    return np.stack([np.random.default_rng(s).standard_normal(N_FRAMES) for s in SEEDS])


def eligibility(p: dict) -> np.ndarray:
    """Boolean [seeds, frames] eligibility pattern."""
    ne = p["eligible_per_block"]
    k = np.arange(N_FRAMES)
    if p["eligible_placement"] == "first":
        a = (k % BLOCK) < ne
        return np.tile(a, (len(SEEDS), 1))
    if p["eligible_placement"] == "last":
        a = (k % BLOCK) >= (BLOCK - ne)
        return np.tile(a, (len(SEEDS), 1))
    if p["eligible_placement"] == "random":
        out = np.zeros((len(SEEDS), N_FRAMES), dtype=bool)
        for i, s in enumerate(SEEDS):
            rng = np.random.default_rng([s, 7])      # separate stream: noise draws unchanged
            for b in range(N_FRAMES // BLOCK):
                out[i, b * BLOCK + rng.permutation(BLOCK)[:ne]] = True
        return out
    raise ValueError(p["eligible_placement"])


def simulate(lib, cfg, p: dict, eps: np.ndarray, want_trace: bool = False):
    """Run one arm over all seeds. Returns first entry per seed (0 = censored)."""
    kf, ks, alpha = cfg
    gt = gain_table(lib, kf, ks, alpha)
    g_slow = float(np.float32(ks))
    a = eligibility(p)
    sig = np.where(a, p["sigma_eligible_deg"], p["sigma_other_deg"])
    z = p["true_offset_deg"] + sig * eps
    ncount = np.cumsum(a, axis=1)                     # N_k, inclusive
    nidx = ncount if p["exponent_starts_at"] == 1 else np.maximum(ncount - 1, 0)
    g_inelig = g_slow if p["rejected_frame_policy"] == "slow_update" else 0.0
    g = np.where(a, gt[nidx], g_inelig)
    th = np.full(len(SEEDS), p["initial_estimate_deg"])
    err = np.empty((len(SEEDS), N_FRAMES))
    for k in range(N_FRAMES):
        th = th + g[:, k] * (z[:, k] - th)
        err[:, k] = th - p["true_offset_deg"]
    inside = np.abs(err) < p["tolerance_deg"]
    first = np.where(inside.any(axis=1), inside.argmax(axis=1) + 1, 0)
    if want_trace:
        return first, err
    return first


def persistent_lock(lib, err: np.ndarray, tol: float, need: int):
    """First frame with `need` consecutive in-tolerance frames, by C DaLockDetect.

    Also runs the Python mirror and reports whether the two agree on every call.
    """
    out = np.zeros(err.shape[0], dtype=int)
    agree = True
    for i in range(err.shape[0]):
        hold_c = ctypes.c_int32(0)
        hold_m = 0
        for k in range(err.shape[1]):
            lm, hold_m = lock_mirror(err[i, k], tol, hold_m, need)
            if lib is not None:
                lc = bool(lib.DaLockDetect(float(err[i, k]), tol, ctypes.byref(hold_c), need))
                agree = agree and (lc == lm) and (hold_c.value == hold_m)
            else:
                lc = lm
            if lc and out[i] == 0:
                out[i] = k + 1
    return out, agree


def arm_stats(first: np.ndarray, cap: int) -> dict:
    unc = first[first > 0]
    capped = np.where(first > 0, first, cap).astype(float)
    with_inf = np.where(first > 0, first.astype(float), np.inf)
    med = float(np.median(with_inf))
    out = {
        "n_seeds": int(first.size),
        "censored": int((first == 0).sum()),
        "first_entry_uncensored": C.summarize(unc),
        "median_all_runs_censored_as_inf": None if math.isinf(med) else C.r(med),
        "restricted_mean_cap_lower_bound": C.r(capped.mean()),
        "per_seed_first_entry_0_is_censored": [int(v) for v in first],
    }
    return out


def paired_stats(fast: np.ndarray, slow: np.ndarray, cap: int) -> dict:
    f = np.where(fast > 0, fast, cap).astype(float)
    s = np.where(slow > 0, slow, cap).astype(float)
    d = s - f
    n_pos = int((d > 0).sum())
    n_neg = int((d < 0).sum())
    return {
        "difference": "slow minus fast first entry, censored runs entered at the cap (lower bound when only slow is censored)",
        "fast_earlier": n_pos, "slow_earlier": n_neg, "ties": int((d == 0).sum()),
        "both_censored": int(((fast == 0) & (slow == 0)).sum()),
        "diff_frames": C.summarize(d),
        "sign_test_p_two_sided": float("%.3g" % C.sign_test_p(n_pos, n_neg)),
    }


def noiseless_first_entry(lib, cfg, p: dict):
    first = simulate(lib, cfg, p, np.zeros((len(SEEDS), N_FRAMES)))
    return int(first[0])


def c_parity(lib) -> dict:
    if lib is None:
        return {"c_library": "NOT BUILT (gcc unavailable); Python mirror used",
                "gain_source": "python float32 mirror"}
    worst = 0.0
    n_cmp = 0
    n_bit = 0
    for kf, ks, alpha in CONFIGS.values():
        for n in range(-1, N_FRAMES + 1):
            c = float(lib.DaDualHorizonGain(kf, ks, alpha, n))
            m = gain_mirror(kf, ks, alpha, n)
            worst = max(worst, abs(c - m))
            n_cmp += 1
            n_bit += int(c == m)
    return {"c_library": "ghost_calib.c built with host gcc -std=c99 -O1 (PC build, not Xtensa)",
            "c_source_sha256": C.sha256_file(GHOST_CALIB_C),
            "gain_source": "C DaDualHorizonGain via ctypes",
            "gain_vectors_compared": n_cmp,
            "gain_mirror_bit_identical": n_bit,
            "gain_mirror_max_abs_diff": float("%.3g" % worst)}


SENSITIVITY = [
    ("sigma_eligible_deg", [0.15, 0.3, 0.6]),
    ("sigma_other_deg", [0.75, 1.5, 3.0]),
    ("tolerance_deg", [0.05, 0.1, 0.2]),
    ("true_offset_deg", [0.6, 1.2, 2.4]),
    ("eligible_per_block", [5, 7, 10]),
    ("eligible_placement", ["first", "last", "random"]),
    ("rejected_frame_policy", ["slow_update", "skip"]),
    ("exponent_starts_at", [1, 0]),
]


def run() -> dict:
    lib = load_c_library()
    eps = unit_noise()
    cap = N_FRAMES
    parity = c_parity(lib)

    # ---- primary ----
    primary, firsts, traces = {}, {}, {}
    lock_agree = True
    for name, cfg in CONFIGS.items():
        first, err = simulate(lib, cfg, BASE, eps, want_trace=True)
        firsts[name], traces[name] = first, err
        st = arm_stats(first, cap)
        st["config_Kf_Ks_alpha"] = list(cfg)
        st["noiseless_first_entry_0_is_never"] = noiseless_first_entry(lib, cfg, BASE)
        st["final_abs_error_deg_at_400"] = C.summarize(np.abs(err[:, -1]))
        # secondary: persistent lock and departures
        pl, agree = persistent_lock(lib, err, BASE["tolerance_deg"], BASE["persistent_lock_need"])
        lock_agree = lock_agree and agree
        inside = np.abs(err) < BASE["tolerance_deg"]
        left = 0
        for i in range(len(SEEDS)):
            if first[i] > 0 and (~inside[i, first[i] - 1:]).any():
                left += 1
        st["secondary_persistent_lock"] = {
            "definition": "first frame with 10 consecutive frames |error| <= tol (C DaLockDetect on true error)",
            "never_locked": int((pl == 0).sum()),
            "lock_frame_when_locked": C.summarize(pl[pl > 0]),
            "runs_leaving_tolerance_after_first_entry": left,
        }
        primary[name] = st
    parity["lock_detect_c_equals_mirror_on_all_primary_calls"] = bool(lock_agree)
    parity["lock_detect_calls_compared"] = len(CONFIGS) * len(SEEDS) * N_FRAMES if lib is not None else 0

    paired = {f"{a}_vs_{b}": paired_stats(firsts[a], firsts[b], cap) for a, b in PAIRS}

    # ---- ten-seed claim ----
    f1 = firsts["F1"]
    f1c = np.where(f1 > 0, f1, cap).astype(float)
    rng = np.random.default_rng(C.BOOTSTRAP_SEED + 1)
    sub = np.array([f1c[rng.permutation(len(SEEDS))[:10]].mean() for _ in range(C.BOOTSTRAP_RESAMPLES)])
    lo, hi = np.percentile(sub, [2.5, 97.5])
    ten = {
        "seeds_0_to_9_mean": C.r(f1c[:10].mean()),
        "seeds_0_to_9_values": [int(v) for v in f1[:10]],
        "disjoint_decile_means": [C.r(f1c[i:i + 10].mean()) for i in range(0, 100, 10)],
        "ten_seed_mean_central95_range": [C.r(lo), C.r(hi)],
        "claimed_ten_seed_mean": CLAIM["F1_mean_10_seed"],
        "claimed_value_inside_range": bool(lo <= CLAIM["F1_mean_10_seed"] <= hi),
    }

    # ---- sensitivity ----
    sens = []
    for key, values in SENSITIVITY:
        for v in values:
            p = dict(BASE)
            p[key] = v
            row = {"parameter": key, "value": v, "is_protocol_value": bool(BASE[key] == v)}
            for name in ("F1", "F3", "slow_Ks0.004", "slow_Ks0.0025"):
                first = simulate(lib, CONFIGS[name], p, eps)
                unc = first[first > 0]
                row[name] = {
                    "censored": int((first == 0).sum()),
                    "mean_uncensored": C.r(unc.mean()) if unc.size else None,
                    "mean_ci95": C.bootstrap_ci(unc, np.mean) if unc.size else [None, None],
                    "median_uncensored": C.r(np.median(unc)) if unc.size else None,
                }
            sens.append(row)

    # ---- verdict (rule fixed in STUDIES_REPRODUCTION.md 0.1) ----
    m_f1 = primary["F1"]["first_entry_uncensored"]["mean"]
    lo_ok = CLAIM["F1_mean_100_seed"] * (1 - CLAIM["F1_tolerance_rel"])
    hi_ok = CLAIM["F1_mean_100_seed"] * (1 + CLAIM["F1_tolerance_rel"])
    others_cens = all(primary[n]["censored"] >= 95 for n in ("F2", "F3", "slow_Ks0.004", "slow_Ks0.0025"))
    f1_all = primary["F1"]["censored"] == 0
    f1_in = lo_ok <= m_f1 <= hi_ok
    f1_beats = paired["F1_vs_slow_Ks0.004"]["fast_earlier"] >= 95
    if f1_all and f1_in and others_cens:
        verdict = "reproduced"
    elif primary["F1"]["censored"] <= 5 and f1_beats and primary["F2"]["censored"] >= 50 \
            and primary["F3"]["censored"] >= 50:
        verdict = "qualitatively supported, numbers differ"
    else:
        verdict = "not reproduced"
    verdict_block = {
        "claim": "F1 mean first entry 41.14 frames (100 seeds), 46.2 (10 seeds); slow baseline and F2/F3 censored at 400",
        "verdict": verdict,
        "rule": "reproduced iff F1 censored == 0 and mean within 10% of 41.14 and F2/F3/slow censored >= 95/100",
        "accepted_F1_mean_range": [C.r(lo_ok), C.r(hi_ok)],
        "F1_mean": m_f1,
        "F1_mean_ci95": primary["F1"]["first_entry_uncensored"]["mean_ci95"],
        "F1_censored": primary["F1"]["censored"],
        "F1_mean_in_range": bool(f1_in),
        "F2_F3_slow_censored_at_least_95": bool(others_cens),
        "ten_seed_46.2_consistent": ten["claimed_value_inside_range"],
        "scope": ("scalar simulation of the manuscript recursion around the repository C gain function; "
                  "'400 frames' is a censoring cap, not a measured baseline convergence time; "
                  "F3 is the firmware default parameter set; first entry is not persistent lock"),
    }

    params = dict(BASE)
    params["configs_Kf_Ks_alpha"] = {k: list(v) for k, v in CONFIGS.items()}
    return {
        "provenance": C.provenance(__file__, SEEDS, params, {
            "study": "A: dual-horizon alignment first-entry convergence, 100 paired seeds",
            "protocol": "newv2/verified/STUDIES_REPRODUCTION.md section 0.1",
            "protocol_source_document": "newv2/_withdrawn_unverified/Newfolder2_Paper1_ArXiv_Extended.pdf section 7.1, Table 1",
            "implementation": ("gain and lock detector: repository C (ghost_calib.c) through ctypes; "
                               "scalar recursion: manuscript eq. (2), written here; "
                               "vendor DABB alignment filter not exercised"),
        }),
        "c_parity": parity,
        "claim": CLAIM,
        "primary": primary,
        "paired": paired,
        "ten_seed": ten,
        "sensitivity": sens,
        "verdict": verdict_block,
    }


def print_table(res: dict) -> None:
    print("Study A: dual-horizon alignment, 100 paired seeds  [synthetic simulation, not vehicle data]")
    print("gain source:", res["c_parity"]["gain_source"])
    print(f"{'arm':<14}{'Kf':>6}{'Ks':>8}{'alpha':>6}{'cens':>6}{'mean':>8}{'95% CI':>18}{'median':>8}{'IQR':>12}{'noiseless':>10}")
    for name, st in res["primary"].items():
        kf, ks, al = st["config_Kf_Ks_alpha"]
        s = st["first_entry_uncensored"]
        if s.get("n", 0):
            ci = "[%.1f, %.1f]" % tuple(s["mean_ci95"])
            print(f"{name:<14}{kf:>6}{ks:>8}{al:>6}{st['censored']:>6}{s['mean']:>8.2f}{ci:>18}{s['median']:>8.1f}"
                  f"{'%g-%g' % (s['q25'], s['q75']):>12}{st['noiseless_first_entry_0_is_never']:>10}")
        else:
            print(f"{name:<14}{kf:>6}{ks:>8}{al:>6}{st['censored']:>6}{'-':>8}{'-':>18}{'-':>8}{'-':>12}"
                  f"{st['noiseless_first_entry_0_is_never']:>10}")
    for k, v in res["paired"].items():
        print(f"paired {k}: fast earlier {v['fast_earlier']}/100, median diff {v['diff_frames']['median']} frames, "
              f"sign p={v['sign_test_p_two_sided']}")
    t = res["ten_seed"]
    print(f"ten-seed: seeds 0-9 mean {t['seeds_0_to_9_mean']}, 95% range of 10-seed means {t['ten_seed_mean_central95_range']}, "
          f"claimed 46.2 inside: {t['claimed_value_inside_range']}")
    print("VERDICT:", res["verdict"]["verdict"], "| F1 mean", res["verdict"]["F1_mean"], res["verdict"]["F1_mean_ci95"],
          "vs claimed 41.14")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--verify", action="store_true")
    a = ap.parse_args()
    res = run()
    if a.verify:
        ok = C.verify_against(Path(a.out), res)
        print("VERIFY", "OK: fresh run equals" if ok else "MISMATCH against", a.out)
        return 0 if ok else 1
    C.write_json(Path(a.out), res)
    print_table(res)
    print("wrote", a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
