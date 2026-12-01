/* The viewer's tool rail: a narrow column of tools down the left edge of the canvas, in the manner of
 * VMD's and Chimera's tool windows - Display, Contacts | Motifs, Measure | Surface, Superpose | Scene
 * | Reset. Each opens a small titled palette beside its button, one at a time, that can be dragged,
 * folded to its title bar or closed. The side panel keeps only what is read rather than switched:
 * the structure, its ligand and the residue list.
 */
import { L, store, sidePieces, groupsFor, layerRow, contactBlock, targetPicker, residueScope, actions, icon, noopFold }
  from "./common.js";

const PALETTES = [
  { id: "display", icon: "display", tr: "Gösterim", en: "Display", short: ["Gösterim", "Display"], layers: true },
  { id: "interactions", icon: "interactions", tr: "Etkileşimler", en: "Interactions", short: ["Etkileşim", "Contacts"], layers: true, width: 300 },
  { sep: true },
  { id: "selection", icon: "selection", tr: "Odak ve motifler", en: "Focus and motifs", short: ["Motifler", "Motifs"], width: 300 },
  { id: "measure", icon: "measure", tr: "Ölçüm", en: "Measure", short: ["Ölçüm", "Measure"], width: 280 },
  { sep: true },
  { id: "surfaces", icon: "surfaces", tr: "Yüzeyler", en: "Surfaces", short: ["Yüzey", "Surface"], layers: true },
  { id: "structures", icon: "structures", tr: "Yapı bindir", en: "Superpose", short: ["Bindir", "Superpose"], width: 320 },
  { sep: true },
  { id: "scene", icon: "scene", tr: "Sahne", en: "Scene", short: ["Sahne", "Scene"], width: 250 },
  { sep: true },
  { id: "reset", icon: "reset", tr: "Her şeyi sıfırla", en: "Reset everything", short: ["Sıfırla", "Reset"], width: 260 },
];
const byId = id => PALETTES.find(p => p.id === id);

let shell = null, rail = null, layer = null;
let lastApi = null, lastCtx = null;
let P = {};
const frames = {};                                   // id -> { node, body, scope }
let openSet = new Set(store.get("B.open", ["display"]).slice(0, 1));   // one palette at a time
let folded = new Set(store.get("B.folded", []));
const targets = {};                                  // palette id -> structure id or "all"

export function initModal(m) {
  shell = m.querySelector(".viewport-shell");
  rail = document.createElement("div");
  rail.className = "tp-rail";
  rail.setAttribute("role", "toolbar");
  rail.setAttribute("aria-orientation", "vertical");
  layer = document.createElement("div");
  layer.className = "tp-layer";
  shell.append(layer, rail);
  // Palettes live outside the side panel, so they ask for the layer menu's repaint themselves.
  layer.addEventListener("click", () => setTimeout(() => lastCtx && lastCtx.paintLayers(), 0));
  window.addEventListener("resize", () => { for (const id in frames) clamp(frames[id].node); });
}
export function resetLayout() {
  for (const id in frames) frames[id].body.innerHTML = "";
}
export const foldOnOutsideClick = noopFold;
export function resetSceneMenu() {}

export function renderSceneMenu(host, api) {
  host.hidden = true;
  lastApi = api; lastCtx = api.ctx;
  renderRail();
  for (const p of PALETTES) if (p.layers && openSet.has(p.id)) fillLayers(p);
}

/* ------------------------------------------------------------------ rail */
function renderRail() {
  if (!rail || !lastCtx) return;
  const ctx = lastCtx, { el, VIEW } = ctx;
  rail.innerHTML = "";
  for (const p of PALETTES) {
    if (p.sep) { rail.appendChild(el("span", { class: "tp-sep", role: "separator" })); continue; }
    const isOpen = openSet.has(p.id);
    const measuring = p.id === "measure" && VIEW.isMeasuring();
    const b = el("button", { type: "button", class: "tp-tool" + (isOpen ? " is-open" : "") + (measuring ? " is-engaged" : ""),
      "aria-pressed": String(p.id === "measure" ? measuring : isOpen),
      title: L(ctx, p.tr, p.en) + (measuring && !isOpen ? " - " + L(ctx, "ölçüm sürüyor; paneli açmak için tıklayın", "measuring continues; click to show the panel") : ""),
      "data-pal": p.id }, [icon(el, p.icon), el("span", { class: "tp-tool-label", text: L(ctx, p.short[0], p.short[1]) })]);
    b.addEventListener("click", () => {
      /* Measuring runs only while the Measure palette is open (owner review, 2026-11-30): opening
         it starts measuring, and closing it or opening another palette stops it (setOpen). */
      if (p.id === "measure") {
        const open = !openSet.has("measure");
        if (open && !VIEW.isMeasuring()) actions.measure(P);
        setOpen("measure", open);
      } else setOpen(p.id, !openSet.has(p.id));
      renderRail();
    });
    rail.appendChild(b);
  }
}

/* One palette at a time: opening one closes the one that was open (owner review, 2026-11-30). */
function setOpen(id, on) {
  if (on) { openSet = new Set([id]); folded.delete(id); } else openSet.delete(id);
  // Measuring belongs to the Measure palette: leaving it, by closing it or opening another, stops it.
  if (!openSet.has("measure") && lastCtx && lastCtx.VIEW.isMeasuring()) actions.measure(P);
  store.set("B.open", [...openSet]); store.set("B.folded", [...folded]);
  syncFrames();
}

/* ------------------------------------------------------------------ palettes */
function frame(p) {
  if (frames[p.id]) return frames[p.id];
  const { el } = lastCtx;
  const node = el("section", { class: "tp-pal", "data-pal": p.id, role: "dialog", "aria-label": L(lastCtx, p.tr, p.en) });
  if (p.width) node.style.width = p.width + "px";
  const title = el("span", { class: "tp-pal-title" });
  const fold = el("button", { type: "button", class: "tp-pal-btn", "aria-label": L(lastCtx, "Katla", "Fold"), text: "–" });
  const close = el("button", { type: "button", class: "tp-pal-btn", "aria-label": L(lastCtx, "Kapat", "Close"), text: "×" });
  const head = el("header", { class: "tp-pal-head" }, [title, fold, close]);
  const scope = el("div", { class: "tp-scope" });
  const body = el("div", { class: "tp-pal-body" });
  node.append(head, scope, body);
  fold.addEventListener("click", ev => {
    ev.stopPropagation();
    if (folded.has(p.id)) folded.delete(p.id); else folded.add(p.id);
    store.set("B.folded", [...folded]); syncFrames();
  });
  close.addEventListener("click", ev => {
    ev.stopPropagation();
    setOpen(p.id, false); renderRail();
  });
  dragBy(head, node, p.id);
  resizeWatch.observe(node);
  node.addEventListener("pointerdown", () => raise(node));
  frames[p.id] = { node, body, scope, title, p };
  return frames[p.id];
}

function syncFrames() {
  if (!layer || !lastCtx) return;
  let i = 0;
  for (const p of PALETTES) {
    if (p.sep) continue;
    const want = openSet.has(p.id);
    const f = want ? frame(p) : frames[p.id];
    if (!f) continue;
    if (want) {
      const fresh = !f.node.parentNode;
      if (fresh) { f.node.style.visibility = "hidden"; layer.appendChild(f.node); }
      f.node.classList.toggle("is-folded", folded.has(p.id));
      f.title.innerHTML = "";
      f.title.append(icon(lastCtx.el, p.icon), document.createTextNode(L(lastCtx, p.tr, p.en)));
      if (p.layers) fillLayers(p); else fillSide(p);
      // Placed once its content is in, so its real size is known. A palette that was dragged and
      // closed comes back to a free place beside the others, not to where it was left.
      if (fresh) { delete f.node.dataset.moved; autoPlace(f.node); f.node.style.visibility = ""; }
    } else if (f.node.parentNode) {
      f.node.remove();
      // Side pieces go back to the stash, so the atlas can keep repainting them in place.
      if (!p.layers) stashBody(f);
    }
    i++;
  }
}

function fillLayers(p) {
  const f = frames[p.id]; if (!f || !lastApi) return;
  const api = lastApi, ctx = lastCtx, { el, t } = ctx;
  const ids = api.rows().map(r => r.id);
  let target = targets[p.id];
  if (!target || (target !== "all" && !ids.includes(target)) || (target === "all" && ids.length < 2)) target = targets[p.id] = ids[0];
  f.scope.innerHTML = "";
  const picker = targetPicker(ctx, api, target, id => { targets[p.id] = id; fillLayers(p); });
  f.scope.hidden = !picker;
  if (picker) f.scope.appendChild(picker);
  f.body.innerHTML = "";
  const group = (title, nodes) => f.body.appendChild(el("div", { class: "tp-group" }, [
    ...(title ? [el("div", { class: "tp-group-title", text: title })] : []), ...nodes]));
  if (p.id === "interactions") {
    for (const g of groupsFor(api, target, "interactions")) {
      const rest = [];
      const wi = [];
      for (const it of g.items) {
        if (it.layer === "waterIons") { wi.push(layerRow(ctx, api, target, it)); continue; }
        if (it.layer !== "ligandix") { rest.push(layerRow(ctx, api, target, it)); continue; }
        group(it.label + (it.note ? " · " + it.note : ""), [it.available ? contactBlock(ctx, api, target, null, ["hbond_ionic"])
          : el("p", { class: "tp-empty", text: t("scene_unavailable") })]);
      }
      if (wi.length) group(L(ctx, "Sular ve iyonlar", "Waters and ions"), wi);
      if (rest.length) group(L(ctx, "Reseptör içi", "Within the receptor"), rest);
    }
  } else {
    for (const g of groupsFor(api, target, p.id)) group(g.title, g.items.map(it => layerRow(ctx, api, target, it)));
  }
}

function fillSide(p) {
  const f = frames[p.id]; if (!f || !lastCtx) return;
  const ctx = lastCtx, { el, t, VIEW, ALIGN } = ctx;
  f.scope.hidden = true;
  f.body.innerHTML = "";
  const add = n => { if (n) f.body.appendChild(n); };
  if (p.id === "selection") {
    // Several positions at once, so the example says so: one residue in the box read as "one only".
    const input = P.focusField && P.focusField.querySelector(".focus-input");
    if (input) { input.placeholder = "6x51 3x49 7x39"; input.title = L(ctx, "Bir ya da birkaç genel numaralı konum, boşlukla ayırın: 6x51 3x49 7x39", "One or more generic positions, separated by spaces: 6x51 3x49 7x39"); }
    add(P.focusField); add(pocketContents(ctx, () => fillSide(p))); add(P.motifs);
  }
  else if (p.id === "reset") {
    // Always asked once more: everything the reader set up goes, and superposed structures with it.
    const label = L(ctx, "Her şeyi sıfırla", "Reset everything");
    const resetAll = el("button", { type: "button", class: "tp-btn tp-btn-danger", text: label });
    const confirm = el("div", { class: "tp-confirm", role: "alertdialog", hidden: true });
    resetAll.addEventListener("click", () => {
      confirm.innerHTML = "";
      confirm.append(
        el("p", { class: "tp-confirm-text", text: L(ctx, "Tüm ayarlar sıfırlanacak, emin misiniz?", "All settings will be reset. Are you sure?") }),
        ...(ALIGN.hasOverlays() ? [el("p", { class: "tp-confirm-sub", text: L(ctx, "Bindirilen yapılar da kaldırılacak.",
          "Superposed structures will be removed too.") })] : []),
        el("div", { class: "tp-btn-row" }, [
          el("button", { type: "button", class: "tp-btn tp-btn-danger tp-confirm-yes", text: L(ctx, "Evet, sıfırla", "Yes, reset"),
            onclick: () => resetEverything(ctx) }),
          el("button", { type: "button", class: "tp-btn tp-confirm-no", text: L(ctx, "Vazgeç", "Cancel"),
            onclick: () => { confirm.hidden = true; resetAll.hidden = false; resetAll.focus(); } })]));
      resetAll.hidden = true; confirm.hidden = false;
      confirm.querySelector(".tp-confirm-no").focus();
    });
    add(el("p", { class: "tp-note", text: L(ctx,
      "Bindirilen tüm yapılar, katmanlar, etkileşim türleri, seçili kalıntılar, odak ve ölçüm sıfırlanır. Seçili ligand ve arka plan korunur.",
      "All superposed structures, layers, interaction types, picked residues, focus and measuring are reset. The chosen ligand and the background are kept.") }));
    add(resetAll); add(confirm);
  }
  else if (p.id === "measure") {
    const on = VIEW.isMeasuring();
    const stop = () => { actions.measure(P); fillSide(p); renderRail(); };
    const mode = el("button", { type: "button", class: "tp-mode" + (on ? " is-on" : ""), "aria-pressed": String(on),
      text: on ? L(ctx, "Ölçümü bitir", "Stop measuring") : L(ctx, "Ölçümü başlat", "Start measuring") });
    // Stopping keeps the kept measurements (only Clear all or × removes them), so it asks nothing.
    mode.addEventListener("click", stop);
    add(mode);
    if (!on) add(el("p", { class: "tp-empty", text: L(ctx, "Açıkken sahnede atomlara tıklayın: 2 atom mesafe, 3 açı, 4 dihedral.",
      "While on, click atoms in the scene: 2 atoms give a distance, 3 an angle, 4 a dihedral.") }));
    add(P.measureSection);
  } else if (p.id === "structures") add(P.align);
  else if (p.id === "scene") {
    const btn = (label, fn, cls) => el("button", { type: "button", class: "tp-btn" + (cls ? " " + cls : ""), text: label, onclick: fn });
    const bg = VIEW.currentBackground();
    const seg = (items) => el("div", { class: "cl-seg" }, items.map(([label, on, fn, cell]) =>
      el("button", { type: "button", class: "cl-seg-btn" + (on ? " is-on" : ""), "aria-pressed": String(on), text: label,
        "data-cell": cell || null,
        onclick: () => { fn(); fillSide(p); } })));
    add(el("div", { class: "tp-group" }, [el("div", { class: "tp-group-title", text: L(ctx, "Arka plan", "Background") }),
      seg([[L(ctx, "Siyah", "Black"), bg === "black", () => actions.background(ctx, "black")],
           [L(ctx, "Beyaz", "White"), bg !== "black", () => actions.background(ctx, "white")]])]));
    const colour = lastApi ? lastApi.groups("display")[0] : null;
    if (colour && colour.items.length) add(el("div", { class: "tp-group" }, [
      el("div", { class: "tp-group-title", text: L(ctx, "Renklendirme", "Colouring") }),
      seg(colour.items.map(it => [it.label, !!it.checked, () => { lastApi.set("display", it.layer, true, it.value); lastApi.changed(); },
                                  "display|" + it.layer + "|" + it.value]))]));
    add(el("div", { class: "tp-group" }, [el("div", { class: "tp-group-title", text: L(ctx, "Dışa aktar", "Export") }),
      el("div", { class: "tp-btn-row" }, [btn(L(ctx, "3B görüntü", "3D snapshot"), () => actions.snapshot(ctx)),
        btn("2D PNG", () => actions.diagram(false)), btn("2D SVG", () => actions.diagram(true))])]));
  }
}
/* Back to the structure as it opened, on the same ligand observation. The atlas's openModal does the
   rebuild (overlays, layers, interaction types, picks, whole-receptor list); what it leaves alone -
   measuring and the focus query - is put back here first. The background stays as the reader set it. */
function resetEverything(ctx) {
  const { VIEW } = ctx;
  if (VIEW.isMeasuring()) actions.measure(P);
  VIEW.setQueryPositions([]);
  VIEW.setFocusSelection(false);
  ionsState.on = false;
  ctx.reopen();
}

/* No Capture group on the canvas (owner review, 2026-11-30): the atlas's snapshot and 2D buttons are
   hidden there and reached from the Scene palette, whose 2D exports click the hidden button. The 2D
   note (no diagram for a peptide) still shows on the canvas. */
function placeCapture() {
  const tb = document.getElementById("viewer-toolbar");
  if (!tb) return;
  for (const b of tb.querySelectorAll(".canvas-tool")) b.hidden = true;
  // The background is chosen in the Scene palette only (owner review, 2026-11-30); the switch stays
  // in the page, hidden, so the white-background styles keyed on it still follow the choice.
  const sw = tb.querySelector(".theme-switch"); if (sw) sw.hidden = true;
}

function stashBody(f) {
  const stash = lastCtx && document.querySelector("#viewer-side .ds-stash");
  if (!stash) return;
  while (f.body.firstChild) {
    const n = f.body.firstChild;
    if (n.classList && (n.classList.contains("measure-section") || n.classList.contains("align-section") ||
        n.classList.contains("focus-field") || n.classList.contains("motif-section"))) stash.appendChild(n);
    else n.remove();
  }
}

/* ------------------------------------------------------------------ dragging */
/* A palette opens beside its own button on the rail, level with it, and is moved up only as far as it
   needs to fit in the canvas (owner review, 2026-11-30: Measure opened at the top). */
function autoPlace(node) {
  const H = layer.clientHeight, left = 72, top = 4;
  const btn = rail && rail.querySelector('.tp-tool[data-pal="' + node.dataset.pal + '"]');
  const y = btn ? btn.getBoundingClientRect().top - layer.getBoundingClientRect().top : top;
  const h = Math.min(node.offsetHeight, H - 2 * top);
  node.style.left = left + "px";
  node.style.top = Math.max(top, Math.min(y, H - h - top)) + "px";
}
const resizeWatch = new ResizeObserver(() => requestAnimationFrame(() => {
  if (layer) for (const n of layer.children) if (!n.dataset.moved && n.style.visibility !== "hidden") autoPlace(n);
}));
function hits(a, b) {
  const r = n => ({ x: parseFloat(n.style.left) || 0, y: parseFloat(n.style.top) || 0, w: n.offsetWidth, h: n.offsetHeight });
  const p = r(a), q = r(b);
  return p.x < q.x + q.w && q.x < p.x + p.w && p.y < q.y + q.h && q.y < p.y + p.h;
}
let zTop = 10;
function raise(node) { node.style.zIndex = String(++zTop); }
function clamp(node) {
  if (!layer) return;
  const W = layer.clientWidth, H = layer.clientHeight;
  const x = Math.max(66, Math.min(parseFloat(node.style.left) || 0, W - 120));
  const y = Math.max(4, Math.min(parseFloat(node.style.top) || 0, H - 34));
  node.style.left = x + "px"; node.style.top = y + "px";
}
function dragBy(handle, node, id) {
  handle.addEventListener("pointerdown", ev => {
    if (ev.target.closest("button") || ev.button !== 0) return;
    ev.preventDefault();
    raise(node);
    const sx = ev.clientX, sy = ev.clientY, x0 = parseFloat(node.style.left) || 0, y0 = parseFloat(node.style.top) || 0;
    handle.setPointerCapture(ev.pointerId);
    node.classList.add("is-dragging");
    const move = e => { node.style.left = (x0 + e.clientX - sx) + "px"; node.style.top = (y0 + e.clientY - sy) + "px"; clamp(node); };
    const up = () => {
      node.dataset.moved = "1";
      handle.removeEventListener("pointermove", move); handle.removeEventListener("pointerup", up);
      node.classList.remove("is-dragging");
    };
    handle.addEventListener("pointermove", move); handle.addEventListener("pointerup", up);
  });
}

/* ------------------------------------------------------------------ side panel */
export function layoutSide(ctx) {
  const { side, el, t, ALIGN } = ctx;
  lastCtx = ctx;
  P = sidePieces(side);
  const stash = el("div", { class: "ds-stash", hidden: true }, [P.tools, P.pocket, P.focusField, P.motifs, P.measureSection, P.align].filter(Boolean));
  const head = el("div", { class: "tb-head" }, [P.title, P.meta, ...P.obs].filter(Boolean));
  const overlays = ALIGN.overlayList().length;
  const residues = el("div", { class: "tb-block" }, [
    el("div", { class: "tb-block-title" }, [el("span", { text: L(ctx, "Kalıntılar", "Residues") }),
      ...(overlays ? [structureSwitch(ctx)] : [])]),
    residueScope(ctx, P), P.contacts, P.focusRow].filter(Boolean));
  ctx.clear(side);
  // The legend, mouse hint and source link are left out: the panel keeps only what is used.
  side.append(head, residues, stash);
  syncFrames();
  renderRail();
  placeCapture(ctx);
}

/* ------------------------------------------------------------------ pocket contents */
/* Waters and the sodium ion, beside the motifs they are read with. A button the structure has
   nothing for is shown, greyed and disabled, so the reader learns it is absent rather than missing.
   The atlas draws the sodium ion (VIEW.toggles.ions) but keeps no switch state for it, so it is
   tracked here per structure and observation; a reset view or another observation clears it. */
const ionsState = { key: null, on: false };
function pocketContents(ctx, repaint) {
  const { el, t, VIEW } = ctx;
  const meta = VIEW.meta_ && VIEW.meta_();
  if (!meta) return null;
  const key = meta.pdb_id + "|" + VIEW.currentObservation();
  if (ionsState.key !== key) { ionsState.key = key; ionsState.on = false; }
  const sodium = (meta.observed_sodium || []).length;
  const waters = VIEW.hasWaters();
  const btn = (label, on, available, hint, toggle) => el("button", { type: "button",
    class: "motif-button pocket-button" + (on ? " selected" : "") + (available ? "" : " is-unavailable"),
    "aria-pressed": String(!!on), disabled: !available || null,
    title: available ? hint : hint + " (" + t("scene_unavailable") + ")",
    onclick: ev => { ev.stopPropagation(); toggle(); repaint(); ctx.paintLayers(); } }, [el("span", { text: label })]);
  return el("div", { class: "pocket-contents" }, [
    el("div", { class: "motif-group-title group-pocket", text: L(ctx, "Bağlanma cebi", "Pocket contents") }),
    el("div", { class: "motif-group-row" }, [
      btn(t("scene_waters", { n: VIEW.waterCount() }), waters && VIEW.watersShown(), waters,
        t(waters ? "v_waters_hint" : "v_waters_none"), () => VIEW.toggles.waters(!VIEW.watersShown())),
      btn("Na⁺" + (sodium > 1 ? " (" + sodium + ")" : ""), sodium && ionsState.on, sodium > 0,
        sodium ? L(ctx, "Kayıtlı yapıda modellenmiş sodyum iyonu", "The sodium ion modelled in the deposited structure")
               : L(ctx, "Bu yapıda modellenmiş sodyum iyonu yok", "No sodium ion is modelled in this structure"),
        () => { ionsState.on = !ionsState.on; VIEW.toggles.ions(ionsState.on); })])]);
}

/* With structures superposed, which one the residue list belongs to: one small pill per structure in
   its scene colour, the active one filled. Clicking a pill makes that structure active (the atlas's
   own switch, the same one the Superpose list rows use). */
function structureSwitch(ctx) {
  const { el, ALIGN, meta } = ctx;
  const active = ctx.activePdb();
  const hex = n => "#" + n.toString(16).padStart(6, "0");
  const c = v => (typeof v === "number" ? hex(v) : v);
  const rows = [{ pdb: String(meta.pdb_id).toUpperCase(), colour: c(ALIGN.baseColour()) },
    ...ALIGN.overlayList().map(r => ({ pdb: r.pdb, colour: typeof r.colour === "number" ? hex(r.colour) : r.colour }))];
  return el("span", { class: "tb-switch", role: "radiogroup", "aria-label": L(ctx, "Etkin yapı", "Active structure") },
    rows.map(r => {
      const on = r.pdb === active;
      const sw = el("i", { class: "tb-switch-dot" }); sw.style.background = r.colour;
      const b = el("button", { type: "button", role: "radio", "aria-checked": String(on), class: "tb-switch-pill" + (on ? " is-on" : ""),
        title: on ? L(ctx, "Liste bu yapıya ait", "The list belongs to this structure") : L(ctx, "Bu yapının kalıntılarını göster", "Show this structure's residues"),
        onclick: ev => { ev.stopPropagation(); if (!on) ctx.setActive(r.pdb); } }, [sw, el("span", { text: r.pdb })]);
      if (on) { b.style.background = r.colour; b.style.borderColor = r.colour; }
      return b;
    }));
}
