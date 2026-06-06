const pptxgen = require("pptxgenjs");
const React = require("react");
const ReactDOMServer = require("react-dom/server");
const sharp = require("sharp");
const fa = require("react-icons/fa");

// ---------- palette (Midnight Executive, energized) ----------
const BG = "0B1020";          // deep navy-black
const BG2 = "121A33";         // panel navy
const CARD = "1A2342";        // card navy
const INK = "FFFFFF";
const MUTE = "9AA7C7";        // muted ice
const ICE = "CADCFC";
const INDIGO = "6366F1";      // primary accent
const VIOLET = "8B5CF6";
const MINT = "2DD4BF";        // success accent
const CORAL = "FB7185";       // alert accent
const GOLD = "FBBF24";

const HFONT = "Georgia";
const BFONT = "Calibri";

const pres = new pptxgen();
pres.defineLayout({ name: "W", width: 13.333, height: 7.5 });
pres.layout = "W";
pres.author = "LeadPilot";
pres.title = "LeadPilot — Conviction Engine";

const W = 13.333, H = 7.5;

// ---------- icon helper ----------
async function icon(IconComp, color, size = 256) {
  const svg = ReactDOMServer.renderToStaticMarkup(
    React.createElement(IconComp, { color, size: String(size) })
  );
  const png = await sharp(Buffer.from(svg)).png().toBuffer();
  return "image/png;base64," + png.toString("base64");
}
const sh = () => ({ type: "outer", color: "000000", blur: 12, offset: 3, angle: 135, opacity: 0.35 });

// circled icon
function circleIcon(slide, data, x, y, d, ringColor) {
  slide.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: ringColor }, shadow: sh() });
  const pad = d * 0.26;
  slide.addImage({ data, x: x + pad, y: y + pad, w: d - pad * 2, h: d - pad * 2 });
}

function pageNum(slide, n) {
  slide.addText(`${n}`, { x: W - 0.7, y: H - 0.5, w: 0.4, h: 0.3, fontSize: 10, color: MUTE, align: "right", fontFace: BFONT });
  slide.addText("LeadPilot", { x: 0.5, y: H - 0.5, w: 2, h: 0.3, fontSize: 10, color: MUTE, fontFace: BFONT });
}

(async () => {
  const I = {
    bolt: await icon(fa.FaBolt, "#FFFFFF"),
    search: await icon(fa.FaSearch, "#FFFFFF"),
    brain: await icon(fa.FaBrain, "#FFFFFF"),
    shield: await icon(fa.FaShieldAlt, "#FFFFFF"),
    robot: await icon(fa.FaRobot, "#FFFFFF"),
    chart: await icon(fa.FaChartLine, "#FFFFFF"),
    lock: await icon(fa.FaLock, "#FFFFFF"),
    flag: await icon(fa.FaFlagCheckered, "#FFFFFF"),
    handshake: await icon(fa.FaHandshake, "#FFFFFF"),
    check: await icon(fa.FaCheckCircle, "#FFFFFF"),
    times: await icon(fa.FaTimesCircle, "#FFFFFF"),
    seedling: await icon(fa.FaSeedling, "#FFFFFF"),
    rupee: await icon(fa.FaRupeeSign, "#FFFFFF"),
  };

  // ============ SLIDE 1 — TITLE ============
  let s = pres.addSlide(); s.background = { color: BG };
  // motif: faint orbit rings
  s.addShape(pres.shapes.OVAL, { x: 9.2, y: -1.6, w: 6, h: 6, fill: { color: BG }, line: { color: INDIGO, width: 1, transparency: 70 } });
  s.addShape(pres.shapes.OVAL, { x: 10.2, y: -0.6, w: 4, h: 4, fill: { color: BG }, line: { color: VIOLET, width: 1, transparency: 60 } });
  circleIcon(s, I.bolt, 0.9, 0.85, 0.95, INDIGO);
  s.addText("LeadPilot", { x: 2.0, y: 0.95, w: 6, h: 0.7, fontSize: 26, bold: true, color: INK, fontFace: HFONT });

  s.addText("The first lead engine that refuses\nto give you a lead it can't prove.", {
    x: 0.9, y: 2.5, w: 11.5, h: 2.0, fontSize: 40, bold: true, color: INK, fontFace: HFONT, lineSpacingMultiple: 1.05,
  });
  s.addText("Agentic outbound for the Indian SMB — run by agents that learn how you sell, and prove every lead with cited evidence.", {
    x: 0.9, y: 4.7, w: 11.0, h: 1.0, fontSize: 17, color: ICE, fontFace: BFONT,
  });
  s.addText([
    { text: "Conviction Engine", options: { color: MINT, bold: true } },
    { text: "   ·   ", options: { color: MUTE } },
    { text: "24 autonomous agents", options: { color: ICE } },
    { text: "   ·   ", options: { color: MUTE } },
    { text: "Self-learning", options: { color: ICE } },
  ], { x: 0.9, y: 5.9, w: 11, h: 0.5, fontSize: 14, fontFace: BFONT });
  pageNum(s, 1);

  // ============ SLIDE 2 — PROBLEM ============
  s = pres.addSlide(); s.background = { color: BG };
  s.addText("Every lead tool sells you volume.", { x: 0.9, y: 0.7, w: 11.5, h: 0.8, fontSize: 34, bold: true, color: INK, fontFace: HFONT });
  s.addText("Apollo, Lusha, ZoomInfo hand you 10,000 contacts and a 1% reply rate. The rep drowns, the data rots, the buyer gets spammed.", {
    x: 0.9, y: 1.65, w: 11.4, h: 0.8, fontSize: 17, color: MUTE, fontFace: BFONT });

  const stats = [
    ["10,000+", "contacts dumped per search", CORAL],
    ["~1%", "cold-email reply rate", GOLD],
    ["0", "proof of why any lead fits", INDIGO],
  ];
  stats.forEach((st, i) => {
    const x = 0.9 + i * 4.0;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 2.9, w: 3.6, h: 2.3, fill: { color: CARD }, rectRadius: 0.12, shadow: sh() });
    s.addText(st[0], { x, y: 3.15, w: 3.6, h: 1.0, fontSize: 46, bold: true, color: st[2], align: "center", fontFace: HFONT });
    s.addText(st[1], { x: x + 0.3, y: 4.25, w: 3.0, h: 0.8, fontSize: 14, color: ICE, align: "center", fontFace: BFONT });
  });
  s.addText("The bottleneck was never finding contacts. It's knowing which 5 are worth your morning.", {
    x: 0.9, y: 5.6, w: 11.5, h: 0.8, fontSize: 20, italic: true, bold: true, color: MINT, fontFace: HFONT });
  pageNum(s, 2);

  // ============ SLIDE 3 — INSIGHT ============
  s = pres.addSlide(); s.background = { color: BG2 };
  s.addText("The insight", { x: 0.9, y: 0.7, w: 6, h: 0.5, fontSize: 16, bold: true, color: MINT, fontFace: BFONT, charSpacing: 3 });
  s.addText([
    { text: "Google makes you search.\n", options: { color: MUTE } },
    { text: "TikTok knows what you want before you do.", options: { color: INK } },
  ], { x: 0.9, y: 1.4, w: 11.5, h: 1.6, fontSize: 34, bold: true, fontFace: HFONT, lineSpacingMultiple: 1.08 });
  s.addText("Lead tools are stuck in the Google era — you type a query, you get a list. We built the TikTok algorithm for B2B sales: an agent that watches what you close, who replies, and what you reject, and gets sharper every single day.", {
    x: 0.9, y: 3.4, w: 11.2, h: 1.6, fontSize: 19, color: ICE, fontFace: BFONT, lineSpacingMultiple: 1.15 });
  s.addText([
    { text: "Week 1: ", options: { bold: true, color: MINT } }, { text: "useful.    ", options: { color: ICE } },
    { text: "Week 4: ", options: { bold: true, color: MINT } }, { text: "knows your ICP better than you.    ", options: { color: ICE } },
    { text: "Month 3: ", options: { bold: true, color: MINT } }, { text: "finds deals you'd never have imagined.", options: { color: ICE } },
  ], { x: 0.9, y: 5.5, w: 11.6, h: 0.7, fontSize: 15, fontFace: BFONT });
  pageNum(s, 3);

  // ============ SLIDE 4 — CONVICTION ENGINE (the wedge) ============
  s = pres.addSlide(); s.background = { color: BG };
  s.addText("The wedge: the Conviction Engine", { x: 0.9, y: 0.6, w: 11.5, h: 0.7, fontSize: 30, bold: true, color: INK, fontFace: HFONT });
  s.addText("We inverted the model. Instead of \"here are 500 maybes,\" the agent does this — and refuses to surface anything it can't defend:", {
    x: 0.9, y: 1.45, w: 11.4, h: 0.6, fontSize: 15, color: MUTE, fontFace: BFONT });

  const steps = [
    [I.search, INDIGO, "Decompose", "Extracts your REAL ICP from behaviour — not the one you typed."],
    [I.brain, VIOLET, "Gather evidence", "Pulls cited proof for each candidate from the open web."],
    [I.shield, CORAL, "Red-team", "Tries to DISPROVE its own pick before trusting it."],
    [I.flag, MINT, "Gate & prove", "Only leads with a defensible dossier survive. The rest are killed."],
  ];
  steps.forEach((st, i) => {
    const x = 0.9 + i * 3.05;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 2.3, w: 2.8, h: 3.4, fill: { color: CARD }, rectRadius: 0.1, shadow: sh() });
    circleIcon(s, st[0], x + 0.95, 2.6, 0.9, st[1]);
    s.addText(`${i + 1}. ${st[2]}`, { x: x + 0.15, y: 3.65, w: 2.5, h: 0.5, fontSize: 17, bold: true, color: INK, align: "center", fontFace: HFONT });
    s.addText(st[3], { x: x + 0.2, y: 4.2, w: 2.4, h: 1.3, fontSize: 12.5, color: ICE, align: "center", fontFace: BFONT });
  });
  s.addText("Every lead ships with a proof dossier. Quality is enforced, not promised.", {
    x: 0.9, y: 6.1, w: 11.5, h: 0.6, fontSize: 18, italic: true, bold: true, color: MINT, fontFace: HFONT });
  pageNum(s, 4);

  // ============ SLIDE 5 — DEMO / DOSSIER ============
  s = pres.addSlide(); s.background = { color: BG2 };
  s.addText("Show, don't tell", { x: 0.9, y: 0.6, w: 8, h: 0.6, fontSize: 16, bold: true, color: MINT, charSpacing: 3, fontFace: BFONT });
  s.addText("\"I asked for 5 leads. It returned 3 — and rejected 2, with reasons.\"", {
    x: 0.9, y: 1.2, w: 11.5, h: 0.9, fontSize: 26, bold: true, color: INK, fontFace: HFONT });

  // mock dossier card
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 0.9, y: 2.35, w: 7.2, h: 4.4, fill: { color: CARD }, rectRadius: 0.1, shadow: sh() });
  s.addText([{ text: "Rivet Digital — Mumbai", options: { bold: true, color: INK, fontSize: 19, breakLine: true } },
             { text: "Founder & MD · 22 employees", options: { color: MUTE, fontSize: 13 } }],
    { x: 1.2, y: 2.6, w: 6.6, h: 0.9, fontFace: BFONT });
  s.addShape(pres.shapes.OVAL, { x: 6.9, y: 2.65, w: 1.0, h: 1.0, fill: { color: MINT } });
  s.addText("91", { x: 6.9, y: 2.85, w: 1.0, h: 0.6, fontSize: 28, bold: true, color: BG, align: "center", valign: "middle", fontFace: HFONT });
  s.addText("conviction score", { x: 6.4, y: 3.75, w: 2.0, h: 0.3, fontSize: 10, color: MINT, align: "center", fontFace: BFONT });
  const ev = [
    "Hiring 3 sales roles (Naukri, 4 days ago) → scaling pain",
    "Founder posted on LinkedIn about lead-quality (1 wk ago)",
    "Matches 4/5 of your won-client pattern (size, city, sector)",
    "Verified email on company /contact page — deliverable",
  ];
  s.addText(ev.map((e, i) => ({ text: e, options: { bullet: { code: "2713" }, color: ICE, fontSize: 13, breakLine: true, paraSpaceAfter: 6 } })),
    { x: 1.25, y: 3.75, w: 6.5, h: 2.6, fontFace: BFONT });
  s.addText("Sources cited · 1-click open", { x: 1.25, y: 6.25, w: 6.5, h: 0.3, fontSize: 11, italic: true, color: MUTE, fontFace: BFONT });

  // rejected panel
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 8.4, y: 2.35, w: 4.0, h: 4.4, fill: { color: "201423" }, rectRadius: 0.1, shadow: sh() });
  s.addText("Rejected — and told you why", { x: 8.65, y: 2.6, w: 3.5, h: 0.5, fontSize: 14, bold: true, color: CORAL, fontFace: BFONT });
  s.addText([
    { text: "Apex Media\n", options: { bold: true, color: INK, fontSize: 13 } },
    { text: "No verifiable decision-maker; site dormant 2 yrs.\n\n", options: { color: MUTE, fontSize: 12 } },
    { text: "Zephyr Co.\n", options: { bold: true, color: INK, fontSize: 13 } },
    { text: "Wrong size band; 3 of your last 4 rejects matched this.", options: { color: MUTE, fontSize: 12 } },
  ], { x: 8.65, y: 3.2, w: 3.5, h: 3.3, fontFace: BFONT, lineSpacingMultiple: 1.05 });
  pageNum(s, 5);

  // ============ SLIDE 6 — AGENTIC / AUTONOMY ============
  s = pres.addSlide(); s.background = { color: BG };
  s.addText("It runs itself — with a seatbelt", { x: 0.9, y: 0.6, w: 11.5, h: 0.7, fontSize: 30, bold: true, color: INK, fontFace: HFONT });
  const ag = [
    [I.robot, INDIGO, "Enriches & drafts", "Researches leads overnight, writes outreach in your voice."],
    [I.chart, VIOLET, "A/B tests itself", "Splits variants, picks the winner, retires the loser."],
    [I.handshake, MINT, "Books meetings", "Reactivates dead leads, proposes calendar slots, briefs you pre-call."],
    [I.lock, GOLD, "Trust Ledger", "Every action logged with reasoning + one-click undo."],
  ];
  ag.forEach((a, i) => {
    const col = i % 2, row = Math.floor(i / 2);
    const x = 0.9 + col * 6.1, y = 1.7 + row * 2.4;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w: 5.8, h: 2.1, fill: { color: CARD }, rectRadius: 0.1, shadow: sh() });
    circleIcon(s, a[0], x + 0.35, y + 0.45, 1.0, a[1]);
    s.addText(a[2], { x: x + 1.6, y: y + 0.4, w: 4.0, h: 0.5, fontSize: 19, bold: true, color: INK, fontFace: HFONT });
    s.addText(a[3], { x: x + 1.6, y: y + 0.95, w: 4.0, h: 1.0, fontSize: 13.5, color: ICE, fontFace: BFONT });
  });
  s.addText("Autonomy with a seatbelt — nothing happens silently, everything is reversible.", {
    x: 0.9, y: 6.6, w: 11.5, h: 0.5, fontSize: 15, italic: true, color: MINT, fontFace: BFONT });
  pageNum(s, 6);

  // ============ SLIDE 7 — MOAT (learning) ============
  s = pres.addSlide(); s.background = { color: BG2 };
  s.addText("The moat is the learning", { x: 0.9, y: 0.7, w: 11.5, h: 0.7, fontSize: 30, bold: true, color: INK, fontFace: HFONT });
  // line chart: capability over weeks
  s.addChart(pres.charts.LINE, [{
    name: "Conviction quality", labels: ["Day 1", "Wk 1", "Wk 2", "Wk 4", "Wk 8", "Mo 3"],
    values: [30, 48, 62, 78, 88, 95],
  }], {
    x: 0.7, y: 1.7, w: 7.4, h: 4.6, lineSize: 4, lineSmooth: true,
    chartColors: [MINT], chartArea: { fill: { color: BG2 } }, plotArea: { fill: { color: BG2 } },
    catAxisLabelColor: MUTE, valAxisLabelColor: MUTE,
    valGridLine: { color: "263158", size: 0.5 }, catGridLine: { style: "none" },
    showLegend: false, showValue: false, valAxisMinVal: 0, valAxisMaxVal: 100,
  });
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 8.5, y: 1.9, w: 4.0, h: 4.0, fill: { color: CARD }, rectRadius: 0.1, shadow: sh() });
  s.addText("Why it compounds", { x: 8.8, y: 2.15, w: 3.5, h: 0.5, fontSize: 16, bold: true, color: MINT, fontFace: HFONT });
  s.addText([
    { text: "A user can switch email tools.\n\n", options: { color: ICE, fontSize: 15, breakLine: true } },
    { text: "They cannot switch away from 3 months of an AI that learned their business.\n\n", options: { color: INK, fontSize: 15, bold: true, breakLine: true } },
    { text: "The learning is the lock-in.", options: { color: MINT, fontSize: 16, italic: true, bold: true } },
  ], { x: 8.8, y: 2.7, w: 3.5, h: 3.0, fontFace: BFONT, lineSpacingMultiple: 1.05 });
  pageNum(s, 7);

  // ============ SLIDE 8 — WHY INDIA NOW ============
  s = pres.addSlide(); s.background = { color: BG };
  s.addText("Why India, why now", { x: 0.9, y: 0.6, w: 11.5, h: 0.7, fontSize: 30, bold: true, color: INK, fontFace: HFONT });
  const india = [
    ["64M", "MSMEs — the largest underserved sales market on earth", INDIGO],
    ["20:1", "warm intros beat cold email here — we map the network", MINT],
    ["FY-driven", "buying runs on the financial calendar, not the US one", VIOLET],
  ];
  india.forEach((d, i) => {
    const x = 0.9 + i * 4.0;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 1.8, w: 3.6, h: 2.6, fill: { color: CARD }, rectRadius: 0.12, shadow: sh() });
    s.addText(d[0], { x, y: 2.05, w: 3.6, h: 0.9, fontSize: 40, bold: true, color: d[2], align: "center", fontFace: HFONT });
    s.addText(d[1], { x: x + 0.3, y: 3.05, w: 3.0, h: 1.2, fontSize: 13.5, color: ICE, align: "center", fontFace: BFONT });
  });
  s.addText("Global tools model none of this. We built for it natively — seasonal engine, warm-intro mapper, India data layer, Hinglish-aware messaging.", {
    x: 0.9, y: 4.9, w: 11.5, h: 1.0, fontSize: 17, color: ICE, fontFace: BFONT, lineSpacingMultiple: 1.15 });
  pageNum(s, 8);

  // ============ SLIDE 9 — DIFFERENTIATION TABLE ============
  s = pres.addSlide(); s.background = { color: BG2 };
  s.addText("Honest differentiation", { x: 0.9, y: 0.55, w: 11.5, h: 0.7, fontSize: 30, bold: true, color: INK, fontFace: HFONT });
  const rows = [
    [{ text: "", options: { fill: { color: BG2 } } },
     { text: "Apollo / Lusha", options: { bold: true, color: ICE, fill: { color: CARD } } },
     { text: "Generic \"AI SDR\"", options: { bold: true, color: ICE, fill: { color: CARD } } },
     { text: "LeadPilot", options: { bold: true, color: BG, fill: { color: MINT } } }],
    ["Model", "Database lookup", "Volume autopilot", { text: "Evidence-gated conviction", options: { bold: true, color: INK } }],
    ["Quality", "You filter it", "Spray & pray", { text: "Agent disqualifies its own output", options: { bold: true, color: INK } }],
    ["Trust", "—", "Black box", { text: "Trust ledger + 1-click undo", options: { bold: true, color: INK } }],
    ["Learning", "Static scores", "Light", { text: "Compounds on your behaviour", options: { bold: true, color: INK } }],
    ["Built for", "US enterprise", "US SMB", { text: "Indian SMB, natively", options: { bold: true, color: INK } }],
  ];
  s.addTable(rows, {
    x: 0.9, y: 1.55, w: 11.5, h: 4.9, colW: [2.0, 3.0, 3.0, 3.5],
    fontFace: BFONT, fontSize: 14, color: ICE, valign: "middle", align: "left",
    border: { type: "solid", pt: 1, color: BG2 },
    fill: { color: "16203D" }, rowH: 0.78,
  });
  pageNum(s, 9);

  // ============ SLIDE 9.5 — VS AVA / ARTISAN ============
  s = pres.addSlide(); s.background = { color: BG };
  s.addText("The benchmark: Ava by Artisan (US)", { x: 0.9, y: 0.55, w: 11.5, h: 0.7, fontSize: 28, bold: true, color: INK, fontFace: HFONT });
  s.addText("They proved the autonomous-AI-sales category and raised ~$36M. They just cut pricing 10x and went self-serve — coming down-market. Here's where we still win.", {
    x: 0.9, y: 1.35, w: 11.5, h: 0.7, fontSize: 14, color: MUTE, fontFace: BFONT });

  // Two columns: Ava facts (left) vs LeadPilot edge (right)
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 0.9, y: 2.2, w: 5.7, h: 4.4, fill: { color: "16203D" }, rectRadius: 0.1, shadow: sh() });
  s.addText("Ava / Artisan — mid-2026", { x: 1.2, y: 2.4, w: 5.2, h: 0.5, fontSize: 16, bold: true, color: ICE, fontFace: HFONT });
  s.addText([
    "~$36M raised · Series A led by Glade Brook",
    "Ava 2.0: self-serve, $250/mo (was $2,500), credit-based",
    "300M+ US contact DB · dialer · intent signals",
    "Volume model: source → personalize → send at scale",
    "~250 customers · ~$5M+ ARR · 35 staff (Apr '25)",
    "\"Stop Hiring Humans\" — CEO later called it ragebait",
  ].map((t) => ({ text: t, options: { bullet: true, color: ICE, fontSize: 13, breakLine: true, paraSpaceAfter: 9 } })),
    { x: 1.25, y: 3.0, w: 5.1, h: 3.4, fontFace: BFONT });

  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 6.8, y: 2.2, w: 5.6, h: 4.4, fill: { color: CARD }, rectRadius: 0.1, shadow: sh() });
  s.addShape(pres.shapes.RECTANGLE, { x: 6.8, y: 2.2, w: 0.09, h: 4.4, fill: { color: MINT } });
  s.addText("Where LeadPilot wins", { x: 7.1, y: 2.4, w: 5.0, h: 0.5, fontSize: 16, bold: true, color: MINT, fontFace: HFONT });
  s.addText([
    [{ text: "Quality, not volume. ", options: { bold: true, color: INK } }, { text: "We refuse leads we can't prove; they optimise send-rate.", options: { color: ICE } }],
    [{ text: "India-native. ", options: { bold: true, color: INK } }, { text: "Their 300M DB is US-centric; we built for 64M MSMEs + warm intros.", options: { color: ICE } }],
    [{ text: "Trust ledger. ", options: { bold: true, color: INK } }, { text: "Every autonomous act logged + reversible; theirs is a black box.", options: { color: ICE } }],
    [{ text: "Their own weakness. ", options: { bold: true, color: INK } }, { text: "\"Ragebait\" + spammy-AI reputation — our proof dossier is the antidote.", options: { color: ICE } }],
  ].map((runs) => runs.map((r, i) => ({ ...r, options: { ...r.options, bullet: i === 0 ? true : false, breakLine: i === runs.length - 1, fontSize: 13, paraSpaceAfter: i === runs.length - 1 ? 11 : 0 } }))).flat(),
    { x: 7.15, y: 3.0, w: 5.0, h: 3.4, fontFace: BFONT });
  pageNum(s, 10);

  // ============ SLIDE 10 — ASK / STATUS ============
  s = pres.addSlide(); s.background = { color: BG };
  s.addShape(pres.shapes.OVAL, { x: -1.6, y: 4.2, w: 6, h: 6, fill: { color: BG }, line: { color: INDIGO, width: 1, transparency: 70 } });
  s.addText("We're not selling more leads.", { x: 0.9, y: 1.0, w: 11.5, h: 0.8, fontSize: 34, bold: true, color: INK, fontFace: HFONT });
  s.addText("We're selling conviction.", { x: 0.9, y: 1.85, w: 11.5, h: 0.9, fontSize: 40, bold: true, color: MINT, fontFace: HFONT });

  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 0.9, y: 3.2, w: 5.6, h: 2.9, fill: { color: CARD }, rectRadius: 0.1, shadow: sh() });
  s.addText("Built & tested", { x: 1.2, y: 3.4, w: 5, h: 0.5, fontSize: 16, bold: true, color: MINT, fontFace: HFONT });
  s.addText([
    "Full agentic stack — 24 agents",
    "Conviction Engine + proof dossiers",
    "Self-learning calibration loop",
    "Trust ledger + autopilot",
  ].map((t) => ({ text: t, options: { bullet: { code: "2713" }, color: ICE, fontSize: 14, breakLine: true, paraSpaceAfter: 7 } })),
    { x: 1.25, y: 3.95, w: 5.0, h: 2.0, fontFace: BFONT });

  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 6.8, y: 3.2, w: 5.6, h: 2.9, fill: { color: "16203D" }, rectRadius: 0.1, shadow: sh() });
  s.addText("Next 90 days", { x: 7.1, y: 3.4, w: 5, h: 0.5, fontSize: 16, bold: true, color: GOLD, fontFace: HFONT });
  s.addText([
    "10 design-partner SMBs",
    "Prove conviction-score → conversion",
    "Publish the correlation",
    "Own the only defensible lead tool",
  ].map((t) => ({ text: t, options: { bullet: { code: "2192" }, color: ICE, fontSize: 14, breakLine: true, paraSpaceAfter: 7 } })),
    { x: 7.15, y: 3.95, w: 5.0, h: 2.0, fontFace: BFONT });

  s.addText("rbrb031031@gmail.com", { x: 0.9, y: 6.5, w: 8, h: 0.4, fontSize: 14, color: MUTE, fontFace: BFONT });
  pageNum(s, 11);

  await pres.writeFile({ fileName: "LeadPilot_Pitch.pptx" });
  console.log("WROTE LeadPilot_Pitch.pptx");
})();
