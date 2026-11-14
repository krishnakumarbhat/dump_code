"""Figures for the Nov 19 review, drawn ONLY from the host harness output
(research/Core_Radar_Gen8_iND13400/aprism_host_tests/stream_e2e_metrics.json).
No random numbers are generated here and no number is typed in by hand."""
import json, os, sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
    HERE, "..", "..", "research", "Core_Radar_Gen8_iND13400", "aprism_host_tests", "stream_e2e_metrics.json")
M = json.load(open(SRC))
NOTE = "Synthetic host harness (deterministic seed). Not vehicle data."
BLUE, GREY, INK = "#2a78d6", "#9aa3ad", "#1b2530"
plt.rcParams.update({"font.size": 11, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.edgecolor": "#9aa3ad", "axes.labelcolor": INK, "text.color": INK,
                     "xtick.color": INK, "ytick.color": INK})


def bars(ax, labels, vals, colors, fmt, ylabel, log=False):
    b = ax.bar(labels, vals, color=colors, width=0.55)
    if log:
        ax.set_yscale("log")
    for r, v in zip(b, vals):
        ax.annotate(fmt(v), (r.get_x() + r.get_width() / 2, v), ha="center", va="bottom",
                    xytext=(0, 3), textcoords="offset points")
    ax.set_ylabel(ylabel)


def save(fig, name, title):
    fig.suptitle(title, x=0.01, ha="left", fontsize=13, fontweight="bold")
    fig.text(0.01, 0.005, NOTE, fontsize=8.5, color="#5b6570")
    fig.tight_layout(rect=(0, 0.035, 1, 0.94))
    fig.savefig(os.path.join(HERE, name), dpi=200)
    plt.close(fig)


c = M["cfar"]
fig, ax = plt.subplots(1, 2, figsize=(9, 3.8))
bars(ax[0], ["Cell-averaging", "Occupancy-aware"], [c["pd_weak_baseline_ca"], c["pd_weak_occupancy_aware"]],
     [GREY, BLUE], lambda v: f"{v:.3f}", "Detection probability, weak target")
ax[0].set_ylim(0, 1)
bars(ax[1], ["CA, far", "Occ., far", "CA, beside", "Occ., beside"],
     [c["pfa_far_baseline"], c["pfa_far_occupancy_aware"], max(c["pfa_beside_track_baseline"], 1e-6), c["pfa_beside_track_occupancy_aware"]],
     [GREY, BLUE, GREY, BLUE], lambda v: f"{v:.1e}", "False-alarm rate per cell", log=True)
ax[1].axhline(c["pfa_design"], color=INK, lw=0.8, ls="--")
ax[1].annotate("design 1e-3", (3.4, c["pfa_design"]), va="bottom", ha="right", fontsize=9)
ax[1].tick_params(axis="x", labelsize=9)
save(fig, "fig_cfar_exclusion.png",
     f"CFAR reference-cell exclusion ({c['weak_snr_db']} dB target beside a tracked {c['strong_snr_db']} dB one)")

d = M["deskew"]
fig, ax = plt.subplots(figsize=(6.4, 3.8))
bars(ax, ["Static, raw", "Static, deskewed", "Moving, raw", "Moving, deskewed"],
     [d["static_err_raw_m"], d["static_err_corrected_m"], d["moving_err_raw_m"], d["moving_err_corrected_m"]],
     [GREY, BLUE, GREY, BLUE], lambda v: f"{v * 100:.1f} cm", "Mean position error (m)", log=True)
ax.tick_params(axis="x", labelsize=9)
save(fig, "fig_deskew.png", f"Kinematic deskew, {d['dt_ms']} ms sensor offset")

g = M["ghost"]
fig, ax = plt.subplots(1, 2, figsize=(9, 3.8))
bars(ax[0], ["Original residual", "Mirror residual"],
     [g["true_pair_accept_original_residual"], g["true_pair_accept_mirror_residual"]], [GREY, BLUE],
     lambda v: f"{v:.3f}", "True ghost pairs accepted")
ax[0].set_ylim(0, 1.1)
bars(ax[1], ["Geometry only", "Doppler + 2-scan guard"],
     [g["real_vehicle_misassoc_geometry_only"], g["real_vehicle_misassoc_with_guard"]], [GREY, BLUE],
     lambda v: f"{v:.3f}", "Real vehicle paired as a ghost")
ax[1].set_ylim(0, 1.1)
save(fig, "fig_ghost_pairing.png", "Ghost/source pairing and the mis-association guard")

k = M["cdc"]
fig, ax = plt.subplots(figsize=(6.4, 3.8))
bars(ax, ["Near/strong records", "Kept under the cap"], [k["near_strong_records"], k["near_strong_kept"]],
     [GREY, BLUE], lambda v: f"{v:d}", "Records")
save(fig, "fig_cdc_topk.png", f"CDC priority packing: {k['records']} records, cap {k['cap']}")
print("wrote 4 figures from", os.path.relpath(SRC, HERE))
