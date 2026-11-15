#!/usr/bin/env python3
"""Build a claims-bounded LaTeX brief from the synthetic host-suite JSON output."""
from __future__ import annotations
import json
from pathlib import Path
import sys


def main() -> int:
    """Validate metric provenance and render the four-page source brief."""
    source = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("aprism_host_stream_e2e_metrics.json")
    data = json.loads(source.read_text())
    if data.get("data") != "synthetic host harness, deterministic xorshift64 seed, not vehicle data":
        raise SystemExit("refusing metrics without the expected synthetic-data provenance")
    required = {"cfar", "cdc", "seed", "deskew", "ghost"}
    if set(data) < required:
        raise SystemExit("metrics JSON is incomplete")
    cfar, cdc, deskew, ghost = (data[k] for k in ("cfar", "cdc", "deskew", "ghost"))
    source_tex = source.name.replace("_", r"\_")
    tex = rf'''\documentclass[10pt]{{article}}
\usepackage[margin=0.78in]{{geometry}}
\usepackage{{booktabs,tabularx,array,xcolor}}
\usepackage[T1]{{fontenc}}
\usepackage{{lmodern}}
\usepackage{{hyperref}}
\hypersetup{{colorlinks=true,linkcolor=blue,urlcolor=blue}}
\setlength{{\parskip}}{{5pt}}\setlength{{\parindent}}{{0pt}}
\begin{{document}}
{{\Large\bfseries A-PRISM Host-Kernel Technical Brief}}\\
{{\small Synthetic deterministic verification | generated from \texttt{{{source_tex}}}}}
\vspace{{8pt}}\hrule\vspace{{8pt}}
\textbf{{Evidence boundary.}} Every number in this brief is from the deterministic synthetic host harness; these results are not vehicle, fleet, firmware, or field-performance measurements. The harness explicitly records this provenance: ``{data['data']}''.

\section*{{1. Test scope and reproducibility}}
The host suite compiles and executes eight test programs using local GCC/G++: adaptive CFAR, the tracker-side occupancy feed (host-only producer contract), residual track interface, CDC priority packing, ghost calibration, association enablers, an A/B comparison, and a synthetic multi-scan stream. The stream covers occupancy-aware CFAR, deterministic priority packing, seed validation, kinematic deskew, and ghost/source association guards. The suite completed with zero failures on this run. Raw run metrics are retained in the adjacent JSON file.

The stream harness is intentionally synthetic and deterministic. It does not exercise a live F360 tracker-to-CFAR producer path, production radar data, firmware integration, sensor noise distributions, or a vehicle evaluation. Accordingly, the present results only verify the tested helper kernels and harness contracts.

\newpage
\section*{{2. CFAR and packing results}}
\begin{{tabularx}}{{\linewidth}}{{Xr}}
\toprule Metric & Observed value \\
\midrule
Synthetic frames & {cfar['frames']} \\
Designed false-alarm probability & {cfar['pfa_design']} \\
Weak-target SNR & {cfar['weak_snr_db']} dB \\
Weak detection probability, baseline CA & {cfar['pd_weak_baseline_ca']:.4f} \\
Weak detection probability, occupancy-aware & {cfar['pd_weak_occupancy_aware']:.4f} \\
Far-cell PFA, baseline / occupancy-aware & {cfar['pfa_far_baseline']:.5f} / {cfar['pfa_far_occupancy_aware']:.5f} \\
Beside-track PFA, baseline / occupancy-aware & {cfar['pfa_beside_track_baseline']:.5f} / {cfar['pfa_beside_track_occupancy_aware']:.5f} \\
CDC candidate records / cap & {cdc['records']} / {cdc['cap']} \\
Near-strong records kept & {cdc['near_strong_kept']} / {cdc['near_strong_records']} \\
Determinism / permutation invariance / tie order & {cdc['deterministic']} / {cdc['permutation_invariant']} / {cdc['ties_keep_input_order']} \\
\bottomrule
\end{{tabularx}}

These rates are finite-harness outputs, not statistically qualified estimates of field PFA or detection probability. In particular, synthetic scene construction and selected sample counts constrain external validity.

\newpage
\section*{{3. Alignment and association guard results}}
\begin{{tabularx}}{{\linewidth}}{{Xr}}
\toprule Metric & Observed value \\
\midrule
Deskew samples / time offset & {deskew['n']} / {deskew['dt_ms']} ms \\
Static error raw / corrected & {deskew['static_err_raw_m']:.4f} m / {deskew['static_err_corrected_m']:.5f} m \\
Moving-object error raw / corrected & {deskew['moving_err_raw_m']:.4f} m / {deskew['moving_err_corrected_m']:.5f} m \\
Stale-time pass-through check & {deskew['stale_dt_passthrough']} \\
Ghost scans & {ghost['scans']} \\
True-pair mirror residual & {ghost['true_pair_accept_mirror_residual']:.4f} \\
Misassociation rate, geometry only / guarded & {ghost['real_vehicle_misassoc_geometry_only']:.4f} / {ghost['real_vehicle_misassoc_with_guard']:.4f} \\
True-pair confirmation with guard & {ghost['true_pair_confirmed_with_guard']:.4f} \\
\bottomrule
\end{{tabularx}}

The checks demonstrate expected behavior on generated inputs. They do not establish an operational association accuracy, absolute positioning performance, or robustness to unmodeled traffic and sensor conditions.

\newpage
\section*{{4. Reproduction gaps and next verification gates}}
This run does \textbf{{not}} reproduce the requested 100-seed dual-horizon convergence study or the 80-seed independent-truth virtual-aperture EKF study. Their exact study protocols, inputs, and source metrics were not found in the repository review. Reported targets such as approximately 41--46 versus 400 frames and 2.86 m versus 0.28 m therefore remain unverified and are deliberately excluded from this brief.

A live tracker-side \texttt{{Aprism\_OccMark}} producer is likewise not verified: the tracker-to-CFAR mask ownership, range/Doppler bin transform, and scan lifecycle need a production interface specification. No producer call was added on assumptions alone. The stream host test exercises the CFAR consumer and synthetic occupancy kernels, not a closed loop through F360 production tracker code.

\textbf{{Required before stronger claims:}} (i) archive the two study protocols and independent truth data; (ii) reproduce them with fixed seeds and machine-readable metrics; (iii) define and verify the tracker/CFAR mask contract; (iv) run firmware-target integration tests; and (v) separately assess any vehicle/fleet dataset under an approved evaluation protocol.

\vfill\hrule\vspace{{4pt}}{{\small Source: local host-suite run on branch \texttt{{fable/aprism-verified-fixes}}. This brief is a technical record of synthetic code tests, not a claim of field validation.}}
\end{{document}}
'''
    target = Path(__file__).with_name("APRISM_Technical_Brief.tex")
    target.write_text(tex)
    print(target)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
