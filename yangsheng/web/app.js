"use strict";
const $ = (s) => document.querySelector(s),
  $$ = (s) => Array.from(document.querySelectorAll(s));
const main = $("#workspace"),
  dlg = $("#modal"),
  picker = $("#picker");
let token = location.hash.slice(1);
try {
  if (token) sessionStorage.setItem("localStudioSession", token);
  else token = sessionStorage.getItem("localStudioSession") || "";
} catch {}
history.replaceState(null, "", location.pathname);
let state = "home",
  active = "setup",
  job = {},
  titles = {},
  info = null,
  choices = {},
  run = null,
  synthetic = false,
  projectTitle = "";
let busy = false,
  timer,
  focusRow = 0,
  plane = "orth",
  activeBG = 0,
  primary = 0,
  note = [],
  pickerMode,
  consent = false,
  connected = true;
let prefs = { provider: "deepseek", engine: "deepseek-flash", key: "", focus: "persistence" };
const PI = Math.PI,
  colors = ["#167468", "#71659c", "#b77731"],
  axes = ["Shared response", "Pair versus third", "Within pair"];
const iconPaths = {
  plus: "M12 5v14M5 12h14",
  open: "M3 18V6a2 2 0 0 1 2-2h5l3 3h6a2 2 0 0 1 2 2v1M3 19l3-8h16l-3 9H4Z",
  key: "M15.5 3a5.5 5.5 0 1 1-1.7 10.7L11 16.5H8v3H4v-4l6.3-6.3A5.5 5.5 0 0 1 15.5 3Zm1.6 3.9h.1",
  book: "M12 6c-3-2-6-2-10-1v14c4-1 7-1 10 1 3-2 6-2 10-1V5c-4-1-7-1-10 1Zm0 0v14",
  next: "M4 12h15m-6-6 6 6-6 6",
  arrow: "M5 19 19 5M7 5h12v12",
  back: "M20 12H5m6-6-6 6 6 6",
  x: "M5 5l14 14M5 19 19 5",
  close: "M12 2v9m6-5a9 9 0 1 1-12 0",
  leaf: "M12 22V2m0 14C5 16 3 12 3 7c7 0 9 3 9 9Zm0-4c7 0 9-4 9-9-7 0-9 3-9 9Z",
  data: "M4 4h16v16H4zM4 10h16M4 15h16M10 4v16",
  draw: "M5 20 19 4M5 4l14 16M3 12h18M5 4a2 2 0 1 1-4 0 2 2 0 0 1 4 0M23 20a2 2 0 1 1-4 0 2 2 0 0 1 4 0",
  geometry: "M12 2 3 7v10l9 5 9-5V7L12 2Zm0 10L3 7m9 5 9-5m-9 5v10M7 5l9 5",
  persistence: "M3 6h5c4 0 4 12 8 12h5M3 18h5c4 0 4-12 8-12h5M18 3l3 3-3 3m0 6 3 3-3 3",
  molecular:
    "M4 6a3 3 0 1 0 6 0 3 3 0 0 0-6 0ZM15 7a3 3 0 1 0 6 0 3 3 0 0 0-6 0ZM9 18a3 3 0 1 0 6 0 3 3 0 0 0-6 0ZM9 8l7-1m1 3-4 5M8 9l3 6",
  transfer: "M4 3v18m0-4 6-7 4 4 7-9M16 5h5v5M3 21h18",
  export: "M5 10v10h14V10M12 3v12m-4-4 4 4 4-4",
  import: "M5 15v5h14v-5m-7 0V3m-5 5 5-5 5 5",
  save: "M4 3h12l5 5v13H4V3Zm4 0v7h8V3M8 21v-7h9v7",
  pencil: "M3 21l2-6L17 3l4 4L9 19l-6 2Zm11-15 4 4",
  file: "M5 3h9l5 5v13H5ZM14 3v6h5M8 13h8m-8 4h6",
  view: "M2 12C6 3 18 3 22 12 18 21 6 21 2 12Zm7 0a3 3 0 1 0 6 0 3 3 0 0 0-6 0",
  check: "m4 13 5 5L20 6",
  spoke: "M12 2v4m0 12v4M2 12h4m12 0h4M5 5l3 3m8 8 3 3M5 19l3-3m8-8 3-3",
  lock: "M5 10h14v11H5Zm3 0V7a4 4 0 0 1 8 0v3m-4 4v3",
  disk: "M3 18v3h18v-3M12 3v12M7 11l5 5 5-5",
  sample: "M8 3h8m-6 0v7l-6 9c-.7 1 .1 2 1 2h14c1 0 1.7-1 1-2l-6-9V3M7 15h10",
  guide: "M3 4h7l2 2 2-2h7v15h-7l-2 2-2-2H3ZM12 6v15",
  dots: "M4 6h3M4 12h3M4 18h3M11 6h9M11 12h9M11 18h9",
};
const icon = (name, size = 18) =>
  `<svg class="ico" width="${size}" height="${size}" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" fill="none" aria-hidden="true"><path d="${iconPaths[name] || iconPaths.file}"/></svg>`;
const esc = (x) =>
  String(x ?? "").replace(
    /[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c],
  );
const fmt = (x, n = 3) =>
  Number.isFinite(x)
    ? x
        .toFixed(n)
        .replace(/^-0\.0+$/g, (m) => m.slice(1))
        .replace("-", "−")
    : "—";
const pct = (x, n = 1) => (Number.isFinite(x) ? fmt(x * 100, n) + "%" : "—");
const pval = (x) => (Number.isFinite(x) ? (x < 0.001 ? "<0.001" : fmt(x)) : "—");
const signed = (x, n = 3) => (Number.isFinite(x) ? (x > 0 ? "+" : "") + fmt(x, n) : "—");
const band = (x, fn = fmt) => (x && x[0] != null ? fn(x[0]) + " to " + fn(x[1]) : "—");
const tag = (s, c = "") => `<span class="tag ${c}">${esc(s)}</span>`;
const act = (type, txt, ic = "", cl = "btn", extra = "") =>
  `<button type="button" class="${cl}" data-act="${type}" ${extra}>${ic ? icon(ic) : ""}${txt}</button>`;
const just = (type, txt, ic) => act(type, "", ic, "iconbtn", `aria-label="${txt}" title="${txt}"`);
const tab = (a, t) => act("tab:" + a, t, "next", "btn");
const empty = (h, p, btn = "") =>
  `<section class="card stack emptypane"><span class="emblem">${icon("geometry", 29)}</span><h2>${h}</h2><p>${p}</p>${btn}</section>`;
const legend = () =>
  `<div class="legend">${axes.map((s, i) => `<span><i class="swatch" style="background:${colors[i]}"></i>${s}</span>`).join("")}</div>`;
const stats = (arr) =>
  `<div class="statrow">${arr.map(([a, b, c]) => `<div class="stat"><b>${esc(a)}</b><div class="big">${esc(b)}</div><small>${esc(c)}</small></div>`).join("")}</div>`;
const table = (cols, rows, name = "Results") =>
  rows.length
    ? `<div class="tablebox" tabindex="0"><table aria-label="${esc(name)}"><thead><tr>${cols.map((k) => `<th>${esc(k)}</th>`).join("")}</tr></thead><tbody>${rows.map((r) => `<tr>${r.map((v, i) => `<td class="${i && String(v).match(/^[0-9.+%−— <]*$/) ? "num" : ""}">${v}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`
    : '<p class="desc">No records match this view.</p>';
const segment = (labels, on, cmd) =>
  `<div class="segment">${labels.map(([v, text]) => act(cmd + ":" + v, esc(text), "", v == on ? "on" : "", `aria-pressed="${v == on}"`)).join("")}</div>`;
const select = (id, title, opts, value, extra = "") =>
  `<label>${esc(title)}<select id="${id}" ${extra}>${opts
    .map((o) => {
      let [v, t] = Array.isArray(o) ? o : [o, o];
      return `<option value="${esc(v)}" ${v == value ? "selected" : ""}>${esc(t)}</option>`;
    })
    .join("")}</select></label>`;
const num = (id, title, v, min, max, step = 1) =>
  `<label>${title}<input type="number" required id="${id}" value="${esc(v)}" min="${min}" max="${max}" step="${step}" data-set="${id}"></label>`;
const check = (id, title, v, attrs = "") =>
  `<label class="check"><input type="checkbox" id="${id}" ${v ? "checked" : ""} ${attrs}><span>${title}</span></label>`;
function toast(msg) {
  clearTimeout(timer);
  $("#toast").textContent = msg;
  $("#toast").hidden = false;
  timer = setTimeout(() => ($("#toast").hidden = true), 4400);
}
function modal(title, content, large = false) {
  dlg.className = large ? "large" : "";
  dlg.innerHTML = `<div class="dhead"><h2 id="dtitle">${esc(title)}</h2>${just("dismiss", "Close dialog", "x")}</div><div class="dbody stack"><div class="callout err" id="modalError" hidden role="alert"></div>${content}</div>`;
  dlg.setAttribute("aria-labelledby", "dtitle");
  if (!dlg.open) dlg.showModal();
  dlg.scrollTop = 0;
}
function closeModal() {
  if (dlg.open) dlg.close();
  dlg.innerHTML = "";
}
async function post(path, body = {}, binary = false) {
  if (!token) throw new Error("Start Yangsheng again from the launcher to get a private session.");
  let reply;
  try {
    reply = await fetch("/" + path, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Studio": token },
      body: JSON.stringify(body),
      cache: "no-store",
      credentials: "omit",
    });
  } catch {
    throw new Error(
      "The local studio has stopped. Save a copy of your project, relaunch Yangsheng and open the saved project.",
    );
  }
  if (!reply.ok) {
    let e = await reply.json().catch(() => ({}));
    throw new Error(e.error || "The studio could not finish this operation.");
  }
  return binary ? reply.blob() : reply.json();
}
function reportError(e) {
  const spot = dlg.open ? $("#modalError") : $("#pageError");
  if (spot) {
    spot.textContent = e.message;
    spot.hidden = false;
    spot.scrollIntoView({ block: "nearest" });
  } else toast(e.message);
}
async function work(label, fn, text = "") {
  if (busy) return;
  busy = true;
  $("#hover").hidden = true;
  const inDialog = dlg.open;
  if (inDialog) {
    dlg.querySelectorAll("button:not(:disabled)").forEach((b) => {
      b.dataset.locked = "1";
      b.disabled = true;
    });
    $("#modalError").hidden = false;
    $("#modalError").className = "callout";
    $("#modalError").textContent = label + "…";
  } else {
    $("#busyLabel").textContent = label;
    $("#busyText").textContent = text;
    $("#busy").hidden = false;
    $("#header").inert = main.inert = true;
  }
  try {
    await fn();
    if (inDialog && $("#modalError")) $("#modalError").hidden = true;
  } catch (e) {
    if ($("#modalError")) $("#modalError").className = "callout err";
    reportError(e);
  } finally {
    busy = false;
    $("#busy").hidden = true;
    $("#header").inert = main.inert = false;
    dlg.querySelectorAll("[data-locked]").forEach((b) => {
      delete b.dataset.locked;
      b.disabled = false;
    });
  }
}
function download(data, name, type = "application/json") {
  const u = URL.createObjectURL(data instanceof Blob ? data : new Blob([data], { type })),
    a = document.createElement("a");
  a.href = u;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(u), 30000);
}
function header() {
  $("#header").innerHTML =
    `<div class="topbar"><div class="flex"><button class="brand" data-act="home" aria-label="Yangsheng home"><img src="logo.svg" alt=""><span class="brandword">Yangsheng</span></button><span class="brand-sub">PEPTIDE RESPONSE STUDIO</span></div>
 <nav class="actions" aria-label="Project and preferences">${state === "home" ? act("pick:project", '<span class="opt">Open project</span>', "open", "navbtn", 'title="Open project" aria-label="Open project"') : act("save", '<span class="opt">Save project</span>', "save", "navbtn", `title="Save project" aria-label="Save project" ${!job.response && !job.model ? "disabled" : ""}`)}
 ${act("guide", '<span class="opt">Guide</span>', "book", "navbtn", 'title="User guide" aria-label="User guide"')}
 ${act("key", prefs.key ? "Key ready" : "API key", "key", "btn soft", 'aria-label="API key and provider"')}
 ${just("quit", "End local session", "close")}</nav></div>`;
}

function knot() {
  const tau = 2 * PI,
    cos = Math.cos,
    sin = Math.sin;
  function p(t, w = 0) {
    let a = sin(t) + 2 * sin(2 * t),
      b = cos(t) - 2 * cos(2 * t),
      z = -sin(3 * t);
    let dx = cos(t) + 4 * cos(2 * t),
      dy = -sin(t) + 4 * sin(2 * t),
      norm = Math.hypot(dx, dy);
    let twist = 2 * t + 0.24,
      edge = w * 42 * (0.26 + 0.74 * Math.abs(cos(twist)));
    return [
      331 + 92 * (a * 0.96 - b * 0.28) - (edge * dy) / norm + 15 * w * sin(twist),
      254 + 74 * (a * 0.28 + b * 0.96) + (edge * dx) / norm - 10 * w * cos(twist),
      z,
    ];
  }
  const xy = (a) =>
    a
      .slice(0, 2)
      .map((t) => t.toFixed(1))
      .join(",");
  const track = (a, b, w = 0, n = 32) =>
    Array.from({ length: n + 1 }, (_, i) => xy(p(a + ((b - a) * i) / n, w))).join(" ");
  const stops = [
    [30, 115, 108],
    [91, 165, 144],
    [145, 182, 181],
    [115, 118, 170],
    [157, 142, 194],
    [206, 163, 113],
    [234, 183, 98],
    [111, 164, 132],
    [30, 115, 108],
  ];
  const tone = (t, q = 0, bright = 0) => {
    const d = ((t / tau + 2) % 1) * 8,
      i = Math.floor(d);
    return (
      "rgb(" +
      stops[i]
        .map((c, j) =>
          Math.round(
            Math.min(
              255,
              (c * (i + 1 - d) + stops[i + 1][j] * (d - i)) * (0.94 + 0.13 * -sin(3 * t)) + q * 18 + bright,
            ),
          ),
        )
        .join(",") +
      ")"
    );
  };
  let lines = "",
    dots = "",
    nodes = "",
    orbit = "";
  for (let i = 0; i < 6; i++) {
    let f = 1 - i * 0.091;
    orbit += `<ellipse cx="330" cy="254" rx="${294 * f}" ry="${220 * f}" fill="none" stroke="#89aea0" stroke-width=".75" stroke-opacity="${0.31 - i * 0.032}" ${i === 0 ? 'stroke-dasharray="3 6"' : ""} transform="rotate(-16 330 254)"/>`;
  }
  for (let i = 0; i < 27; i++)
    for (let j = 0; j < 21; j++) {
      let x = 28 + i * 23,
        y = 20 + j * 23;
      if (((x - 330) / 320) ** 2 + ((y - 255) / 247) ** 2 < 1)
        dots += `<circle cx="${x}" cy="${y}" r=".8" fill="#a5beba" opacity=".48"/>`;
    }
  let parts = Array.from({ length: 72 }, (_, i) => [i, p(((i + 0.5) / 72) * tau)[2]]).sort(
    (a, b) => a[1] - b[1],
  );
  for (let [i, z] of parts) {
    let a = (i / 72) * tau,
      b = ((i + 1.02) / 72) * tau,
      c = (a + b) / 2;
    lines += `<polygon fill="${tone(c, 0, 27)}" fill-opacity=".18" points="${track(a, b, -1, 6)} ${track(b, a, 1, 6)}"/>`;
    for (let h = -8; h <= 8; h++)
      lines += `<polyline points="${track(a, b, h / 8, 6)}" stroke="${tone(c, h / 8, h % 2 === 0 ? 0 : 28)}" stroke-width="${Math.abs(h) === 8 ? 1.6 : 1.05}" opacity="${h % 2 === 0 ? 0.98 : 0.8}" fill="none" stroke-linecap="round"/>`;
  }
  for (let [t, k] of [
    [0.16, "A"],
    [0.495, "B"],
    [0.83, "C"],
  ]) {
    let [x, y] = p(t * tau);
    let x2 = x + ((x - 330) / 255) * 69,
      y2 = y + ((y - 254) / 220) * 68;
    nodes += `<g><path d="M${x},${y} L${x2},${y2}" stroke="#3e645b" stroke-width="1" fill="none"/><circle cx="${x}" cy="${y}" r="8" stroke="#f6faf6" fill="${tone(t * tau, 0, -24)}" stroke-width="3"/><circle cx="${x2}" cy="${y2}" r="15" fill="#fffcf4" stroke="#9cb7ae"/><text x="${x2}" y="${y2 + 5}" font-size="15" fill="#163b39" text-anchor="middle" font-family="Georgia">${k}</text></g>`;
  }
  return `<svg viewBox="-58 -74 765 641" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Three intertwined response coordinates, a conceptual illustration">${dots}${orbit}${lines}${nodes}</svg>`;
}
let artwork;
function home() {
  if (!artwork) artwork = knot();
  const topics = [
    ["geometry", "", "Response geometry", "See how much of a response is shared across three agents."],
    [
      "molecular",
      "violet",
      "Peptide evidence",
      "Test a marker with two disjoint sets of peptide measurements.",
    ],
    ["transfer", "gold", "Cohort transfer", "Carry a fixed set of weights into another study or assay."],
  ];
  main.innerHTML = `<section class="home"><div class="home-in">
 <div class="hero"><div class="hero-copy"><div class="overline"><i></i>Peptide pharmacology</div>
 <h1>One drug family.<br><em>Three perspectives.</em></h1>
 <p>Separate shared sensitivity from differences between peptide drugs. Test which molecular markers hold up across assays and cohorts.</p>
 <div class="actions home-actions">${act("new", "New study " + icon("next"), "", "btn primary large")}${act("demo", "Explore example", "sample", "btn large")}${job.response || job.model ? act("resume", "Resume study", "", "link") : ""}</div>
 <div id="pageError" class="callout err" role="alert" style="margin-top:16px" hidden></div></div>
 <div class="hero-art">${artwork}</div></div>
 <div class="home-steps">${topics.map(([ic, c, t, p], i) => `<button data-act="guide:${i + 1}"><span class="emblem ${c}">${icon(ic, 27)}</span><span><h3>${t}</h3><p>${p}</p></span></button>`).join("")}</div>
 <div class="home-foot"><span class="status"><i class="dot"></i>Local analysis on this device</span><span>Yangsheng &nbsp; 1.0.3</span></div></div></section>`;
}
const nav = [
  ["setup", "data", "Study"],
  ["response", "geometry", "Response"],
  ["contexts", "persistence", "Persistence"],
  ["model", "molecular", "Markers"],
  ["transfer", "transfer", "Transfer"],
  ["results", "export", "Results"],
];
function render(reset = true) {
  header();
  $("#hover").hidden = true;
  if (state === "home") home();
  else {
    let index = nav.findIndex((x) => x[0] === active);
    main.innerHTML = `<div class="studio"><aside class="sidebar"><div class="overline">Working study</div>
  <div class="bar"><div class="study-label flex1">${esc(projectTitle || "Untitled study")}</div>${just("rename", "Rename study", "pencil")}</div>
  <nav class="navlist" aria-label="Analysis chapters">${nav.map(([id, ic, name]) => act("tab:" + id, name, ic, "navitem " + (active === id ? "active" : ""), (active === id ? 'aria-current="page" ' : "") + (id !== "setup" && !run ? "disabled" : ""))).join("")}</nav>
  <div class="line"></div>
  <div class="stack tight">${synthetic ? "<div>" + tag("Synthetic example", "gold") + "</div>" : ""}${run ? `<div class="desc"><div class="status"><i class="dot"></i>Analysis complete</div><div class="tabular">${run.id}</div></div>` : ""}
  ${act("pick:project", "Open project", "open", "navbtn")}${act("new", "New study", "plus", "navbtn")}</div></aside>
  <div class="chap"><div id="pageError" role="alert" class="callout err" hidden></div><div id="page"></div></div></div>`;
    $("#page").innerHTML = {
      setup,
      response: responsePage,
      contexts: contextPage,
      model: modelPage,
      transfer: transferPage,
      results: resultPage,
    }[active]();
    if (active === "response" && run?.response) redrawSelection();
  }
  if (reset) {
    window.scrollTo({ top: 0, behavior: "instant" });
    main.focus({ preventScroll: true });
  }
}
function head(title, lead, btn = "") {
  const n = nav.findIndex((v) => v[0] === active) + 1;
  return `<div class="headrow"><div><div class="overline"><i></i>0${n} &nbsp; ${nav[n - 1][2]}</div><h1>${title}</h1><p class="lead">${lead}</p></div>${btn}</div>`;
}

const definitions = {
  response: [
    "Drug responses",
    "One row per specimen, background and agent. Include at least three agents in the same background.",
    "subject,specimen,background,agent,response",
  ],
  markers: [
    "Molecular measurements",
    "Match specimens in wide protein layers or provide a long table of normalized peptide measurements.",
    "specimen,layer,Protein_A,Protein_B",
  ],
  peptide: [
    "Peptide measurements",
    "Use one opaque key per distinct peptide and a normalized value on a comparable scale.",
    "specimen,protein,peptide,value",
  ],
  external: [
    "External cohorts",
    "Link ordered outcomes to the same feature names. Larger values mean a stronger recorded response.",
    "subject,cohort,outcome,Protein_A,Protein_B",
  ],
  model: [
    "Frozen score",
    "A Yangsheng coefficient file exported from a completed marker analysis.",
    "frozen.json",
  ],
};
function box(k) {
  const [name, desc, cols] = definitions[k],
    filled = !!job[k];
  let detail = "";
  if (filled && info) {
    const p = info.panel;
    if (k === "response")
      detail = `${p.units} units · ${p.specimens} specimens · ${p.agents.length} agents · ${p.backgrounds.length} backgrounds`;
    if (k === "markers") detail = `${info.matrix.features} features · ${info.matrix.layers.length} layers`;
    if (k === "external")
      detail = `${info.external.layers.length} cohorts · ${info.external.features} feature columns`;
    if (k === "model") detail = `${info.model} frozen weights per axis`;
  }
  return `<div class="filebox ${filled ? "filled" : ""}" data-drop="${k}">
 <div class="bar"><div class="flex"><span class="title">${name}</span>${k === "markers" || (k === "external" && !job.model) ? tag("Optional", "neutral") : ""}</div>
 ${filled ? just("remove:" + k, "Remove " + name.toLowerCase(), "x") : ""}</div>
 ${filled ? `<div class="fileid">${icon("check", 16)} ${esc(titles[k] || name)}</div><p>${esc(detail)}</p>` : `<p>${desc}</p><code>${esc(cols)}</code>`}
 <div class="actions">${act("pick:" + k, filled ? "Replace" : k === "model" ? "Choose JSON" : "Choose table", "import", "btn minor")}
 ${k !== "model" ? act("paste:" + k, "Paste", "", "link") + act("format:" + k, "Format", "", "link") : ""}</div></div>`;
}
function setup() {
  let p = info?.panel,
    m = info?.matrix,
    c = choices,
    externalOnly = !!job.model;
  let config = "";
  if (p) {
    let eligible = p.design.filter((v) => v.background === c.anchor && v.n > 0).map((v) => v.agent);
    const remaining = eligible.filter((a) => !c.agents.includes(a));
    config += `<div class="stack"><div class="bar"><h3>Arrange the three agents</h3>${tag("A + B vs C", "violet")}</div>
   ${select("anchor", "Reference background", p.backgrounds, c.anchor, 'data-set="anchor"')}
   <div class="formgrid">${["A", "B", "C"].map((l, i) => select("agent" + i, "Agent " + l, Array.from(new Set([...eligible, c.agents[i]])), c.agents[i], `data-position="${i}"`)).join("")}</div>
   <p class="desc">A and B form the reference pair. Their order sets the sign of the within-pair difference. C is the comparator.</p>
   ${eligible.length < 3 ? '<div class="callout warn">This background has fewer than three measured agents. Choose a different reference.</div>' : ""}
   <div class="grid2">${select(
     "mode",
     "Response scale",
     [
       ["rank", "Midranks"],
       ["z", "Continuous z scores"],
     ],
     c.mode,
     'data-set="mode"',
   )}
   ${select(
     "sign",
     "Stronger response is",
     [
       [1, "A higher value"],
       [-1, "A lower value"],
     ],
     c.sign,
     'data-set="sign"',
   )}</div>
   ${check("first", "Use the first complete specimen in lexical ID order per unit", c.first, 'data-set="first"')}
   ${
     remaining.length
       ? `<details><summary>Subtract a reference median (${c.controls.length} selected)</summary><p class="desc">Subtract the same specimen’s median across the selected reference agents from all three drugs in every background. All selected controls must be observed.</p>
   <div class="controls-list">${remaining.map((v, i) => check("control" + i, esc(v), c.controls.includes(v), `data-control="${esc(v)}"`)).join("")}</div></details>`
       : ""
   }
   </div>`;
  }
  if (m) {
    const layers = m.layers.map((k) => k.name);
    config += `<div class="line"></div><div class="stack">
   <div class="bar"><h3>Fit a molecular model</h3>${check("fit", "Enabled", c.fit, 'data-set="fit"')}</div>
   ${
     c.fit
       ? `<div class="grid2">${select("layer", "Training layer", layers, c.layer, 'data-set="layer"')}
       ${select("alternate", "Second test view", [["", "Same measurements only"], ...layers.filter((n) => n !== c.layer)], c.alternate, 'data-set="alternate"')}</div>
    <div class="grid2">${num("minimum", "Min. peptides per value", c.minimum, 0, 50000)}
    ${num("coverage", "Minimum observed fraction", c.coverage, 0.3, 1, "any")}</div>
    <p class="desc">Use 0 when counts are absent. A second view replaces the measurements of held-out units, keeping the fitted coefficients and training scale fixed.</p>
    ${table(
      ["Layer", "Specimens", "Support counts"],
      m.layers.map((v) => [esc(v.name), v.n, v.supported ? "Available" : "Absent"]),
    )}`
       : ""
   }
  </div>`;
  }
  if (externalOnly) {
    config += `<div class="stack"><h3>Check transfer coverage</h3><p>Apply fixed coefficients to cohort ranks with exact, case-sensitive feature matching.</p>
   ${num("coverage", "Minimum observed fraction", c.coverage, 0.3, 1, "any")}<p class="desc">At least half the squared mapped coefficient weight must be measured for a unit to score. The reported intervals condition on these frozen weights and cohort scaling.</p></div>`;
  }
  let advanced = `<details><summary>Resampling and model settings</summary><div class="stack">
  <div class="grid2">${num("seed", "Random seed", c.seed, 0, 2147483647)}${num("repeats", "Uncertainty draws", c.repeats, 49, 9999)}</div>
  ${m && c.fit ? `<div class="formgrid">${num("cycles", "Five-fold cycles", c.cycles, 1, 20)}${num("permutations", "Profile shuffles", c.permutations, 19, 4999)}${num("penalty", "Ridge multiplier", c.penalty, 0.001, 1000, "any")}</div>` : ""}
  <p class="desc">Use more draws to improve simulation precision. Resamples keep each independent unit intact. Larger analyses can run from the command line.</p></div></details>`;
  const loaded = p || externalOnly,
    ready = loaded && (!externalOnly || job.external);
  let coverage = p
    ? `<details class="card"><summary>Inspect the response layout</summary><div class="stack"><p class="desc">Counts refer to observed specimens before matching. ${p.rows} rows were read, including ${p.missing} missing response values.</p>${table(
        ["Background", "Agent", "Observed specimens"],
        p.design.map((v) => [esc(v.background), esc(v.agent), v.n]),
      )}</div></details>`
    : "";
  return (
    head(
      "Set up a study",
      "Use locally stored, deidentified measurements. Match all specimens by exact identifiers. Drag a file onto its section or paste a table.",
      act("guide:0", "Input guide", "book", "btn"),
    ) +
    `<div class="stack">${synthetic ? '<div class="callout warn">This project uses generated teaching measurements. Start a new study to analyse research data.</div>' : ""}
 <div class="settinggrid"><div class="card stack"><div class="bar"><h3>Inputs</h3>${tag("Local only")}</div>
 ${!loaded ? `<div class="segment">${act("entry:response", "Response study", "", "on") + act("entry:model", "Frozen score")}</div>` : ""}
 <div id="loadbox" class="stack">${externalOnly ? box("model") + box("external") : box("response") + (p ? box("markers") + (m ? box("external") : "") : "")}</div>
 ${!loaded ? `<div class="actions">${act("demo", "Load example", "sample", "btn minor")}${act("pick:project", "Open a project", "", "link")}</div>` : ""}
 <p class="desc">CSV or tab-delimited UTF-8. Keep direct identifiers out of the study. Saved projects contain the imported records.</p>
 </div><div class="stack">${
   loaded
     ? `<section class="card stack">${config}${advanced}
 <div class="bar">${act("run", "Run analysis " + icon("next"), "", "btn primary large", ready ? "" : "disabled")}${run ? tag("Results current") : ""}</div>
 ${!ready ? '<p class="desc">Choose an external table before running a frozen score.</p>' : ""}</section>${coverage}`
     : `<section class="card stack halo">
 <div class="overline"><i></i>Study design</div><h2>Start with a matched panel.</h2>
 <p>Use the same endpoint for three agents. Yangsheng pairs measurements within specimens before combining repeat visits from each subject.</p>
 ${designDiagram()}
 <p class="desc">One background is enough for the response map. Additional backgrounds unlock paired comparisons, including cases with just two agents in common.</p>
 <div class="actions">${act("format:response", "Get a CSV template", "disk", "btn minor")}${act("guide:2", "Measurement types", "", "link")}</div></section>`
 }</div></div></div>`
  );
}
function designDiagram() {
  let groups = "";
  for (let i = 0; i < 3; i++) {
    let y = 41 + i * 48;
    groups += `<text x="18" y="${y + 5}">${"ABC"[i]}</text>`;
    for (let j = 0; j < 3; j++) {
      const k = [1, 1, 1, 1, 1, -2, 1, -1, 0][j * 3 + i],
        x = 240 + j * 76;
      if (k)
        groups += `<path d="M50 ${y} C140 ${y} 111 ${41 + j * 48} 180 ${41 + j * 48}" fill="none" stroke="${colors[j]}" opacity=".6" stroke-width="1.3" />`;
      groups += `<circle cx="${x}" cy="${y}" r="16" fill="${colors[j]}" opacity="${k ? 0.16 : 0.03}"/><text x="${x}" y="${y + 5}" text-anchor="middle">${k > 0 ? "+" : ""}${k}</text>`;
    }
    groups += `<circle cx="50" cy="${y}" r="6" fill="#214943"/><circle cx="180" cy="${y}" r="6" fill="${colors[i]}"/><text x="${240 + i * 76}" y="178" text-anchor="middle">${["Shared", "Pair vs C", "A vs B"][i]}</text>`;
  }
  return `<div class="fig"><svg viewBox="0 0 430 195" role="img" aria-label="Relative weights on each of the three axes">${groups}</svg></div>`;
}

function svg(id, title, w, h, content, cl = "") {
  return `<div class="fig"><svg id="${id}" xmlns="http://www.w3.org/2000/svg" class="${cl}" viewBox="0 0 ${w} ${h}" role="img" aria-label="${esc(title)}"><title>${esc(title)}</title>${content}</svg></div>`;
}
const line = (x, y, a, b, c = "#dbe6df", extra = "") =>
  `<line x1="${x}" y1="${y}" x2="${a}" y2="${b}" stroke="${c}" ${extra}/>`;
const txt = (x, y, s, anchor = "middle", more = "") =>
  `<text x="${x}" y="${y}" text-anchor="${anchor}" ${more}>${esc(s)}</text>`;
const bar = (shares) =>
  `<div class="scale" role="img" aria-label="${shares.map((s, i) => axes[i] + " " + pct(s)).join(", ")}">${shares.map((s, i) => `<i style="width:${Math.min(100, Math.max(0, s * 100))}%;background:${colors[i]}"></i>`).join("")}</div>`;
const saveSVG = (id) => act("svg:" + id, "Save SVG", "disk", "btn minor");
function exportSvg(id) {
  const original = $("#" + id),
    node = original.cloneNode(true);
  node.setAttribute("width", node.viewBox.baseVal.width);
  node.setAttribute("height", node.viewBox.baseVal.height);
  node.style.background = "#fff";
  node.querySelectorAll("text").forEach((x) => {
    x.style.fill = "black";
    x.style.fontFamily = "Times New Roman, serif";
    x.style.fontWeight = "bold";
    x.style.fontSize = x.classList.contains("big") ? "30px" : "13px";
  });
  node.querySelectorAll("*").forEach((o) => {
    o.removeAttribute("data-pick");
    o.removeAttribute("data-tip");
    o.removeAttribute("class");
  });
  download(new XMLSerializer().serializeToString(node), "Yangsheng-" + id + ".svg", "image/svg+xml");
}
function dotPlot(id, rows, a, b, ref, title) {
  const L = 177,
    R = 555,
    scale = (v) => L + ((v - a) / (b - a)) * (R - L),
    h = 49 + rows.length * 45,
    ybase = h - 29;
  let o = "";
  for (let t = 0; t <= 4; t++) {
    let f = a + ((b - a) * t) / 4,
      x = scale(f);
    o += line(x, 7, x, ybase, "#dfebe4") + txt(x, ybase + 22, fmt(f, Math.abs(b - a) === 2 ? 1 : 2));
  }
  o += line(scale(ref), 7, scale(ref), ybase, "#758e84", 'stroke-dasharray="4 4"');
  rows.forEach(([name, v, ci, tone], i) => {
    const y = 23 + 45 * i;
    o += txt(2, y + 5, name, "start") + txt(641, y + 5, fmt(v), "end", 'font-weight="600"');
    if (Number.isFinite(v)) {
      if (ci && ci[0] != null)
        o +=
          line(scale(ci[0]), y, scale(ci[1]), y, tone, 'stroke-width="2.5" stroke-linecap="round"') +
          line(scale(ci[0]), y - 4, scale(ci[0]), y + 4, tone) +
          line(scale(ci[1]), y - 4, scale(ci[1]), y + 4, tone);
      o += `<circle cx="${scale(v)}" cy="${y}" r="6.2" fill="${tone}" stroke="#fff" stroke-width="1.7"/>`;
    }
  });
  return svg(id, title, 650, h, o, "wide");
}
function donut(shares) {
  let progress = 0,
    out = "";
  shares.forEach((v, i) => {
    out += `<circle cx="103" cy="106" r="81" stroke="${colors[i]}" stroke-width="23" fill="none" stroke-dasharray="${Math.max(0, v * 100 - 0.65)} 100" stroke-dashoffset="${-progress}" transform="rotate(-90 103 106)" pathLength="100"/>`;
    progress += 100 * v;
    out +=
      `<circle cx="243" cy="${51 + i * 55}" r="5.5" fill="${colors[i]}"/>` +
      txt(257, 56 + i * 55, axes[i], "start") +
      txt(443, 56 + i * 55, pct(v), "end", 'font-weight="650"');
  });
  out += txt(103, 106, pct(shares[0]), "middle", 'class="big"') + txt(103, 130, "shared");
  return svg("composition", "Shares of standardized response variation", 451, 208, out);
}
let angle = -0.72,
  tilt = 0.52;
function cloud() {
  const units = run.response.units,
    three = plane === "space",
    dims = plane === "orth" ? [1, 2] : plane === "shared" ? [0, 1] : [0, 2];
  let s = "",
    coord = [],
    colorBy = three ? 0 : [0, 1, 2].find((i) => !dims.includes(i)),
    limit = Math.max(1, Math.ceil(Math.max(...units.flatMap((r) => r.scores.map(Math.abs)))));
  const cl = (x) => Math.max(0, Math.min(1, x));
  if (three) {
    let xyz = ([a, b, c]) => {
      let l = a * Math.cos(angle) - b * Math.sin(angle),
        p = a * Math.sin(angle) + b * Math.cos(angle);
      return [
        298 + l * 112,
        193 + (p * Math.sin(tilt) - c * Math.cos(tilt)) * 112,
        p * Math.cos(tilt) + c * Math.sin(tilt),
      ];
    };
    for (let k = 0; k < 3; k++) {
      for (let u of [-1, 1])
        for (let v of [-1, 1]) {
          let p = [u, v];
          p.splice(k, 0, -1);
          let q = p.slice();
          q[k] = 1;
          let [a, b] = xyz(p),
            [x, y] = xyz(q);
          s += line(a, b, x, y, "#c7dcd4", 'stroke-width="1"');
        }
      let p = [0, 0, 0];
      p[k] = 1.15;
      let [x, y] = xyz(p);
      s +=
        line(298, 193, x, y, colors[k], 'stroke-width="2"') +
        txt(x + (x > 298 ? 7 : -7), y + 3, ["S", "P", "W"][k], x > 298 ? "start" : "end", 'font-weight="bold"');
    }
    coord = units.map((r) => xyz(r.scores.map((x) => x / limit)));
    s += txt(298, 391, "Equal axis limits   ±" + limit + "     ·     S shared    P pair vs C    W within pair");
  } else {
    const reach = (j) => Math.max(0.5, Math.ceil(2 * Math.max(...units.map((r) => Math.abs(r.scores[j])))) / 2);
    const xmax = reach(dims[0]),
      ymax = reach(dims[1]);
    const X = (v) => 311 + (v / xmax) * 237,
      Y = (v) => 179 - (v / ymax) * 151;
    for (let h = -2; h <= 2; h++) {
      let v = (xmax * h) / 2,
        w = (ymax * h) / 2,
        x = X(v),
        y = Y(w);
      s +=
        line(x, Y(-ymax), x, Y(ymax), h ? "#e2eae5" : "#8da9a3", h ? "" : 'stroke-dasharray="4 3"') +
        line(X(-xmax), y, X(xmax), y, h ? "#e2eae5" : "#8da9a3", h ? "" : 'stroke-dasharray="4 3"') +
        txt(x, 353, v) +
        txt(59, y + 4, w, "end");
    }
    s +=
      txt(311, 384, axes[dims[0]] + " (score)") +
      txt(16, 179, axes[dims[1]] + " (score)", "middle", 'transform="rotate(-90 16 179)"');
    coord = units.map((r) => [X(r.scores[dims[0]]), Y(r.scores[dims[1]]), 0]);
  }
  let ids = units.map((_, i) => i).sort((i, j) => coord[i][2] - coord[j][2]);
  for (let i of ids) {
    const u = units[i],
      [x, y, z] = coord[i],
      v = u.scores[colorBy],
      q = cl(0.5 + (Math.abs(v) / limit) * 0.48);
    let tip = u.subject + "\n" + axes.map((k, j) => k + "  " + fmt(u.scores[j])).join("\n");
    s += `<circle data-pick="${i}" data-tip="${esc(tip)}" cx="${x.toFixed(2)}" cy="${y.toFixed(2)}" r="${(units.length > 800 ? 3.1 : 5.5) + z * 0.7}" opacity="${q}" fill="${v < 0 ? "#8674ab" : "#1a816d"}" stroke="#fff" stroke-width=".7"/>`;
  }
  return (
    svg("map", "Response coordinates, one point per independent unit", 600, 405, s, "med") +
    `<div class="legend"><span><i class="swatch" style="background:#8674ab"></i>Negative ${axes[colorBy].toLowerCase()}</span><span><i class="swatch" style="background:#1a816d"></i>Nonnegative</span></div>`
  );
}
function redrawSelection() {
  const a = run.response.units[focusRow];
  if (!a) return;
  $("#map .picked")?.classList.remove("picked");
  let el = $(`#map [data-pick="${focusRow}"]`);
  if (el) {
    el.classList.add("picked");
    el.parentNode.appendChild(el);
  }
  $("#unitChoose").value = focusRow;
  $("#chosen").innerHTML =
    `<div class="bar"><b>${esc(a.subject)}</b>${tag(a.replicates + " specimen" + (a.replicates === 1 ? "" : "s"), "neutral")}</div>
 <div class="terms">${axes.map((k, i) => `<span>${k}</span><strong>${signed(a.scores[i])}</strong>`).join("")}</div>
 <div class="line"></div><small>Oriented measurements before scaling</small>
 <div class="terms">${choices.agents.map((s, i) => `<span>${"ABC"[i]} · ${esc(s)}</span><strong>${fmt(a.raw[i])}</strong>`).join("")}</div>`;
}
function noResponse() {
  return (
    head("Frozen score", "This project uses an exported molecular score.") +
    empty(
      "View the external evaluation",
      "The source study and response measurements stay with their original project.",
      tab("transfer", "View cohorts"),
    )
  );
}
function responsePage() {
  if (!run?.response) return noResponse();
  let a = run.response,
    sh = a.axes.map((v) => v.share),
    z = run.sensitivity,
    ags = choices.agents;
  return (
    head(
      "Three response coordinates",
      `${esc(choices.anchor)} · ${a.n} independent units from ${a.specimens} specimens. The two contrasts partition the variation left after measuring the shared response.`,
      act("guide:1", "Read the axes", "book", "btn"),
    ) +
    `<div class="stack"> <section class="chart-grid">
 <div class="card stack h-fill"><div class="bar"><h3>Response map</h3>${saveSVG("map")}</div>
  ${segment(
    [
      ["orth", "Two contrasts"],
      ["shared", "Shared × pair"],
      ["both", "Shared × within"],
      ["space", "3D"],
    ],
    plane,
    "plane",
  )}
  <div class="stack" id="cloud">${cloud()}</div>
  ${plane === "space" ? `<div class="grid2"><label>Rotation<input id="angle" type="range" min="-3.14" max="3.14" step=".01" value="${angle}"></label><label>Elevation<input id="tilt" type="range" min="-1.48" max="1.48" step=".01" value="${tilt}"></label></div>` : ""}
  <p class="desc">Select a point or choose a unit to inspect its three source measurements. Each point has equal weight.</p>
 </div>
 <div class="stack">
 <section class="card stack tight"><div class="bar"><h3>Variation</h3>${saveSVG("composition")}</div>${donut(sh)}
 ${table(
   ["Coordinate", "95% interval", "Shuffle P"],
   a.axes.map((v, i) => [axes[i], band(v.ci, pct), esc(pval(v.p))]),
 )}</section>
 <section class="card stack tight">${select(
   "unitChoose",
   "Inspect a unit",
   a.units.map((v, i) => [i, v.subject]),
   focusRow,
 )}
 <div id="chosen" class="stack tight"></div></section>
 </div></section>
 <section class="card stack"><h3>Change the reference pair</h3>
 <p class="desc">Reordering the drugs preserves the shared component. Compare the two contrast shares under each pairing.</p>
 ${table(
   ["First pair", "Third agent", "Shared", "Pair vs C", "Within pair", "Composition"],
   z.rotations.map((v) => [
     esc(ags[v.order[0]] + " + " + ags[v.order[1]]),
     esc(ags[v.order[2]]),
     ...v.shares.map((x) => pct(x)),
     bar(v.shares),
   ]),
 )}
 <details><summary>Rank correlations between agents</summary>${table(
   ["Agent", ...ags],
   a.correlations.map((z, i) => [esc(ags[i]), ...z.map((v) => fmt(v))]),
 )}</details>
 <details><summary>Leave one unit out</summary><div class="stack">
 <p class="desc">Share changes after removing each unit, ordered by the largest absolute change. For panels over 650 units, this diagnostic is skipped.</p>
 ${table(
   ["Omitted unit", ...axes],
   z.influence.map((v) => [esc(v.subject), ...v.changes.map((x) => signed(x * 100, 2) + " pp")]),
 )}</div></details>
 ${
   run.substitutions.length
     ? `<details><summary>Substitute another measured agent</summary><div class="stack"><p class="desc">Each row compares the original trio and a single replacement on exactly the same complete specimens. Shares refer to the shared axis.</p>
 ${table(
   ["Incoming", "Replaces", "Units", "Reference", "After replacement", "Change"],
   run.substitutions.map((v) => [
     esc(v.incoming),
     esc(v.replaced),
     v.n,
     pct(v.baseline),
     pct(v.share),
     signed(v.delta * 100, 2) + " pp",
   ]),
 )}</div></details>`
     : ""
 }
 </section><div class="bar">${tab("setup", "Edit study")}${tab("contexts", "Compare backgrounds")}</div></div>`
  );
}

function contextPage() {
  if (!run.response) return noResponse();
  const all = run.response.contexts,
    live = all.filter((c) => c.metrics),
    v = live[activeBG];
  const parts = run.pairs;
  let output = head(
    "Persistence across backgrounds",
    "Profile overlap compares three shares of variation. Rank correlation asks whether the same units retain their order. Each comparison uses its own matched intersection.",
    act("guide:1", "Interpretation", "book", "btn"),
  );
  if (!all.length)
    return (
      output +
      empty(
        "One background in this study",
        "Add another measured background to assess paired rank persistence. You can continue to marker modelling with one background.",
        tab("model", "View markers"),
      )
    );
  if (v) {
    const a = v.metrics.map((x) => x.anchor_share),
      b = v.metrics.map((x) => x.other_share);
    output += `<div class="stack"><section class="card stack"><div class="grid2"><div><h3>Paired comparison</h3><p class="desc">Reference · ${esc(choices.anchor)}</p></div>
   ${select(
     "whichBG",
     "Compare against",
     live.map((b, i) => [i, b.background]),
     activeBG,
   )}</div>
   ${stats([
     ["Matched units", v.n, v.specimens + " specimens"],
     ["Profile overlap", pct(v.overlap), band(v.interval, pct)],
     ["Shared rank ρ", fmt(v.metrics[0].rho), band(v.metrics[0].ci)],
     ["Within-pair ρ", fmt(v.metrics[2].rho), band(v.metrics[2].ci)],
   ])}
   <div class="stack tight">${legend()}<small>Reference</small>${bar(a)}<small>Comparison</small>${bar(b)}</div></section>
   <section class="card stack">
   <div class="bar"><h3>Rank persistence with 95% intervals</h3>${saveSVG("carry")}</div>
   ${dotPlot(
     "carry",
     v.metrics.map((r, j) => [axes[j], r.rho, r.ci, colors[j]]),
     -1,
     1,
     0,
     "Rank persistence across backgrounds",
   )}
   ${table(
     ["Coordinate", "Reference", "Comparison", "Spearman ρ", "95% interval", "Holm P"],
     v.metrics.map((x, i) => [
       axes[i],
       pct(x.anchor_share),
       pct(x.other_share),
       fmt(x.rho),
       band(x.ci),
       esc(pval(x.holm)),
     ]),
   )}
   ${table(
     ["Paired gap", "Difference", "95% paired interval"],
     v.gaps.map((x, i) => ["Shared − " + axes[i + 1].toLowerCase(), signed(x.gap), band(x.ci)]),
   )}
   <p class="desc">Intervals resample units together across backgrounds. A gap above zero indicates better rank persistence of the shared coordinate. A constant coordinate has no rank correlation.</p>
   </section></div>`;
  }
  return (
    output +
    `<div class="bump"></div><div class="stack">
 <section class="card stack"><h3>Complete and partial panels</h3>
 ${table(
   ["Background", "Matched units", "Profile overlap", "Coverage"],
   all.map((b) => [esc(b.background), b.n, pct(b.overlap), esc(b.reason || "Complete trio")]),
 )}
 <p class="desc">An observed pair remains testable even when the third agent is absent. The two-agent contrast is re-estimated on its own matching set.</p>
 ${table(
   ["Comparison", "First − second", "Units", "Rank ρ", "95% interval", "Holm P"],
   parts.map((k) => [
     esc(k.background),
     esc(k.agents.join(" − ")),
     k.n,
     fmt(k.rho),
     band(k.ci),
     esc(pval(k.holm)),
   ]),
 )}</section>
 <div class="bar">${tab("response", "Response map")}${tab("model", "View marker model")}</div></div>`
  );
}
function activeAxis() {
  return segment(
    axes.map((a, i) => [i, a]),
    primary,
    "axis",
  );
}
function modelRows(query = "") {
  const m = run.model;
  let v = m.features
    .filter((k) => k.feature.toLowerCase().includes(query.toLowerCase()))
    .sort((a, b) => Math.abs(b.coefficients?.[primary] ?? -0) - Math.abs(a.coefficients?.[primary] ?? -0));
  return table(
    [
      "Feature",
      "Measured",
      "Peptides¹",
      "Second view ρ",
      "Folds retained",
      "Top marker²",
      "Ridge weight",
      "Sign stability³",
    ],
    v.map((x) => [
      esc(x.feature),
      x.n,
      x.peptides == null ? "—" : fmt(x.peptides, 1),
      fmt(x.agreement),
      x.retained + "/" + m.folds.length,
      x.picked[primary],
      signed(x.coefficients?.[primary], 4),
      x.retained ? pct(Math.abs(x.sign_sum[primary]) / x.retained, 0) : "—",
    ]),
  );
}
function modelPage() {
  const m = run.model;
  if (!m)
    return (
      head("Molecular markers", "Fit a model on a study with marker measurements.") +
      empty(
        "No training matrix here",
        job.model
          ? "This study carries a frozen score. You can inspect its transfer across cohorts."
          : "Add a molecular layer for at least 15 independent units and enable model fitting.",
        job.model ? tab("transfer", "View cohorts") : tab("setup", "Add measurements"),
      )
    );
  const v = m.metrics[primary],
    alt = !!v.alternate;
  const dots = m.metrics.flatMap((r, i) => [
    [["Ridge S", "Ridge P", "Ridge W"][i], r.ridge.c, null, colors[i]],
    ["Single marker", r.single.c, null, "#536564"],
    ...(alt ? [["Second view", r.alternate.c, null, "#b0a091"]] : []),
  ]);
  return (
    head(
      "Molecular prediction",
      "Evaluate unseen units in five held-out folds. Refit the marker ranking, empirical scales and ridge coefficients inside every training set.",
      act("guide:2", "How it works", "book", "btn"),
    ) +
    `<div class="stack">
 <section class="card stack"><div class="bar"><h3>Held-out concordance</h3>${saveSVG("prediction")}</div>
 ${activeAxis()}
 ${stats([["Training units", m.n, m.specimens + " paired specimens"], ["Ridge C", fmt(v.ridge.c), "Holm P " + pval(v.ridge.holm)], ["Single marker C", fmt(v.single.c), "Selected in each fold"], alt ? ["Second view C", fmt(v.alternate.c), "Change " + signed(v.change)] : ["Features", m.frozen.features.length, "Retained in final fit"]])}
 <p class="desc">${esc(choices.layer)}${alt ? " &nbsp; → &nbsp; " + esc(choices.alternate) : ""} &nbsp; · &nbsp; ${choices.cycles} cycles &nbsp; · &nbsp; ${choices.permutations} profile permutations. The dotted reference at 0.5 indicates chance ordering.</p>
 ${dotPlot("prediction", dots, 0, 1, 0.5, "Held-out concordance by coordinate and measurement view")}
 <p class="desc">S denotes shared response, P the pair versus C, and W the within-pair contrast. Only pairs in the same held-out fold are compared. Tied predictions count as one half.</p>
 ${table(
   [
     "Coordinate",
     "Ridge C",
     "Null 95% range",
     "Holm P",
     "Single C",
     ...(alt ? ["Second view C"] : []),
     "Pair events",
   ],
   m.metrics.map((x, i) => [
     axes[i],
     fmt(x.ridge.c),
     band(x.ridge.null),
     esc(pval(x.ridge.holm)),
     fmt(x.single.c),
     ...(alt ? [fmt(x.alternate.c)] : []),
     x.pairs,
   ]),
 )}
 <details><summary>Inspect training and test splits</summary>${table(
   ["Cycle", "Fold", "Training", "Held out", "Features", ...axes],
   m.folds.map((f) => [f.repeat, f.fold, f.train, f.test, f.features, ...f.ridge.map((v) => fmt(v))]),
 )}</details>
 </section>
 <section class="card stack"><div class="bar"><h3>Marker profiles</h3>${saveSVG("fingerprint")}</div>
 <p class="desc">The largest absolute ridge weights for ${axes[primary].toLowerCase()} are shown first. Compare each feature’s marginal rank association with its fitted weight after joint modelling.</p>
 ${fingerprint()}<p class="desc">Teal bars extend toward positive values and violet bars toward negative values. These in-sample summaries describe fitted weights. Held-out validation is reported above.</p></section>
 <section class="card stack"><div class="bar"><h3>Marker measurements</h3><label class="qsearch"><input type="search" id="markerSearch" aria-label="Find a feature" placeholder="Find a feature"></label></div>
 ${activeAxis()}<div id="markerTable">${modelRows()}</div>
 <p class="desc">¹ Median recorded peptide count per specimen where supplied. ² Number of folds selecting the strongest single marker. ³ Absolute sum of coefficient signs divided by retained folds. These summaries describe model behaviour, not causal effects.</p></section>
 <div class="bar">${act("frozen", "Save frozen score", "disk", "btn")}${tab("transfer", "Transfer to cohorts")}</div></div>`
  );
}
function transferPage() {
  let output = head(
    "Frozen score transfer",
    "Rank markers within each external cohort without using outcomes. Read concordance on the recorded response scale and check how much coefficient weight was available.",
    act("guide:3", "Mapping guide", "book", "btn"),
  );
  if (!run.transfer)
    return (
      output +
      empty(
        "Check a score in another cohort",
        run.frozen
          ? "Add an external cohort file with matching marker names. The fitted score can also be saved for later work."
          : "Fit a model or load a frozen score, then add the external table.",
        tab("setup", "Open study settings"),
      )
    );
  const t = run.transfer,
    rows = t.filter((v) => v.metrics);
  return (
    output +
    `<div class="stack"><section class="card stack"><div class="bar"><h3>Association with outcome order</h3>${rows.length ? saveSVG("external") : ""}</div>
 ${activeAxis()}
 ${
   rows.length
     ? dotPlot(
         "external",
         rows.map((r, j) => [
           "Cohort " + (j + 1),
           r.metrics[primary].c,
           r.metrics[primary].ci,
           colors[primary],
         ]),
         0,
         1,
         0.5,
         "External concordance and conditional intervals",
       )
     : ""
 }
 ${table(
   ["ID", "External cohort", "Scored", "Mapped features", "Weight retained", "C", "95% interval", "Holm P"],
   rows.map((v, i) => {
     let x = v.metrics[primary];
     return [
       "Cohort " + (i + 1),
       esc(v.cohort),
       x.n + " / " + v.available,
       v.mapped + " / " + v.total_features,
       pct(x.retention),
       fmt(x.c),
       band(x.ci),
       esc(pval(x.holm)),
     ];
   }),
 )}
 ${t
   .filter((v) => v.reason)
   .map((v) => `<div class="callout warn">${esc(v.cohort)} · ${esc(v.reason)}</div>`)
   .join("")}
 <p class="desc">A concordance of 0.5 is chance ordering. The same statistic is the area under the receiver operating characteristic curve for binary outcomes. The direction is fixed before transfer. Group associations cannot determine individual treatment benefit.</p>
 </section><section class="card stack"><h3>Mapping inventory</h3>
 ${t
   .map(
     (
       v,
     ) => `<details><summary>${esc(v.cohort)} &nbsp; ${v.mapped} of ${v.total_features} features</summary><div class="stack">
 <p class="desc">${v.labelled} labelled units of ${v.available}. Matched features are variable and meet the cohort coverage threshold.</p>
 <p>${esc(v.features.join(", ") || "No exact matches")}</p>
 <small>Unavailable or excluded</small><p>${esc(run.frozen.features.filter((g) => !v.features.includes(g)).join(", ") || "None")}</p>
 ${
   v.metrics
     ? table(
         ["Coordinate", "Units", "Levels", "Comparable pairs", "Weight retained", "C"],
         v.metrics.map((x, j) => [axes[j], x.n, x.levels, x.pairs, pct(x.retention), fmt(x.c)]),
       )
     : ""
 }
 </div></details>`,
   )
   .join("")}</section>
 <div class="bar">${act("frozen", "Save frozen score", "disk", "btn")}${tab("results", "Review and export")}</div></div>`
  );
}
function reviews() {
  return note.length
    ? note
        .map(
          (n) =>
            `<div class="callout violet stack tight"><div>${tag(n.id, "violet")} <strong>${esc(evidenceName(n.id))}</strong></div><p>${esc(n.reading)}</p><p><b>Suggested check</b> &nbsp; ${esc(n.check)}</p></div>`,
        )
        .join("")
    : "";
}
function evidenceName(k) {
  const j = Number(k.slice(1)) - 1;
  return k === "A"
    ? "Response variation"
    : k[0] === "B"
      ? run.response.contexts[j]?.background
      : k[0] === "M"
        ? axes[j]
        : run.transfer[j]?.cohort;
}
function resultPage() {
  const meta = Object.entries(run.hashes).map(([k, v]) => [esc(k), `<span class="tabular">${esc(v)}</span>`]);
  return (
    head(
      "Results and export",
      "Choose a compact research summary or save a complete working project. Model keys and optional review notes stay outside the files.",
      act("report", "HTML report", "file", "btn"),
    ) +
    `<div class="stack"><div class="grid2">
 <section class="card stack h-fill halo"><div class="overline">Analysis archive</div><h2>Export the evidence</h2>
 <p>Download a print-ready HTML summary, editable CSV results, settings and input fingerprints. A fitted model adds a frozen score.</p>
 ${check("includeUnits", "Include unit IDs, per-unit scores and model predictions in this ZIP", false)}
 <p class="desc">The standard archive contains study-level labels and molecular feature names. Check these before sharing.</p>
 <div class="actions">${act("archive", "Download ZIP", "disk", "btn primary")}${run.frozen ? act("frozen", "Frozen score", "save", "btn") : ""}</div></section>
 <section class="card stack h-fill"><div class="overline">Local project</div><h2>Continue another day</h2>
 <p>Save all original input tables and settings together. Reopen this file from the home screen to repeat the analysis.</p>
 <p class="desc">This unencrypted project contains the study records. Keep it in an approved location.</p>
 <div class="actions">${act("save", "Save project", "save", "btn")}${act("inputs", "Input tables", "disk", "btn")}</div></section></div>
 <section class="card stack"><div class="bar"><h3>Optional model review</h3>${tag("Aggregate results only")}</div>
 <p>A methods review can point to specific statistics and suggest follow-up checks. Inspect the exact message before sending. Names and study records are excluded. The computed results stay fixed.</p>
 <div class="actions">${act("preview", "Preview message", "view", "btn primary")}${act("key", "API settings", "key", "btn")}</div>
 ${reviews()}</section>
 <section class="card stack"><h3>Reproducibility</h3><p>Run ${run.id} · Yangsheng ${run.version} · Seed ${choices.seed} · ${choices.repeats} resamples</p>
 <details><summary>SHA-256 fingerprints</summary>${table(["Input", "Fingerprint"], meta)}</details>
 <details><summary>Settings</summary><pre>${esc(JSON.stringify(choices, null, 2))}</pre></details></section></div>`
  );
}

function showKey(provider = prefs.provider) {
  const remote = ["deepseek", "openai"].includes(provider),
    same = prefs.provider === provider;
  const engine = same
    ? prefs.engine
    : { deepseek: "deepseek-flash", openai: "gpt-4.1-mini", ollama: "", studio: "" }[provider];
  modal(
    "API key and provider",
    `<p>All statistical tools work offline. Configure one optional model to review aggregate results.</p>
 ${select(
   "provider",
   "Provider",
   [
     ["deepseek", "DeepSeek"],
     ["openai", "OpenAI"],
     ["ollama", "Ollama · local"],
     ["studio", "LM Studio · local"],
   ],
   provider,
 )}
 <label>Model identifier<input id="engine" maxlength="120" autocorrect="off" autocomplete="off" spellcheck="false" value="${esc(engine)}" placeholder="Enter a model ID"></label>
 ${remote ? `<label>API key<input id="secret" type="password" maxlength="512" autocapitalize="none" autocorrect="off" spellcheck="false" autocomplete="new-password" placeholder="Paste an API key"><small>Kept in this tab’s memory until cleared, closed or reloaded. A provider change requires its own key.</small></label>` : `<p class="callout">Use a local chat-completions model at 127.0.0.1 on port ${provider === "ollama" ? 11434 : 1234}. Remote keys are never sent to this port.</p>`}
 <p class="desc">Choose Results and then Preview message to authorize a single request. Saving settings makes no network request. Your provider may charge for a review.</p>
 <div class="bar">${act("forget", "Clear settings", "", "link")}${act("remember", "Use in this tab", "check", "btn primary")}</div>`,
  );
  if (remote && same) $("#secret").value = prefs.key;
}
function guide(k = 0) {
  const sections = [
    [
      "Start a study",
      `<p>Prepare deidentified CSV or TSV tables in UTF-8. Keep identifiers as text and use a decimal point. Leave missing numbers blank. Drag each file to its area or paste a table. Each specimen must belong to one independent unit.</p>
 <p>In Study, select a reference background and three agents. Specify whether higher or lower values indicate greater response. Compare measurements on a common scale in each background.</p>
 <div class="actions">${["response", "markers", "peptide", "external"].map((k) => act("format:" + k, definitions[k][0], "file", "btn minor")).join("")}</div>
 <p>At least eight complete independent units are required. Visits are matched by specimen ID and averaged within each subject. Optional lexical ordering is a sensitivity check. It does not infer dates.</p>`,
    ],
    [
      "Response coordinates",
      `<p>Use the first two agents for the pair and the last for the comparator. The reference is recomputed within the exact intersection for each paired comparison.</p>
 <pre>Shared S         (A + B + C) / √3
Pair versus C    (A + B − 2C) / √6
Within pair      (A − B) / √2</pre>
 <p>A, B and C are standardized midranks or standardized continuous responses. The variance of each coordinate divided by three is its share of total variation. Shares sum to one. A share near one third is expected after independent shuffling.</p>
 <p>Overlap sums the minima of corresponding shares. Even perfect overlap can coexist with a different ordering of subjects. Spearman ρ compares paired ranks. Paired gaps compare shared persistence to each contrast.</p>
 <p>Intervals are bootstrap percentiles. Holm correction applies separately across the three-axis persistence tests, the two-agent tests and the ridge tests. Overlap and substitution are descriptive. No contrast alone measures drug synergy.</p>`,
    ],
    [
      "Peptides and models",
      `<p>Use normalized measurements taken independently of response. Keep identifiers, treatment labels and post-treatment data outside the features. For long peptide input, supply one anonymous key per peptide and externally normalized measurements. The same key must always map to one protein.</p>
 <p>Alternating keys in a reproducible hash order define disjoint peptide halves within each protein. Protein values are medians. Set a minimum peptide count for a measurement. Test one half after training on the other. Comparable scales are essential.</p>
 <p>A model needs 15 matched units. In each training set, features must meet coverage and vary. Training empirical ranks are standardized and missing features assigned their training mean. The ridge penalty is the training count times the multiplier. The baseline picks the largest absolute training association per coordinate.</p>
 <p>C compares ordering within held-out folds, skipping outcome ties. Shuffles reassign intact response triplets and refit model weights. The null range describes chance results. Repeated folds reuse the same people or lines.</p>
 <div class="actions">${act("format:markers", "Wide layers", "file", "btn minor")}${act("format:peptide", "Peptide table", "file", "btn minor")}</div>`,
    ],
    [
      "Transfer and export",
      `<p>To reuse a score, open a new study and choose Frozen score. Supply an external table with numeric outcomes, with higher values representing the direction of interest.</p>
 <p>Each cohort supplies its own unlabelled ranks. Names match exactly. At least half the mapped squared weight must be measured per unit. At least five units and two outcome levels are needed for concordance. Intervals hold the model and transformation fixed. Check weight retention before interpreting performance.</p>
 <p>Save project includes source data and settings. It never stores provider credentials. All exported files are unencrypted. Use secure storage for sensitive records.</p>
 <p>Yangsheng supports retrospective research on measurements. It is not for diagnosis or individual treatment selection.</p>
 <div>${act("format:external", "External cohort", "file", "btn minor")}</div>`,
    ],
  ];
  modal(
    "Studio guide",
    segment(
      sections.map(([s], i) => [i, String(i + 1)]),
      k,
      "guide",
    ) +
      `<h3>${sections[k][0]}</h3>${sections[k][1]}<div class="bar">${k > 0 ? act("guide:" + (k - 1), "Previous", "back", "btn") : act("dismiss", "Close", "", "btn")}${k < 3 ? act("guide:" + (k + 1), "Next", "next", "btn primary") : act("dismiss", "Done", "check", "btn primary")}</div>`,
    true,
  );
}
function format(k) {
  const [name, desc, h] = definitions[k];
  const examples = {
    response: "U01,S01,Reference,A,0.61\nU01,S01,Reference,B,0.53\nU01,S01,Reference,C,0.48",
    markers: "S01,Layer 1,0.46|3,-0.82|2\nS01,Layer 2,0.59|2,-0.91|3",
    peptide: "S01,Protein_A,P001,0.68\nS01,Protein_A,P002,0.53",
    external: "U01,Study A,1,0.29,-0.55\nU02,Study A,0,-0.72,0.48",
  };
  modal(
    name,
    `<p>${desc}</p><pre>${esc(h + "\n" + examples[k])}</pre>
 <p class="desc">Illustrative rows. Templates contain column names only. Use at least eight complete units for response analysis and fifteen for model training.</p>
 ${k === "markers" ? "<p>Enter a number or a value followed by | and a positive support count. Rename the example protein columns. Use one row per specimen and measurement layer.</p>" : ""}
 <div class="actions">${act("template:" + k, "Download template", "disk", "btn primary")}${k === "markers" ? act("format:peptide", "Long peptide format", "", "btn") : ""}${act("dismiss", "Close", "", "link")}</div>`,
  );
}
async function preview() {
  const p = await post("preview", { id: run.id, focus: prefs.focus });
  modal(
    "Preview aggregate review",
    `<div class="bar">${tag(prefs.provider + " · " + prefs.engine)}${act("key", "Change provider", "key", "link")}</div>
 ${select(
   "reviewFocus",
   "Question",
   [
     ["persistence", "Population overlap and individual ranks"],
     ["measurement", "Measurement support"],
     ["transfer", "Transfer to new cohorts"],
   ],
   prefs.focus,
 )}
 <p class="desc">These are the exact prompt messages. Only anonymous summary rows with at least eight units are included. The selected model also receives its model ID.</p>
 <pre>${esc(JSON.stringify(p.messages, null, 2))}</pre>
 ${check("approve", "Send these messages once to the selected provider. I have permission to share the displayed aggregates.", false)}
 <div class="actions">${act("send", "Send for review", "next", "btn primary", "disabled")}${act("dismiss", "Cancel", "", "btn")}</div>`,
    true,
  );
}

function invalidate() {
  run = null;
  note = [];
  focusRow = 0;
  activeBG = 0;
  primary = 0;
  plane = "orth";
}
function safeData(x) {
  let o = {};
  for (let k of ["response", "markers", "external", "model"]) if (x[k] != null && x[k] !== "") o[k] = x[k];
  return o;
}
async function take(data, names, opts = {}, isDemo = false, title = "", reset = false) {
  const x = safeData(data),
    next = x.response || x.model ? await post("inspect", { ...x, settings: opts }) : null;
  invalidate();
  info = next;
  job = x;
  choices = next?.settings || next?.defaults || {};
  titles = names;
  projectTitle = title;
  synthetic = isDemo;
  state = "study";
  active = "setup";
  closeModal();
  render(reset);
}
async function importFile(kind, text, filename) {
  if (!text.trim()) throw Error("This file is empty.");
  if (kind === "project") {
    let x;
    try {
      x = JSON.parse(text);
    } catch {
      throw Error("Choose a valid JSON study file.");
    }
    if (
      x?.format !== "Yangsheng/1" ||
      !x.tables ||
      (!x.tables.response && !x.tables.model) ||
      ("settings" in x && (!x.settings || typeof x.settings !== "object" || Array.isArray(x.settings)))
    )
      throw Error("Choose a project saved by Yangsheng. Load frozen coefficients from the Study page.");
    if (["response", "markers", "external", "model"].some((key) => key in x))
      throw Error("Keep all project inputs in the tables object.");
    await take(
      x.tables,
      {},
      x.settings || {},
      x.example === true,
      typeof x.title === "string" ? x.title.slice(0, 90) : "",
      true,
    );
    return;
  }
  let data = { ...job },
    opts = { ...choices },
    names = { ...titles };
  if (kind === "model") {
    try {
      data = { model: JSON.parse(text) };
    } catch {
      throw Error("Choose an exported frozen.json file.");
    }
    if (!data.model || typeof data.model !== "object")
      throw Error("This file does not contain a frozen score.");
    opts = {};
    names = {};
  } else if (kind === "response") {
    data = { response: text };
    names = {};
    opts = {};
  } else {
    data[kind] = text;
    if (kind === "markers") {
      delete opts.layer;
      delete opts.alternate;
      delete opts.minimum;
      opts.fit = true;
      delete data.external;
      delete names.external;
    }
  }
  names[kind] = filename;
  let title =
    kind === "response" || kind === "model" ? filename.replace(/\.[^.]+$/, "").slice(0, 90) : projectTitle;
  await take(data, names, opts, false, title);
}
function selectFile(kind) {
  pickerMode = kind;
  picker.value = "";
  picker.accept = kind === "project" || kind === "model" ? ".json" : ".csv,.tsv,.txt";
  picker.click();
}
async function loadFile(kind, file) {
  if (!file) return;
  await work("Checking table structure", async () => {
    if (file.size > 64 * 1024 * 1024) throw Error("Choose a file smaller than 64 MB.");
    let value;
    try {
      value = new TextDecoder("utf-8", { fatal: true, ignoreBOM: !["project", "model"].includes(kind) }).decode(await file.arrayBuffer());
    } catch {
      throw Error("Save the table as UTF-8 CSV or TSV before importing it.");
    }

    await importFile(kind, value, file.name);
  });
}
function setChoice(el) {
  if (!info) return;
  if (el.dataset.control !== undefined) {
    choices.controls = [...$$("[data-control]:checked")].map((e) => e.dataset.control);
    el.closest("details").querySelector("summary").textContent =
      `Subtract a reference median (${choices.controls.length} selected)`;
  } else if (el.dataset.position !== undefined) {
    let pos = Number(el.dataset.position),
      prev = choices.agents.indexOf(el.value);
    if (prev !== -1) choices.agents[prev] = choices.agents[pos];
    choices.agents[pos] = el.value;
    choices.controls = choices.controls.filter((v) => !choices.agents.includes(v));
  } else {
    let k = el.dataset.set;
    if (!k) return;
    if (el.type === "number" && !el.validity.valid) return;
    const v =
      el.type === "checkbox"
        ? el.checked
        : el.type === "number"
          ? el.valueAsNumber
          : k === "sign"
            ? Number(el.value)
            : el.value;
    choices[k] = v;
    if (k === "anchor") {
      choices.background_fit = v;
      choices.controls = [];
      let avail = info.panel.design.filter((x) => x.background === v && x.n > 0).map((x) => x.agent);
      choices.agents = [
        ...new Set([...choices.agents.filter((a) => avail.includes(a)), ...avail, ...choices.agents]),
      ].slice(0, 3);
    }
    if (k === "layer" && choices.alternate === v) choices.alternate = "";
    if (k === "fit" && !v && job.external) {
      choices.fit = true;
      el.checked = true;
      toast("Remove the external cohort table before disabling the model.");
      return;
    }
  }
  invalidate();
  if (["anchor", "fit", "layer"].includes(el.dataset.set) || el.dataset.position !== undefined) render(false);
  else {
    $$(".navitem").forEach((b) => (b.disabled = b.dataset.act !== "tab:setup"));
    $(".sidebar .desc")?.remove();
    $$(".chap .tag")
      .filter((t) => t.textContent === "Results current")
      .forEach((t) => t.remove());
  }
}
function validSettings() {
  for (let el of $$("[data-set]"))
    if (!el.checkValidity()) {
      let d = el.closest("details");
      if (d) d.open = true;
      el.reportValidity();
      return false;
    }
  return true;
}
async function analyse() {
  if (!validSettings()) return;
  await work(
    "Estimating response and uncertainty",
    async () => {
      let result = await post("run", { ...job, settings: choices });
      invalidate();
      run = result;
      choices = JSON.parse(JSON.stringify(result.settings));
      active = run.response ? "response" : "transfer";
      render();
    },
    "Matching specimens, resampling independent units and fitting any requested models on this device.",
  );
}
async function begin(cmd) {
  await work("Opening study", async () => {
    await post("clear");
    if (cmd === "demo") {
      const x = await post("demo");
      await take(
        x,
        { response: "response.csv", markers: "markers.csv", external: "external.csv" },
        x.settings,
        true,
        "Teaching example",
        true,
      );
    } else await take({}, {}, {}, false, "", true);
  });
}
function replaceCheck(cmd) {
  if (!job.response && !job.model) return begin(cmd);
  modal(
    "Replace this study?",
    `<p>This closes the active study and its results. Save the project first to keep the imported tables and settings.</p>
 <div class="actions">${act("save", "Save a copy", "save", "btn")}${act("begin:" + cmd, "Continue", "next", "btn primary")}${act("dismiss", "Cancel", "", "link")}</div>`,
  );
}
async function onAction(command) {
  const [cmd, arg] = command.split(":");
  if (cmd === "dismiss") {
    closeModal();
    return;
  }
  if (cmd === "home") {
    state = "home";
    render();
    return;
  }
  if (cmd === "resume") {
    state = "study";
    render();
    return;
  }
  if (cmd === "new" || cmd === "demo") {
    await replaceCheck(cmd);
    return;
  }
  if (cmd === "begin") {
    closeModal();
    if (arg === "pick") {
      selectFile("project");
      return;
    }
    await begin(arg);
    return;
  }
  if (cmd === "save") {
    if ((!job.response && !job.model) || !validSettings()) return;
    let obj = {
      format: "Yangsheng/1",
      example: synthetic,
      title: projectTitle,
      tables: job,
      settings: choices,
    };
    download(JSON.stringify(obj, null, 2), "Yangsheng-project.json");
    return;
  }
  if (cmd === "rename") {
    modal(
      "Study title",
      `<label>Name this local project<input type="text" id="studyTitle" value="${esc(projectTitle)}" maxlength="90" placeholder="Untitled study"></label><div>${act("renameDone", "Apply", "check", "btn primary")}</div>`,
    );
    return;
  }
  if (cmd === "renameDone") {
    projectTitle = $("#studyTitle").value.trim();
    closeModal();
    render(false);
    return;
  }
  if (cmd === "entry") {
    $("#loadbox").innerHTML = box(arg);
    $$(".settinggrid .segment button").forEach((x) => x.classList.toggle("on", x.dataset.act === command));
    return;
  }
  if (cmd === "pick") {
    if (arg === "project" && (job.response || job.model)) return replaceCheck("pick");
    if (
      (arg === "response" && job.markers) ||
      (arg === "markers" && job.external) ||
      (arg === "model" && job.external)
    ) {
      modal(
        "Replace linked tables?",
        `<p>Replacing this input also clears its linked measurements and previous results. Save a copy if you need the current study.</p><div class="actions">${act("save", "Save a copy", "save", "btn")}${act("choose:" + arg, "Choose replacement", "next", "btn primary")}</div>`,
      );
      return;
    }
    selectFile(arg);
    return;
  }
  if (cmd === "choose") {
    closeModal();
    selectFile(arg);
    return;
  }
  if (cmd === "paste") {
    let name = definitions[arg][0];
    modal(
      "Paste " + name.toLowerCase(),
      `<p>Start with the column names. Use comma or tab separators.</p>
   <label>Table<textarea id="pasted" placeholder="${esc(definitions[arg][2])}" spellcheck="false"></textarea></label>
   <p class="desc">Replacing a table clears its linked inputs and current results.</p><div>${act("pasted:" + arg, "Use table", "check", "btn primary")}</div>`,
    );
    return;
  }
  if (cmd === "pasted") {
    await work("Checking table", () => importFile(arg, $("#pasted").value, "Pasted " + arg));
    return;
  }
  if (cmd === "remove") {
    modal(
      "Remove input?",
      `<p>Removing this table also removes any linked tables and analysis results from the active project. The original files stay on disk.</p><div class="actions">${act("removeNow:" + arg, "Remove input", "", "btn danger")}${act("dismiss", "Cancel", "", "btn")}</div>`,
    );
    return;
  }
  if (cmd === "removeNow") {
    let data = { ...job },
      opts = { ...choices };
    delete data[arg];
    delete titles[arg];
    if (["response", "model"].includes(arg)) {
      data = {};
      opts = {};
    }
    if (arg === "markers") {
      delete data.external;
      delete opts.layer;
      opts.alternate = "";
      opts.minimum = 0;
    }
    await work("Removing input", async () => {
      await post("clear");
      await take(data, titles, opts, synthetic, projectTitle);
    });
    return;
  }
  if (cmd === "guide") {
    guide(Number(arg || 0));
    return;
  }
  if (cmd === "format") {
    format(arg);
    return;
  }
  if (cmd === "template") {
    download(definitions[arg][2] + "\r\n", "Yangsheng-" + arg + ".csv", "text/csv");
    return;
  }
  if (cmd === "tab") {
    if (arg === "setup" || run) {
      active = arg;
      render();
    }
    return;
  }
  if (cmd === "key") {
    showKey();
    return;
  }
  if (cmd === "forget") {
    prefs = { provider: "deepseek", engine: "deepseek-flash", key: "", focus: "persistence" };
    closeModal();
    header();
    toast("Provider settings cleared.");
    return;
  }
  if (cmd === "remember") {
    const key = $("#secret")?.value.trim() || "",
      provider = $("#provider").value,
      engine = $("#engine").value.trim();
    if (!/^[a-zA-Z0-9][a-zA-Z0-9_./:@\-]{0,119}$/.test(engine)) throw Error("Enter a valid model identifier.");
    if ($("#secret") && !/^[\x21-\x7e]{8,512}$/.test(key)) throw Error("Enter a provider key without spaces.");
    prefs = { provider, key, engine, focus: prefs.focus };
    closeModal();
    header();
    toast("Settings saved in this tab.");
    return;
  }
  if (cmd === "run") {
    await analyse();
    return;
  }
  if (cmd === "plane") {
    plane = arg;
    render(false);
    return;
  }
  if (cmd === "axis") {
    primary = Number(arg);
    render(false);
    return;
  }
  if (cmd === "svg") {
    exportSvg(arg);
    return;
  }
  if (cmd === "preview") {
    await work("Preparing aggregate message", preview);
    return;
  }
  if (cmd === "send") {
    if (!$("#approve")?.checked) return;
    if (!prefs.key && ["openai", "deepseek"].includes(prefs.provider)) {
      showKey();
      return;
    }
    await work("Waiting for the selected model", async () => {
      let data = await post("review", { ...prefs, id: run.id, consent: true });
      note = data.notes;
      closeModal();
      render(false);
      $(".callout.violet")?.scrollIntoView({ block: "nearest" });
    });
    return;
  }
  if (cmd === "inputs") {
    modal(
      "Input tables",
      `<p>These files contain the full input records. Store them securely.</p><div class="stack">${Object.keys(
        job,
      )
        .map((k) => act("raw:" + k, definitions[k][0], "disk", "btn"))
        .join("")}</div>`,
    );
    return;
  }
  if (cmd === "raw") {
    if (arg === "model") download(JSON.stringify(job.model, null, 2), "frozen.json");
    else
      download(
        job[arg],
        "Yangsheng-" + arg + (job[arg].split("\n")[0].includes("\t") ? ".tsv" : ".csv"),
        "text/plain",
      );
    return;
  }
  if (cmd === "frozen") {
    download(JSON.stringify(run.frozen, null, 2), "frozen.json");
    return;
  }
  if (cmd === "archive" || cmd === "report") {
    await work("Preparing files", async () => {
      const priv = cmd === "archive" && $("#includeUnits").checked;
      download(
        await post(cmd === "report" ? "report" : "bundle", { id: run.id, private: priv }, true),
        "Yangsheng-" + run.id + (priv ? "-private" : "") + (cmd === "report" ? ".html" : ".zip"),
      );
    });
    return;
  }
  if (cmd === "quit") {
    modal(
      "End this local session?",
      `<p>Closing the studio releases the loaded data and clears the provider key. Save an active project before closing.</p><div class="actions">${job.response || job.model ? act("save", "Save project", "save", "btn") : ""}${act("end", "End session", "", "btn danger")}${act("dismiss", "Cancel", "", "link")}</div>`,
    );
    return;
  }
  if (cmd === "end") {
    try {
      await post("quit");
    } catch {}
    try {
      sessionStorage.removeItem("localStudioSession");
    } catch {}
    token = "";
    prefs.key = "";
    job = {};
    choices = {};
    info = null;
    run = null;
    titles = {};
    artwork = null;
    note = [];
    connected = false;
    closeModal();
    $("#header").innerHTML = "";
    main.innerHTML = empty(
      "Session ended",
      "You can close this tab. Start Yangsheng again to open a saved study.",
    );
    return;
  }
}

document.addEventListener("click", (e) => {
  if (busy) return;
  const a = e.target.closest("button[data-act]"),
    unit = e.target.closest("[data-pick]");
  if (a && !a.disabled) onAction(a.dataset.act).catch(reportError);
  if (unit) {
    focusRow = Number(unit.dataset.pick);
    redrawSelection();
  }
});
document.addEventListener("change", (e) => {
  const t = e.target;
  if (t === picker) {
    loadFile(pickerMode, t.files[0]);
    return;
  }
  if (t.id === "unitChoose") {
    focusRow = Number(t.value);
    redrawSelection();
  } else if (t.id === "whichBG") {
    activeBG = Number(t.value);
    render(false);
  } else if (t.id === "provider") {
    showKey(t.value);
  } else if (t.id === "reviewFocus") {
    prefs.focus = t.value;
    work("Preparing message", preview);
  } else if (t.id === "approve") $('[data-act="send"]').disabled = !t.checked;
  else if (t.closest(".chap")) setChoice(t);
});
document.addEventListener("input", (e) => {
  const t = e.target;
  if (t.id === "markerSearch") $("#markerTable").innerHTML = modelRows(t.value);
  if (t.id === "angle" || t.id === "tilt") {
    if (t.id === "angle") angle = Number(t.value);
    else tilt = Number(t.value);
    $("#cloud").innerHTML = cloud();
    redrawSelection();
  }
});
document.addEventListener("pointermove", (e) => {
  const p = e.target.closest("[data-tip]"),
    h = $("#hover");
  if (!p || busy || dlg.open) {
    h.hidden = true;
    return;
  }
  h.textContent = p.dataset.tip;
  h.hidden = false;
  h.style.left = Math.max(6, Math.min(innerWidth - h.offsetWidth - 10, e.clientX + 14)) + "px";
  h.style.top = Math.max(6, Math.min(innerHeight - h.offsetHeight - 10, e.clientY + 14)) + "px";
});
window.addEventListener("scroll", () => ($("#hover").hidden = true), true);
dlg.addEventListener("cancel", (e) => {
  if (busy) e.preventDefault();
  else dlg.innerHTML = "";
});
for (let ev of ["dragover", "dragleave", "drop"])
  document.addEventListener(ev, (e) => {
    if (!e.dataTransfer?.types.includes("Files")) return;
    e.preventDefault();
    let area = e.target.closest("[data-drop]");
    if (!area || busy || dlg.open) return;
    area.classList.toggle("drag", ev === "dragover");
    if (ev === "drop") {
      if (e.dataTransfer.files.length !== 1) {
        toast("Drop one table at a time.");
        return;
      }
      const k = area.dataset.drop;
      if (job[k]) {
        toast("Use Replace to change a loaded table.");
        return;
      }
      loadFile(k, e.dataTransfer.files[0]);
    }
  });
render();
if (!token)
  reportError(Error("Launch Yangsheng from its desktop shortcut or project folder to open a private session."));
setInterval(() => {
  if (connected && token)
    post("pulse").catch(() => {
      if (connected) toast("Local connection unavailable. Save the project, then reopen the studio.");
    });
}, 45000);

function fingerprint() {
  const rows = run.model.features
    .filter((r) => r.coefficients)
    .sort((a, b) => Math.abs(b.coefficients[primary]) - Math.abs(a.coefficients[primary]))
    .slice(0, 12);
  let h = 95 + rows.length * 31,
    g = "";
  const wm = Math.max(0.001, ...rows.flatMap((a) => a.coefficients.map(Math.abs)));
  const rm = Math.max(0.001, ...rows.flatMap((a) => a.association.filter(Number.isFinite).map(Math.abs)));
  g += txt(4, 44, "Marker", "start");
  for (let j = 0; j < 3; j++) {
    let x = 155 + j * 209;
    g +=
      txt(x + 100, 18, axes[j], "middle", 'font-weight="600"') +
      txt(x + 47, 44, "Rank ρ") +
      txt(x + 150, 44, "Weight");
    g += line(x + 3, 55, x + 199, 55, colors[j], 'stroke-width="2"');
  }
  rows.forEach((r, i) => {
    let y = 75 + i * 31;
    const short = r.feature.length > 17 ? r.feature.slice(0, 15) + "…" : r.feature;
    g += txt(4, y + 4, short, "start") + line(4, y + 15, 780, y + 15, "#e9efec");
    for (let j = 0; j < 6; j++) {
      let k = Math.floor(j / 2),
        x = 202 + 209 * k + (j % 2) * 103;
      let v = (j % 2 ? r.coefficients : r.association)[k];
      if (!Number.isFinite(v)) {
        g += txt(x, y + 3, "—");
        continue;
      }
      let d = (v / (j % 2 ? wm : rm)) * 40;
      g +=
        `<rect x="${x - 42}" y="${y - 7}" rx="4" width="84" height="14" fill="#f0f4f3"/><rect data-tip="${esc(r.feature)} · ${axes[k]} · ${signed(v, 4)}" x="${Math.min(x, x + d)}" y="${y - 5}" width="${Math.abs(d)}" height="10" rx="2" fill="${v >= 0 ? colors[0] : colors[1]}"/>` +
        line(x, y - 9, x, y + 9, "#3a5152");
    }
  });
  g += txt(2, h - 5, "Half-width = ±" + fmt(rm) + " for ρ and ±" + fmt(wm) + " for weights", "start");
  return svg(
    "fingerprint",
    "Marginal associations and fitted weights for the leading molecular markers",
    792,
    h,
    g,
    "wide",
  );
}
