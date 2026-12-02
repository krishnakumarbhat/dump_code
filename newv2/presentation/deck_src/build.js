// A-PRISM review deck — run: node build.js
const pptxgen = require("pptxgenjs");
const fs = require("fs");
const sim = JSON.parse(fs.readFileSync(__dirname + "/sim.json", "utf8"));

const OUT = process.argv[2] || "APRISM_Review_Deck.pptx";
const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.333 x 7.5 in
pres.author = "Krishnakumar B. Bhat";
pres.title = "A-PRISM: faster replay start-up and ghosts as a second eye";
pres.theme = { headFontFace: "Arial", bodyFontFace: "Calibri" };

// ---------- palette ----------
const NAVY = "0B1F3A", INK = "1E293B", MUTED = "64748B", LINE = "CBD5E1";
const TEAL = "0D9488", TEAL_L = "CCFBF1", AMBER = "D97706", AMBER_L = "FEF3C7";
const CARD = "F1F5F9", WHITE = "FFFFFF", RED = "DC2626", SKY = "38BDF8";
const W = 13.333;

// ---------- layouts ----------
pres.defineSlideMaster({
  title: "CONTENT",
  background: { color: WHITE },
  objects: [
    { text: { text: "A-PRISM review  ·  simulation + host-test evidence  ·  not vehicle-validated",
      options: { x: 0.6, y: 7.0, w: 9, h: 0.3, fontSize: 10, color: MUTED, margin: 0 } } },
    { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.55, w: 12.1, h: 0.8,
      fontSize: 32, bold: true, color: INK, fontFace: "Arial", margin: 0, valign: "top", align: "left" },
      text: "" } },
  ],
  slideNumber: { x: 12.3, y: 7.0, w: 0.5, h: 0.3, fontSize: 10, color: MUTED, align: "right" },
});
pres.defineSlideMaster({ title: "DARK", background: { color: NAVY }, objects: [] });

// ---------- helpers ----------
const sh = () => ({ type: "outer", color: "000000", opacity: 0.12, blur: 6, offset: 2, angle: 90 });
function header(s, kicker, title) {
  s.addText(kicker.toUpperCase(), { x: 0.6, y: 0.22, w: 10, h: 0.3, fontSize: 12, bold: true,
    color: TEAL, charSpacing: 2, margin: 0, isTextBox: true });
  s.addText(title, { placeholder: "title" });
}
function card(s, x, y, w, h, fill = CARD, name) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.12, fill: { color: fill },
    line: { color: fill }, shadow: sh(), objectName: name });
}
function txt(s, text, o) { s.addText(text, Object.assign({ margin: 0, isTextBox: true, color: INK,
  fontSize: 16, valign: "top" }, o)); }
function badge(s, x, y, d, label, fill, color = WHITE, fs = 16) {
  s.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: fill }, line: { color: fill } });
  s.addText(label, { x, y, w: d, h: d, align: "center", valign: "middle", fontSize: fs, bold: true,
    color, margin: 0, isTextBox: true });
}
function arrowR(s, x, y, w, color = MUTED, wt = 2) {
  s.addShape(pres.shapes.LINE, { x, y, w, h: 0, line: { color, width: wt, endArrowType: "triangle" } });
}
// variable legend rows: [[symbol, meaning, value], ...]
function legend(s, x, y, w, rows, rowH = 0.42, symW = 0.9) {
  rows.forEach((r, i) => {
    const yy = y + i * rowH;
    txt(s, r[0], { x, y: yy, w: symW, h: rowH, fontSize: 17, bold: true, color: TEAL,
      fontFace: "Cambria", italic: true, valign: "middle" });
    const vw = r[2] ? 0.85 : 0;
    txt(s, r[1], { x: x + symW, y: yy, w: w - symW - vw, h: rowH, fontSize: 14, valign: "middle" });
    if (r[2]) txt(s, r[2], { x: x + w - vw, y: yy, w: vw, h: rowH, fontSize: 14, bold: true,
      color: MUTED, align: "right", valign: "middle" });
  });
}
const axis = { catAxisLabelColor: MUTED, valAxisLabelColor: MUTED, catAxisLabelFontSize: 11,
  valAxisLabelFontSize: 11, catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt",
  valGridLine: { color: "E2E8F0", size: 0.75 }, catGridLine: { style: "none" },
  catAxisLineShow: true, valAxisLineShow: false, legendFontFace: "+mn-lt", legendFontSize: 12,
  legendColor: INK, titleFontFace: "+mn-lt" };

// =====================================================================
// 1. TITLE
// =====================================================================
{
  const s = pres.addSlide({ masterName: "DARK" });
  // radar rings motif (right side)
  [5.6, 4.3, 3.0, 1.7].forEach((d, i) => s.addShape(pres.shapes.OVAL, {
    x: 10.6 - d / 2, y: 3.75 - d / 2, w: d, h: d, fill: { color: NAVY, transparency: 100 },
    line: { color: TEAL, width: 1.25, transparency: 20 + i * 15 } }));
  s.addShape(pres.shapes.LINE, { x: 10.6, y: 3.75, w: 2.3, h: -1.6, line: { color: TEAL, width: 2 } });
  badge(s, 10.48, 3.63, 0.24, "", TEAL);
  badge(s, 11.9, 2.4, 0.22, "", AMBER);
  badge(s, 9.2, 4.9, 0.18, "", SKY);
  txt(s, "A-PRISM  ·  RADAR RESEARCH REVIEW", { x: 0.7, y: 1.5, w: 8, h: 0.4, fontSize: 14,
    bold: true, color: TEAL, charSpacing: 3 });
  txt(s, "Faster replay start-up,\nand ghosts as a second eye", { x: 0.7, y: 2.05, w: 8.6, h: 1.9,
    fontSize: 42, bold: true, color: WHITE, fontFace: "Arial" });
  txt(s, "Two ideas  ·  what I changed  ·  what the tests show", { x: 0.7, y: 4.15,
    w: 7.6, h: 0.5, fontSize: 20, color: "CBD5E1" });
  txt(s, "Krishnakumar B. Bhat  ·  December 2026", { x: 0.7, y: 5.6, w: 8, h: 0.4, fontSize: 16,
    color: "94A3B8" });
  txt(s, "Evidence today: simulation + production C kernels compiled on a PC. No vehicle data yet.",
    { x: 0.7, y: 6.05, w: 8.6, h: 0.4, fontSize: 13, color: "94A3B8", italic: true });
  s.addNotes("Open by stating the evidence level: everything today is simulation plus the real C kernels compiled on a PC. No vehicle-data claim. Two stories: (1) replay workers waste their start-up; (2) guardrail ghosts carry free information.");
}

// =====================================================================
// 2. THE PROBLEM — timeline
// =====================================================================
{
  const s = pres.addSlide({ masterName: "CONTENT" });
  header(s, "Why it matters", "Every replay worker wastes its first 20 seconds");
  txt(s, "Each HPC worker starts radar auto-alignment from zero and waits for it to settle before its output is usable.",
    { x: 0.6, y: 1.4, w: 12, h: 0.5, fontSize: 18, color: MUTED });

  const X0 = 2.2, X1 = 12.6, SPAN = X1 - X0;
  // time axis
  s.addShape(pres.shapes.LINE, { x: X0, y: 5.05, w: SPAN, h: 0, line: { color: LINE, width: 1 } });
  ["0 s", "20 s", "40 s", "60 s"].forEach((t, i) => txt(s, t, { x: X0 + i * SPAN / 3 - 0.4, y: 5.12,
    w: 0.8, h: 0.3, fontSize: 12, color: MUTED, align: "center" }));
  const waste = SPAN / 3; // 20 s of a 60 s log
  const rows = [["Worker 1", 2.25], ["Worker 2", 2.95], ["Worker 20", 3.95]];
  rows.forEach(([lab, y]) => {
    txt(s, lab, { x: 0.6, y, w: 1.5, h: 0.5, fontSize: 15, bold: true, valign: "middle" });
    s.addShape(pres.shapes.RECTANGLE, { x: X0, y, w: waste, h: 0.5, fill: { color: AMBER_L },
      line: { color: AMBER, width: 1 } });
    txt(s, "cold start · wasted", { x: X0, y, w: waste, h: 0.5, fontSize: 13, color: "92400E",
      align: "center", valign: "middle" });
    s.addShape(pres.shapes.RECTANGLE, { x: X0 + waste, y, w: SPAN - waste, h: 0.5,
      fill: { color: TEAL_L }, line: { color: TEAL, width: 1 } });
    txt(s, "useful replay", { x: X0 + waste, y, w: SPAN - waste, h: 0.5, fontSize: 13,
      color: "115E59", align: "center", valign: "middle" });
  });
  txt(s, "⋮", { x: 0.6, y: 3.45, w: 1.5, h: 0.45, fontSize: 20, color: MUTED, align: "center" });

  // stat tiles
  const tiles = [["400", "alignment updates before the filter settles"],
                 ["20 s", "of every log thrown away (400 ÷ 20 Hz)"],
                 ["× N", "repeated on every worker, every replay"]];
  tiles.forEach(([big, small], i) => {
    const x = 0.6 + i * 4.1;
    card(s, x, 5.65, 3.8, 1.1, CARD);
    txt(s, big, { x: x + 0.25, y: 5.72, w: 1.5, h: 0.95, fontSize: 34, bold: true, color: AMBER,
      valign: "middle" });
    txt(s, small, { x: x + 1.75, y: 5.72, w: 1.95, h: 0.95, fontSize: 14, color: INK, valign: "middle" });
  });
  s.addNotes("The alignment filter holds a slow, conservative gain for up to about 400 updates. At 20 Hz that is 20 seconds of driving, not 20 minutes (old unit error). Every worker repeats it, so across a replay farm a big share of compute produces output that is scored badly or rejected. Question: can we start from the angle the sensor already knew?");
}

// =====================================================================
// 3. PAPER 1 — the idea + equation
// =====================================================================
{
  const s = pres.addSlide({ masterName: "CONTENT" });
  header(s, "Paper 1 · Faster auto-alignment", "Two simple fixes: a bookmark and a shower tap");

  // two idea cards (left)
  card(s, 0.6, 1.55, 5.6, 2.25, CARD);
  badge(s, 0.85, 1.8, 0.6, "1", TEAL);
  txt(s, "Header seed  —  the bookmark", { x: 1.65, y: 1.8, w: 4.4, h: 0.6, fontSize: 18, bold: true,
    valign: "middle" });
  txt(s, "Read the last known radar angle from the log header instead of starting from zero. Clean header → settled in about 3 frames.",
    { x: 0.85, y: 2.55, w: 5.15, h: 1.15, fontSize: 15 });

  card(s, 0.6, 4.05, 5.6, 2.65, CARD);
  badge(s, 0.85, 4.3, 0.6, "2", TEAL);
  txt(s, "Dual-horizon gain  —  the shower tap", { x: 1.65, y: 4.3, w: 4.45, h: 0.6, fontSize: 18,
    bold: true, valign: "middle" });
  txt(s, "Open the tap wide to get near the right angle fast, then turn it down smoothly to stay steady. The slow start window is capped from 400 to 50 updates.",
    { x: 0.85, y: 5.05, w: 5.15, h: 1.5, fontSize: 15 });

  // equation panel (right)
  txt(s, "The correction strength at update n", { x: 6.75, y: 1.55, w: 6, h: 0.4, fontSize: 15,
    bold: true, color: MUTED });
  s.addText([
    { text: "K", options: { italic: true } }, { text: "(n)  =  " },
    { text: "K", options: { italic: true, color: TEAL } }, { text: "f", options: { subscript: true, color: TEAL } },
    { text: " · e" }, { text: "−α·n", options: { superscript: true } }, { text: "  +  " },
    { text: "K", options: { italic: true, color: AMBER } }, { text: "s", options: { subscript: true, color: AMBER } },
  ], { x: 6.75, y: 1.95, w: 6, h: 0.8, fontSize: 32, fontFace: "Cambria", color: INK, margin: 0,
    isTextBox: true });
  txt(s, "fast part that fades away  +  slow part that stays", { x: 6.75, y: 2.75, w: 6, h: 0.35,
    fontSize: 13, italic: true, color: MUTED });
  legend(s, 6.75, 3.2, 6.0, [
    ["K(n)", "how hard we correct the angle", ""],
    ["n", "update count (≈ 1 frame, 20 per second)", ""],
    ["Kf", "fast starting strength (the open tap)", "0.15"],
    ["α", "how quickly the fast part fades", "0.05"],
    ["Ks", "slow steady strength (old fixed value)", "0.0025"],
  ]);
  // mini chart: old vs new gain
  const n = Array.from({ length: 31 }, (_, i) => i * 2);
  s.addChart(pres.charts.LINE, [
    { name: "Before: flat Ks", labels: n.map(String), values: n.map(() => 0.0025) },
    { name: "After: K(n)", labels: n.map(String), values: n.map(v => 0.15 * Math.exp(-0.05 * v) + 0.0025) },
  ], Object.assign({}, axis, { x: 6.65, y: 5.3, w: 6.1, h: 1.6, chartColors: [AMBER, TEAL],
    lineSize: 2.5, lineDataSymbol: "none", showLegend: true, legendPos: "r",
    catAxisLabelFrequency: 5, valAxisLabelFormatCode: "0.00", valAxisMaxVal: 0.16, valAxisMinVal: 0,
    valAxisMajorUnit: 0.08,
    showTitle: true, title: "Gain K over the first 60 updates", titleFontSize: 12, titleColor: MUTED }));
  s.addNotes("Two independent fixes. (1) Seed: the log header stores the angle the sensor already converged to; we accept it only if the quality flag is > 0, |az| ≤ 5°, |el| ≤ 2°, otherwise behave exactly like before. (2) Gain schedule: K(n) = Kf·e^(−αn) + Ks. Kf is the fast start, α sets how fast it fades, Ks is the old constant. Total extra shrink from the fast part is about e^(−Kf/α): ×0.05 with Kf=0.15, α=0.05, but only ×0.59 with the firmware defaults Kf=0.05, α=0.10.");
}

// =====================================================================
// 4. CODE — before vs after
// =====================================================================
{
  const s = pres.addSlide({ masterName: "CONTENT" });
  header(s, "Paper 1 · What I changed in the code", "Three changes, all behind one OFF-by-default flag");
  txt(s, "BEFORE  (flag OFF = production today)", { x: 2.3, y: 1.45, w: 5.1, h: 0.35, fontSize: 13,
    bold: true, color: AMBER });
  txt(s, "AFTER  (APRISM_DA_FASTLOCK_ENABLE = 1)", { x: 7.65, y: 1.45, w: 5.1, h: 0.35, fontSize: 13,
    bold: true, color: TEAL });
  const rows = [
    ["Slow-start\nwindow", "dyn_align_wrapper.c",
     "num_updates_az =\n  dra_data->initial_num_updates_az;\n// ≈ 400 slow updates",
     "if (num_updates_az > MAX_UPDATES)\n  num_updates_az = MAX_UPDATES;\n// capped at 50"],
    ["Starting\nangle", "Tracker wrapper .cpp",
     "// no header → fall back to\n// angle from ONE old log\nseed = (-1.145°, -0.018°);",
     "if (qf > 0 && |az| <= 5° && |el| <= 2°)\n  seed = header_angle;  // latched\nelse  no seed (same as baseline)"],
    ["Gain\nschedule", "@dabb vendor + wrapper :669",
     "K = Ks = 0.0025   // fixed,\n// inside vendor library",
     "K(n) = Kf·e^(−α·n) + Ks\n// computed + logged;\n// needs a DABB hook to act"],
  ];
  rows.forEach((r, i) => {
    const y = 1.9 + i * 1.6;
    txt(s, r[0], { x: 0.6, y, w: 1.6, h: 0.75, fontSize: 16, bold: true, valign: "top" });
    txt(s, r[1], { x: 0.6, y: y + 0.8, w: 1.6, h: 0.5, fontSize: 10, color: MUTED });
    card(s, 2.3, y, 5.1, 1.4, "FFFBEB");
    txt(s, r[2], { x: 2.5, y: y + 0.12, w: 4.8, h: 1.2, fontSize: 13, fontFace: "Courier New",
      color: "78350F", valign: "middle" });
    arrowR(s, 7.43, y + 0.7, 0.2, MUTED, 2);
    card(s, 7.65, y, 5.1, 1.4, "F0FDFA");
    txt(s, r[3], { x: 7.85, y: y + 0.12, w: 4.8, h: 1.2, fontSize: 13, fontFace: "Courier New",
      color: "134E4A", valign: "middle" });
  });
  txt(s, "Also fixed on the way: host tests did not compile, a confirm store that never reset, and a deskew step that overwrote timestamps.",
    { x: 0.6, y: 6.6, w: 12.1, h: 0.35, fontSize: 13, italic: true, color: MUTED });
  s.addNotes("Change 1 is the only one that reaches the vendor filter today: the wrapper copies initial_num_updates from M2D (~line 389) and A-PRISM caps it at 50 (~lines 408-429). Change 2 removes a real bug: when no header was present the old code used an angle hard-coded from one log for every vehicle; now no valid header means no seed, and an accepted seed is latched. Change 3: the old constant gain lives inside the vendor @dabb library, which we cannot edit; K(n) is computed at line 669 and exposed as a readout only. To make it act we need a hook from the DABB owner. Everything is behind APRISM_DA_FASTLOCK_ENABLE, OFF by default, so OFF = original behaviour byte for byte.");
}

// =====================================================================
// 5. RESULTS — theory vs no noise vs noise
// =====================================================================
{
  const s = pres.addSlide({ masterName: "CONTENT" });
  header(s, "Paper 1 · What the tests show", "Noise slows the lock, but the fast start still gets there");
  const idx = Array.from({ length: 81 }, (_, i) => i * 5); // frames 0..400 step 5
  const pick = a => idx.map(i => +a[Math.min(i, 399)].toFixed(3));
  s.addChart(pres.charts.LINE, [
    { name: "Before (Ks only) · with noise", labels: idx.map(i => String(i)), values: pick(sim.old.noisy_mean) },
    { name: "Firmware Kf = 0.05 · with noise", labels: idx.map(i => String(i)), values: pick(sim.fw.noisy_mean) },
    { name: "After Kf = 0.15 · with noise", labels: idx.map(i => String(i)), values: pick(sim.paper.noisy_mean) },
    { name: "After Kf = 0.15 · theory / no noise", labels: idx.map(i => String(i)), values: pick(sim.paper.theory) },
    { name: "Target 0.1°", labels: idx.map(i => String(i)), values: idx.map(() => 0.1) },
  ], Object.assign({}, axis, { x: 0.5, y: 1.45, w: 7.6, h: 5.4,
    chartColors: [AMBER, "94A3B8", TEAL, SKY, RED], lineSize: 2.5, lineDataSymbol: "none",
    showLegend: true, legendPos: "b", catAxisLabelFrequency: 10, valAxisMaxVal: 1.2, valAxisMinVal: 0,
    catAxisLabelRotate: 0,
    valAxisLabelFormatCode: "0.0", showValAxisTitle: true, valAxisTitle: "alignment error (degrees)",
    valAxisTitleFontSize: 12, valAxisTitleColor: MUTED, showCatAxisTitle: true,
    catAxisTitle: "frame (20 per second)", catAxisTitleFontSize: 12, catAxisTitleColor: MUTED }));

  // right: three result tiles
  const tiles = [
    [String(sim.paper.theory_frames), "frames", "Theory (no noise)", "Simulation matches it exactly.", SKY],
    [String(Math.round(sim.paper.noisy_mean_frames)), "frames", "With noise (mean)", `${sim.paper.noisy_locked}/100 random runs lock.`, TEAL],
    [`${sim.old.noisy_locked}/100`, "runs", "Before: lock in 400", "Old gain never gets there.", AMBER],
  ];
  tiles.forEach(([big, unit, head, sub, col], i) => {
    const y = 1.5 + i * 1.12;
    card(s, 8.45, y, 4.3, 0.98, CARD);
    s.addText([{ text: big, options: { fontSize: 30, bold: true, color: col } },
               { text: " " + unit, options: { fontSize: 13, color: MUTED } }],
      { x: 8.6, y, w: 1.85, h: 0.98, valign: "middle", margin: 0, isTextBox: true });
    txt(s, head, { x: 10.45, y: y + 0.12, w: 2.25, h: 0.45, fontSize: 13, bold: true });
    txt(s, sub, { x: 10.45, y: y + 0.52, w: 2.25, h: 0.4, fontSize: 11, color: MUTED });
  });
  // noise floor equation
  card(s, 8.45, 4.95, 4.3, 1.9, "F8FAFC");
  txt(s, "Why the old filter is so slow", { x: 8.65, y: 5.03, w: 4, h: 0.3, fontSize: 13, bold: true });
  s.addText([{ text: "e", options: { italic: true } }, { text: "n", options: { subscript: true } },
             { text: " = " }, { text: "e", options: { italic: true, color: TEAL } }, { text: "0", options: { subscript: true, color: TEAL } },
             { text: " · (1 − " }, { text: "K", options: { italic: true, color: AMBER } }, { text: ")" },
             { text: "n", options: { superscript: true } }],
    { x: 8.65, y: 5.35, w: 4, h: 0.5, fontSize: 22, fontFace: "Cambria", margin: 0, isTextBox: true });
  txt(s, [{ text: "e₀", options: { bold: true, color: TEAL } }, { text: " = starting error (1.2°)   ", options: {} },
          { text: "n", options: { bold: true } }, { text: " = frames", options: { breakLine: true } },
          { text: "K", options: { bold: true, color: AMBER } }, { text: " = correction strength", options: { breakLine: true } },
          { text: "K = 0.0025 → still 0.44° after 400 frames", options: { bold: true } }],
    { x: 8.65, y: 5.88, w: 4, h: 0.9, fontSize: 12 });
  s.addNotes(`Simulation re-run for this deck: error starts at 1.2°, each frame the filter moves a fraction K toward a noisy angle reading: err ← (1−K)·err + K·noise, reading noise σ = 0.5° per frame, 100 random seeds, 'locked' = within 0.1° for 10 frames in a row. Theory (closed form, no noise) and the no-noise simulation are identical: ${sim.paper.theory_frames} frames for Kf=0.15, α=0.05. With noise the mean is ${sim.paper.noisy_mean_frames.toFixed(0)} frames and ${sim.paper.noisy_locked}/100 runs lock. The old flat gain: ${sim.old.noisy_locked}/100 runs lock inside 400 frames. Firmware defaults (Kf=0.05, α=0.10): ${sim.fw.noisy_locked}/100 — little help, because the fast part only shrinks the error ×0.59. Why noise slows the new schedule: early on K is large, so each noisy reading moves the estimate a lot (jitter ≈ σ·√(K/2)); the lock waits until K has faded enough. The earlier pre-registered 100-seed study gave 41 frames (CI 37.5-45.1) with Kf=0.15; the old '46 frames' claim came from a noiseless run. Seed: a clean header (0.2° off) settles in about 3 frames; host test 5/5 behaviour checks pass. A noisy header (1.4° off) saves only a few frames — the win scales with header quality.`);
}

// =====================================================================
// 6. PAPER 2 — ghost geometry
// =====================================================================
{
  const s = pres.addSlide({ masterName: "CONTENT" });
  header(s, "Paper 2 · Guardrail ghosts", "The guardrail is a mirror: a free second radar");

  // road scene (left)
  const gx = 0.6, gy = 1.6, gw = 7.4, gh = 5.2;
  s.addShape(pres.shapes.RECTANGLE, { x: gx, y: gy, w: gw, h: gh, fill: { color: "F8FAFC" },
    line: { color: "E2E8F0" } });
  const railY = 3.75;
  // mirror world (above rail) tint
  s.addShape(pres.shapes.RECTANGLE, { x: gx, y: gy, w: gw, h: railY - gy, fill: { color: "EEF2FF" },
    line: { color: "EEF2FF" } });
  txt(s, "mirror world", { x: gx + gw - 1.6, y: gy + 0.1, w: 2, h: 0.3, fontSize: 11, italic: true, color: "6366F1" });
  // lanes
  [4.95, 6.15].forEach(y => s.addShape(pres.shapes.LINE, { x: gx, y, w: gw, h: 0,
    line: { color: LINE, width: 1.25, dashType: "dash" } }));
  // guardrail
  s.addShape(pres.shapes.RECTANGLE, { x: gx, y: railY - 0.06, w: gw, h: 0.12, fill: { color: "475569" },
    line: { color: "475569" } });
  txt(s, "GUARDRAIL = MIRROR", { x: gx + 4.9, y: railY + 0.1, w: 2.4, h: 0.3, fontSize: 11, bold: true, color: "475569" });

  const ego = { x: 1.3, y: 5.55 }, tgt = { x: 5.8, y: 4.35 };
  const vr = { x: ego.x, y: 2 * railY - ego.y };      // virtual radar
  const gh2 = { x: tgt.x, y: 2 * railY - tgt.y };     // ghost car
  // bounce point: intersection of line virtual-radar -> target with rail
  const tB = (railY - vr.y) / (tgt.y - vr.y), bp = { x: vr.x + tB * (tgt.x - vr.x), y: railY };
  const seg = (a, b, color, wt, dash, arrow) => s.addShape(pres.shapes.LINE, {
    x: Math.min(a.x, b.x), y: Math.min(a.y, b.y), w: Math.abs(b.x - a.x) || 0.001, h: Math.abs(b.y - a.y) || 0.001,
    flipH: (b.x < a.x) !== (b.y < a.y) ? false : false,
    flipV: ((b.x - a.x) * (b.y - a.y)) < 0,
    line: { color, width: wt, dashType: dash || "solid", endArrowType: arrow ? "triangle" : undefined } });
  seg(ego, tgt, TEAL, 2.5);                 // direct path
  seg(ego, bp, AMBER, 2.5);                 // to bounce
  seg(bp, tgt, AMBER, 2.5);                 // bounce to target
  seg(vr, bp, "6366F1", 1.75, "dash");      // virtual line of sight
  seg(bp, gh2, AMBER, 1.25, "dash");         // apparent ghost
  // cars
  const car = (p, fill, line, dash) => s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: p.x - 0.42, y: p.y - 0.22,
    w: 0.84, h: 0.44, rectRadius: 0.08, fill: { color: fill, transparency: dash ? 70 : 0 },
    line: { color: line, width: 1.5, dashType: dash ? "dash" : "solid" } });
  car(ego, NAVY, NAVY); car(tgt, TEAL, TEAL); car(gh2, AMBER, AMBER, true);
  badge(s, vr.x - 0.22, vr.y - 0.22, 0.44, "", "6366F1");
  badge(s, bp.x - 0.09, bp.y - 0.09, 0.18, "", RED);
  txt(s, "Our radar", { x: ego.x - 0.6, y: ego.y + 0.3, w: 1.4, h: 0.3, fontSize: 12, bold: true, align: "center" });
  txt(s, "Real car", { x: tgt.x - 0.7, y: tgt.y + 0.28, w: 1.4, h: 0.3, fontSize: 12, bold: true, color: TEAL, align: "center" });
  txt(s, "Ghost (what we see)", { x: gh2.x - 1.0, y: gh2.y - 0.6, w: 2.0, h: 0.3, fontSize: 12, bold: true, color: AMBER, align: "center" });
  txt(s, "Virtual 2nd radar", { x: vr.x + 0.32, y: vr.y - 0.15, w: 1.8, h: 0.3, fontSize: 12, bold: true, color: "6366F1" });
  txt(s, "bounce point", { x: bp.x - 1.45, y: railY + 0.1, w: 1.3, h: 0.3, fontSize: 11, color: RED, align: "right" });

  // right: explanation + equation
  txt(s, "Today the ghost is thrown away. But it looked at the same car from a different place, so it adds a second viewing angle.",
    { x: 8.4, y: 1.6, w: 4.35, h: 1.3, fontSize: 16 });
  txt(s, "Where the virtual radar sits", { x: 8.4, y: 3.0, w: 4.3, h: 0.35, fontSize: 13, bold: true, color: MUTED });
  s.addText([{ text: "s", options: { italic: true } }, { text: "*", options: { superscript: true } },
    { text: "  =  " }, { text: "s", options: { italic: true } }, { text: "  +  2·" },
    { text: "d", options: { italic: true, color: TEAL } }, { text: "·" },
    { text: "n", options: { italic: true, color: AMBER, bold: true } }],
    { x: 8.4, y: 3.35, w: 4.3, h: 0.65, fontSize: 28, fontFace: "Cambria", margin: 0, isTextBox: true });
  legend(s, 8.4, 4.05, 4.35, [
    ["s", "our radar position", ""], ["d", "distance from radar to rail", ""],
    ["n", "unit arrow pointing at the rail", ""], ["s*", "the virtual radar (mirror image)", ""]],
    0.36, 0.6);
  card(s, 8.4, 5.7, 4.35, 1.1, TEAL_L);
  s.addText([{ text: "22.98 m → 1.21 m", options: { fontSize: 24, bold: true, color: "115E59", breakLine: true } },
             { text: "sideways position error, one scan (simulation)", options: { fontSize: 12, color: "115E59" } }],
    { x: 8.6, y: 5.75, w: 4.0, h: 1.0, valign: "middle", margin: 0, isTextBox: true });
  s.addNotes("Image method: a reflection off a flat surface looks exactly like a direct echo seen by a radar mirrored behind that surface, s* = s + 2·d·n. So the ghost gives the tracker a second range-rate measurement along a different line of sight. One radar alone measures speed only along its line of sight, so sideways velocity (vy) takes several scans; with the second eye it becomes observable in one scan. Harness: position RMSE 22.98 m → 1.21 m (synthetic). Prior art to acknowledge: virtual anchors in multipath indoor localisation (Meissner, Leitinger, Witrisal). New part: doing it inside the automotive EKF tracker with ownership rules.");
}

// =====================================================================
// 7. PAPER 2 — 6-step chain
// =====================================================================
{
  const s = pres.addSlide({ masterName: "CONTENT" });
  header(s, "Paper 2 · The tracker chain", "Six connected checks make the ghost safe to use");
  txt(s, "Each step feeds the next. A ghost is only used if it passes all six.", { x: 0.6, y: 1.4,
    w: 12, h: 0.45, fontSize: 18, color: MUTED });
  const steps = [
    ["C6", "Bounce point", "Find where the wave hit the rail"],
    ["C17", "Curved rail", "Bend the mirror for highway curves"],
    ["C14", "Mirror check", "Does the ghost really match this car?"],
    ["C13", "Speed check", "Reject still roadside signs"],
    ["C15", "Virtual aperture", "Use the ghost as a 2nd radar"],
    ["C18", "No double count", "Use it once, or reject it — never both"],
  ];
  const bw = 1.82, gap = 0.24, y = 2.3;
  steps.forEach(([id, name, desc], i) => {
    const x = 0.6 + i * (bw + gap);
    const hl = id === "C15";
    card(s, x, y, bw, 2.55, hl ? TEAL : CARD);
    badge(s, x + bw / 2 - 0.35, y + 0.22, 0.7, String(i + 1), hl ? WHITE : TEAL, hl ? TEAL : WHITE, 20);
    txt(s, name, { x: x + 0.1, y: y + 1.05, w: bw - 0.2, h: 0.55, fontSize: 16, bold: true,
      align: "center", valign: "middle", color: hl ? WHITE : INK });
    txt(s, desc, { x: x + 0.12, y: y + 1.68, w: bw - 0.24, h: 0.8, fontSize: 13, align: "center",
      color: hl ? "F0FDFA" : MUTED });
    txt(s, id, { x, y: y + 2.62, w: bw, h: 0.3, fontSize: 11, color: MUTED, align: "center", bold: true });
    if (i < steps.length - 1) arrowR(s, x + bw + 0.02, y + 1.27, gap - 0.04, TEAL, 2);
  });
  // result strip under key steps
  const res = [
    [2, "wrong pairings", "75% → 0%"], [3, "sign accepted as car", "99.8% → 0%"],
    [1, "curved-rail fit error", "5.7 m → 0.17 m"], [5, "good frames wrongly dropped", "5 → 0"],
  ];
  txt(s, "Measured in host tests (real C kernels, synthetic scenes)", { x: 0.6, y: 5.35, w: 8, h: 0.35,
    fontSize: 13, bold: true, color: MUTED });
  res.forEach(([col, lab, val], i) => {
    const x = 0.6 + i * 3.08;
    card(s, x, 5.8, 2.85, 0.95, "F8FAFC");
    txt(s, val, { x: x + 0.15, y: 5.83, w: 2.6, h: 0.5, fontSize: 20, bold: true, color: TEAL });
    txt(s, `${lab}  (step ${col + 1})`, { x: x + 0.15, y: 6.3, w: 2.6, h: 0.4, fontSize: 12, color: MUTED });
  });
  s.addNotes("C6 bounce point: where the wave hits the rail. C17: highway rails curve, so the mirror is the local tangent (cubic Hermite fit) — fit error 5.71 m → 0.17 m on a clothoid barrier. C14 rank-1 guard: accept a pairing only if ghost − source ≈ 2·d·n; wrong pairings 0.75 → 0.00 in the host test. C13 Doppler gate: a still roadside sign cannot carry a moving car's Doppler from the mirrored direction; decoy acceptance 0.998 → 0. C15 virtual aperture: the measurement update. C18 XOR rule: a ghost is either assimilated or suppressed, never both; false suppressions 5 → 0.");
}

// =====================================================================
// 8. PAPER 2 — results on real logs + host
// =====================================================================
{
  const s = pres.addSlide({ masterName: "CONTENT" });
  header(s, "Paper 2 · Evidence so far", "Host tests pass; real logs show the hooks firing");
  // left: host test before/after native bar chart (percent)
  s.addChart(pres.charts.BAR, [
    { name: "Before", labels: ["Wrong pairings", "Sign taken as car", "Sideways error\n(% of before)"], values: [75, 99.8, 100] },
    { name: "After", labels: ["Wrong pairings", "Sign taken as car", "Sideways error\n(% of before)"], values: [0, 0, 5.3] },
  ], Object.assign({}, axis, { x: 0.5, y: 1.5, w: 6.4, h: 5.3, barDir: "col", barGapWidthPct: 60,
    chartColors: [AMBER, TEAL], showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.#\"%\"",
    dataLabelFontSize: 12, dataLabelColor: INK, dataLabelFontFace: "+mn-lt", valAxisMaxVal: 115, valAxisHidden: true,
    valGridLine: { style: "none" }, showLegend: true, legendPos: "t", showTitle: true,
    title: "Host tests: before vs after (lower is better)", titleFontSize: 14, titleColor: INK }));

  // right: real-log replay panel
  card(s, 7.3, 1.5, 5.45, 5.3, CARD);
  txt(s, "Real recorded logs  ·  155 replays", { x: 7.6, y: 1.7, w: 5, h: 0.4, fontSize: 18, bold: true });
  txt(s, "Same inputs through the real compiled tracker, flag OFF vs ON", { x: 7.6, y: 2.1, w: 5, h: 0.35,
    fontSize: 13, color: MUTED });
  const kv = [["71,779", "valid detections replayed"], ["0 → 10,130", "ghosts recognised and used"],
              ["151 / 155", "replays where the hooks fired"], ["9,478 → 9,131", "associations (ghosts held back)"]];
  kv.forEach(([v, l], i) => {
    const y = 2.65 + i * 0.85;
    txt(s, v, { x: 7.6, y, w: 2.55, h: 0.7, fontSize: 22, bold: true, color: TEAL, valign: "middle" });
    txt(s, l, { x: 10.2, y, w: 2.4, h: 0.7, fontSize: 13, valign: "middle" });
  });
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 7.6, y: 6.05, w: 4.85, h: 0.55, rectRadius: 0.08,
    fill: { color: AMBER_L }, line: { color: AMBER_L } });
  txt(s, "Counters only — no ground truth yet, so no accuracy claim", { x: 7.75, y: 6.05, w: 4.6, h: 0.55,
    fontSize: 12, bold: true, color: "92400E", valign: "middle" });
  s.addNotes("Left: three host-test results from the real C kernels on synthetic scenes (8/8 tests pass). Wrong ghost pairings 75% → 0% with the rank-1 guard; a still roadside sign accepted as the car 99.8% → 0% with the Doppler gate; sideways position error drops to 5.3% of before (22.98 m → 1.21 m). Right: 155 real replay records through the compiled F360 tracker, same inputs, flag OFF vs ON. These are counters: they prove the hooks fire on real data, not that tracking got better. Old 'RMSE 1.969 → 0.651 m' and '99.6% recall' numbers are reported benchmarks not verified by these CSVs — do not quote them.");
}

// =====================================================================
// 9. STATUS + NEXT STEPS
// =====================================================================
{
  const s = pres.addSlide({ masterName: "DARK" });
  txt(s, "HONEST STATUS & NEXT STEPS", { x: 0.7, y: 0.5, w: 10, h: 0.35, fontSize: 13, bold: true,
    color: TEAL, charSpacing: 3 });
  txt(s, "Host-verified today. Next: prove it on real logs", { x: 0.7, y: 0.9, w: 12, h: 0.8,
    fontSize: 34, bold: true, color: WHITE, fontFace: "Arial" });
  // status chips
  const chips = [["8 / 8", "host unit tests pass"], ["OFF", "by default — production unchanged"], ["0", "vehicle-verified results yet"]];
  chips.forEach(([b, l], i) => {
    const x = 0.7 + i * 4.1;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 1.95, w: 3.8, h: 1.0, rectRadius: 0.12,
      fill: { color: "13294B" }, line: { color: "1E3A5F" } });
    txt(s, b, { x: x + 0.25, y: 1.95, w: 1.3, h: 1.0, fontSize: 28, bold: true, color: i === 2 ? AMBER : TEAL, valign: "middle" });
    txt(s, l, { x: x + 1.55, y: 1.95, w: 2.1, h: 1.0, fontSize: 14, color: "CBD5E1", valign: "middle" });
  });
  // roadmap
  const stages = [["Today", "Host verified", "8/8 C-kernel tests, 5/5 seed checks, 100-seed simulation", TEAL],
                  ["Next", "Log A/B test", "Real guardrail logs with RTK / lidar truth: time-to-lock, false tracks", SKY],
                  ["Then", "Production / paper", "DABB owner hook so the seed and K(n) act; IP review before Paper 2", AMBER]];
  const ry = 3.55;
  s.addShape(pres.shapes.LINE, { x: 1.2, y: ry + 0.45, w: 11.0, h: 0, line: { color: "334155", width: 3, endArrowType: "triangle" } });
  stages.forEach(([k, h, d, col], i) => {
    const x = 0.7 + i * 4.1;
    badge(s, x + 0.3, ry + 0.15, 0.6, String(i + 1), col, NAVY, 20);
    s.addText(k.toUpperCase(), { x: x + 1.0, y: ry + 0.27, w: 0.85, h: 0.36, fontSize: 12, bold: true, color: col,
      valign: "middle", align: "center", fill: { color: NAVY }, margin: 0, isTextBox: true });
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: ry + 1.0, w: 3.8, h: 2.05, rectRadius: 0.12,
      fill: { color: "13294B" }, line: { color: col, width: 1.25 } });
    txt(s, h, { x: x + 0.3, y: ry + 1.2, w: 3.3, h: 0.5, fontSize: 20, bold: true, color: WHITE });
    txt(s, d, { x: x + 0.3, y: ry + 1.75, w: 3.3, h: 1.1, fontSize: 15, color: "CBD5E1" });
  });
  txt(s, "What I need: access to labelled guardrail logs, a contact in the DABB team, and time for flag-by-flag A/B.",
    { x: 0.7, y: 6.75, w: 12, h: 0.4, fontSize: 14, italic: true, color: "94A3B8" });
  s.addNotes("Pre-empt 'is this in production?': no — every hook is behind a compile flag that is OFF by default; the DA gain is a readout. Ask explicitly for: (1) recorded guardrail logs with an RTK/lidar reference, (2) a DABB owner hook so the gain schedule and seed act inside the vendor filter, (3) IP review before submitting Paper 2 externally. Metrics for the A/B: time-to-lock, GOSPA, false-track rate, with confidence intervals.");
}

pres.writeFile({ fileName: OUT }).then(f => console.log("wrote", f));
