#!/usr/bin/env python3
"""Shared statistics and provenance helpers for the two A-PRISM study scripts.

Pure Python + numpy. Deterministic: every random number comes from
numpy.random.default_rng(<explicit seed>); nothing reads the clock.
"""
from __future__ import annotations

import os

# Fixed, small thread count: identical results run to run, and a shared machine.
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[_v] = "1"

import hashlib
import json
import math
import subprocess
from pathlib import Path

import numpy as np

BOOTSTRAP_SEED = 20261115
BOOTSTRAP_RESAMPLES = 10000
DATA_LABEL = "synthetic simulation, not vehicle data"
REPO_ROOT = Path(__file__).resolve().parents[2]


def git_head() -> str:
    """HEAD at run time. The commit that adds a JSON is necessarily its child."""
    try:
        out = subprocess.run(["git", "-C", str(REPO_ROOT), "rev-parse", "HEAD"],
                             capture_output=True, text=True, check=True)
        return out.stdout.strip()
    except Exception:
        return "unknown"


def sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def r(x, nd: int = 6):
    """Round for the JSON so the file is stable and readable. None passes through."""
    if x is None:
        return None
    x = float(x)
    if math.isnan(x) or math.isinf(x):
        return None
    return round(x, nd)


def bootstrap_ci(values, stat=np.mean, seed: int = BOOTSTRAP_SEED,
                 resamples: int = BOOTSTRAP_RESAMPLES):
    """95% percentile bootstrap interval over whole seeds."""
    v = np.asarray(values, dtype=float)
    if v.size == 0:
        return [None, None]
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, v.size, size=(resamples, v.size))
    s = stat(v[idx], axis=1)
    lo, hi = np.percentile(s, [2.5, 97.5])
    return [r(lo), r(hi)]


def summarize(values) -> dict:
    """Mean, median, IQR and bootstrap intervals of a per-seed metric."""
    v = np.asarray(values, dtype=float)
    if v.size == 0:
        return {"n": 0}
    q25, q50, q75 = np.percentile(v, [25, 50, 75])
    return {
        "n": int(v.size),
        "mean": r(v.mean()),
        "mean_ci95": bootstrap_ci(v, np.mean),
        "median": r(q50),
        "median_ci95": bootstrap_ci(v, np.median),
        "q25": r(q25),
        "q75": r(q75),
        "min": r(v.min()),
        "max": r(v.max()),
    }


def sign_test_p(n_pos: int, n_neg: int) -> float:
    """Exact two-sided sign test (ties dropped by the caller)."""
    n = n_pos + n_neg
    if n == 0:
        return 1.0
    k = min(n_pos, n_neg)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / (2.0 ** n)
    return min(1.0, 2.0 * tail)


def provenance(script_path: str, seeds, parameters: dict, extra: dict | None = None) -> dict:
    p = Path(script_path).resolve()
    out = {
        "script": p.name,
        "script_sha256": sha256_file(p),
        "common_sha256": sha256_file(Path(__file__).resolve()),
        "git_head_at_run": git_head(),
        "git_head_note": "HEAD when the script ran; the commit that stores this JSON is a descendant",
        "data": DATA_LABEL,
        "seeds": [int(s) for s in seeds],
        "rng": "numpy.random.default_rng(seed) (PCG64)",
        "numpy_version": np.__version__,
        "bootstrap": {"seed": BOOTSTRAP_SEED, "resamples": BOOTSTRAP_RESAMPLES,
                      "interval": "95% percentile, resampling whole seeds"},
        "parameters": parameters,
    }
    if extra:
        out.update(extra)
    return out


def write_json(path: Path, obj: dict) -> None:
    Path(path).write_text(json.dumps(obj, indent=1, sort_keys=True) + "\n")


def verify_against(path: Path, obj: dict, ignore=("git_head_at_run",)) -> bool:
    """Compare a fresh run with a stored JSON, ignoring only the git HEAD field."""
    old = json.loads(Path(path).read_text())
    new = json.loads(json.dumps(obj, sort_keys=True))
    for d in (old, new):
        for k in ignore:
            d.get("provenance", {}).pop(k, None)
    return old == new
