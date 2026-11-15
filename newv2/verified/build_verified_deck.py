"""Builds APRISM_Verified_Review.pptx from the host-harness metrics and the verified figures.
Every number on a slide is read from stream_e2e_metrics.json; nothing is typed in by hand.
Needs python-pptx (pure Python; `pip install python-pptx`, or put an unpacked wheel on PYTHONPATH)."""
import json, os, sys
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt

HERE = os.path.dirname(os.path.abspath(__file__))
M = json.load(open(os.path.join(HERE, "..", "..", "research", "Core_Radar_Gen8_iND13400",
                                "aprism_host_tests", "stream_e2e_metrics.json")))
INK, MUTED, BLUE = RGBColor(0x1b, 0x25, 0x30), RGBColor(0x5b, 0x65, 0x70), RGBColor(0x2a, 0x78, 0xd6)
prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)


def text(slide, x, y, w, h, lines, size=18, bold=False, color=INK):
    tf = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h)).text_frame
    tf.word_wrap = True
    for i, ln in enumerate(lines if isinstance(lines, list) else [lines]):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.text = ln
        p.space_after = Pt(8)
        for r in p.runs:
            r.font.size, r.font.bold, r.font.color.rgb, r.font.name = Pt(size), bold, color, "Calibri"


def slide(title, bullets=None, fig=None, note="Synthetic host harness on a PC. Not a firmware build, not vehicle data."):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    text(s, 0.6, 0.4, 12.1, 0.9, title, size=30, bold=True)
    if fig:
        s.shapes.add_picture(os.path.join(HERE, fig), Inches(0.6), Inches(2.0), width=Inches(7.6))
        if bullets:
            text(s, 8.5, 2.0, 4.3, 4.6, bullets, size=16)
    elif bullets:
        text(s, 0.6, 2.0, 12.1, 4.6, bullets, size=20)
    text(s, 0.6, 6.85, 12.1, 0.4, note, size=11, color=MUTED)
    return s


c, d, g, k, sd = M["cfar"], M["deskew"], M["ghost"], M["cdc"], M["seed"]
slide("A-PRISM: what is verified, and what is not", [
    "Verified on a PC: 8 host tests pass, including an end-to-end synthetic stream test of five modules and a tracker-feed test for the CFAR occupancy mask.",
    "Not verified: anything on firmware or on a vehicle. No Xtensa build, no SIL run, no recorded logs were available.",
    "Withdrawn: the \"155 fleet scans\" chart and every headline accuracy number from earlier drafts. They had no traceable source.",
    "Three code defects were found and fixed this week; each is on a later slide.",
], note="Source of every number in this deck: aprism_host_tests/stream_e2e_metrics.json")
slide("Occupancy-aware CFAR recovers a masked weak target", [
    f"Weak-target detection: {c['pd_weak_baseline_ca']:.3f} with cell averaging, {c['pd_weak_occupancy_aware']:.3f} with tracked cells excluded from the reference window.",
    f"False-alarm rate far from the track is unchanged: {c['pfa_far_occupancy_aware']:.1e} against a design value of {c['pfa_design']:.0e}.",
    "The mask comes from a track prediction with a one-cell error. It holds no information about the weak target.",
    "Open: the tracker-side call that fills the mask on firmware is not placed yet.",
], fig="fig_cfar_exclusion.png")
slide("Deskew now corrects position and leaves timestamps alone", [
    f"Stationary scatterers: {d['static_err_raw_m'] * 100:.0f} cm error uncorrected, {d['static_err_corrected_m'] * 1000:.1f} mm corrected.",
    f"Moving vehicle: {d['moving_err_raw_m'] * 100:.0f} cm uncorrected, {d['moving_err_corrected_m'] * 1000:.1f} mm corrected.",
    "Defect fixed: an earlier change replaced each partner sensor's measured mid-dwell timestamp with the core time. The measured timestamp is restored.",
    "The correction is exposed through a sidecar; no fusion code consumes it yet.",
], fig="fig_deskew.png")
slide("Ghost pairing: the pair test had the wrong geometry", [
    f"The original residual accepted {g['true_pair_accept_original_residual']:.3f} of true ghost pairs; the corrected mirror residual accepts {g['true_pair_accept_mirror_residual']:.3f}.",
    f"A real vehicle near the mirror position passes geometry alone in {g['real_vehicle_misassoc_geometry_only']:.2f} of scans.",
    f"With the Doppler gate and two-scan confirmation that falls to {g['real_vehicle_misassoc_with_guard']:.3f}, and {g['true_pair_confirmed_with_guard']:.3f} of true pairs are still confirmed.",
    "The synthetic vehicle differs in speed by 3 m/s or more. A same-speed vehicle would pass the guard; that case needs real logs.",
], fig="fig_ghost_pairing.png")
slide("CDC packing and the alignment seed", [
    f"CDC top-K: all {k['near_strong_kept']} of {k['near_strong_records']} near, strong records kept under a cap of {k['cap']} from {k['records']}.",
    "Result is identical on repeat runs, does not depend on input order, and equal scores keep input order.",
    "Known limit: inside one range bin the range term is constant, so the firmware call sorts by amplitude only.",
    "Alignment seed: a header with quality flag 0 or out-of-range angles is rejected; with no valid header the run is unseeded.",
    "Defect fixed: the hard-coded fallback seed taken from one log is removed.",
], fig="fig_cdc_topk.png")
slide("What is needed before any performance claim", [
    "1. Build on the team network with one flag at a time and run the same recorded scenes with the flag off and on.",
    "2. Ground truth (lidar, RTK or the labelled tracker set) for detection, tracking and alignment metrics with confidence intervals.",
    "3. Firmware call site for the tracker-side occupancy feed (aprism_occ_feed.c is host-tested only); a consumer for the deskew sidecar.",
    "4. Alignment fast-lock needs a gain or seed input from the DABB library owner. It is not implemented today.",
    "5. Ghost guard on real multipath scenes, including same-speed traffic beyond the rail.",
], note="Full claim ledger: research/Core_Radar_Gen8_iND13400/UNVERIFIED_CLAIMS.md")
out = os.path.join(HERE, "APRISM_Verified_Review.pptx")
prs.save(out)
print("wrote", out, len(prs.slides._sldIdLst), "slides")
