/* Helpers for the viewer's tool rail. Every control here drives the atlas's own code:
 * layers go through the layer-menu api (api.groups / api.set / api.changed) that views/scenemenu.js
 * uses, and actions click the atlas's own buttons (reset, whole receptor, measure, 2D) so their
 * behaviour stays exactly what it is on the site. */

export const L = (ctx, tr, en) => (ctx && ctx.getLang && ctx.getLang() === "tr" ? tr : en);

export const store = {
  get(key, fallback) {
    try { const v = localStorage.getItem("cld." + key); return v == null ? fallback : JSON.parse(v); }
    catch (e) { return fallback; }
  },
  set(key, value) { try { localStorage.setItem("cld." + key, JSON.stringify(value)); } catch (e) { /* private window */ } },
};

/* The parts buildViewerSide made, found by the classes the hooked app.js gives them. */
export function sidePieces(side) {
  const q = sel => side.querySelector(":scope > " + sel);
  const tools = q(".viewer-tools");
  return {
    title: q(".side-title"), meta: q(".side-meta"),
    obs: [q(".observation-heading"), q(".observation-hint"), q(".observation-native"), q(".observation-picker")].filter(Boolean),
    tools,
    reset: tools && tools.querySelector(".viewer-tool-reset"),
    whole: tools && tools.querySelector(".viewer-tool-whole"),
    measure: tools && tools.querySelector(".viewer-tool-measure"),
    focusField: q(".focus-field"), pocket: q(".viewer-actions"), focusRow: q(".focus-row"),
    measureSection: q(".measure-section"), align: q(".align-section"),
    contacts: q(".contact-section"), motifs: q(".motif-section"),
    legend: q(".viewer-legend"), hint: q(".viewer-hint"), source: q(".side-source"), aux: q(".side-aux"),
  };
}

/* Which menu a layer belongs to in a function-first layout. */
export const LAYER_HOME = {
  shown: "display", cartoon: "display", sidechains: "display", labels: "display",
  ligand: "display", ligandMode: "display", waters: "display", lipids: "display", transducer: "display", dimer: "display",
  ligandix: "interactions", inter: "interactions", intra: "interactions", distances: "interactions",
  waterIons: "interactions",
  surfaceReceptor: "surfaces", surfaceLigand: "surfaces",
};
/* api.groups(id), with each group kept only for the items whose home is `home`. */
export function groupsFor(api, id, home) {
  return api.groups(id).map(g => ({ title: g.title, items: g.items.filter(it => LAYER_HOME[it.layer] === home) }))
    .filter(g => g.items.length);
}

export function applyLayer(api, id, it, next) {
  const res = api.set(id, it.layer, next, it.value);
  if (res && typeof res.then === "function") return res.then(() => api.changed(), () => api.changed());
  api.changed();
}
export const checkedOf = it => (!it.available ? "false" : it.checked === "mixed" ? "mixed" : it.checked ? "true" : "false");

/* One layer as a ticked row: the shape every design uses for a check / radio / action item. */
export function layerRow(ctx, api, id, it, cls) {
  const { el, t } = ctx;
  const checked = checkedOf(it);
  const role = it.kind === "radio" ? "menuitemradio" : it.kind === "action" ? "menuitem" : "menuitemcheckbox";
  const glyph = it.kind === "action" ? "" : checked === "true" ? (it.kind === "radio" ? "●" : "✓") : checked === "mixed" ? "–" : "";
  const b = el("button", { type: "button", class: (cls || "cl-item") + (it.available ? "" : " is-disabled") +
      (it.kind === "radio" ? " is-radio" : "") + (checked === "true" ? " is-on" : ""),
    role, "aria-checked": it.kind === "action" ? null : checked, "aria-disabled": it.available ? null : "true",
    // The layer menu's key for the same control (views/scenemenu.js), so a test names one control one way.
    "data-cell": id + "|" + it.layer + (it.value !== undefined && it.value !== null ? "|" + it.value : ""),
    title: it.available ? (it.hint || "") : t("scene_unavailable") }, [
    el("span", { class: "cl-check", "aria-hidden": "true", text: glyph }),
    el("span", { class: "cl-label", text: it.label }),
    ...(it.available ? (it.note ? [el("span", { class: "cl-note", text: it.note })] : [])
                     : [el("span", { class: "cl-note", text: t("scene_unavailable") })])]);
  b.addEventListener("click", ev => {
    ev.stopPropagation();
    if (!it.available || b.getAttribute("aria-busy") === "true") return;
    const next = it.kind === "radio" ? true : checked !== "true";
    const r = applyLayer(api, id, it, next);
    if (r) b.setAttribute("aria-busy", "true");
  });
  return b;
}

/* The protein-ligand block: presets as a segmented row, then one row per interaction type. */
export function contactBlock(ctx, api, target, cls, skipPresets) {
  const { el } = ctx;
  const groups = api.groups(target + "|ligandix");
  const box = el("div", { class: "cl-contacts" });
  const presets = groups[0], types = groups[1];
  if (presets && presets.items.length) {
    const seg = el("div", { class: "cl-seg", role: "group", "aria-label": presets.title });
    for (const it of presets.items) {
      if (skipPresets && skipPresets.includes(it.value)) continue;
      seg.appendChild(el("button", { type: "button", class: "cl-seg-btn", disabled: !it.available || null, text: it.label,
        "data-cell": target + "|ligandix|" + it.layer + (it.value !== undefined && it.value !== null ? "|" + it.value : ""),
        onclick: ev => { ev.stopPropagation(); applyLayer(api, target + "|ligandix", it, true); } }));
    }
    box.appendChild(seg);
  }
  if (types) {
    const grid = el("div", { class: "cl-type-grid" });
    for (const it of types.items) grid.appendChild(layerRow(ctx, api, target + "|ligandix", it, cls));
    box.appendChild(grid);
  }
  return box;
}

/* The structure a layer control applies to, when more than one is on screen. */
export function targetPicker(ctx, api, current, onPick, opts) {
  const { el, t } = ctx;
  const rows = api.rows();
  if (rows.length < 2) return null;
  const seg = el("div", { class: "cl-targets", role: "radiogroup", "aria-label": L(ctx, "Uygulanan yapı", "Applies to") });
  const entries = [...rows.map(r => ({ id: r.id, label: r.label, colour: r.colour, hidden: r.hidden })),
    ...(opts && opts.noAll ? [] : [{ id: "all", label: L(ctx, "Tümü", "All") }])];
  for (const e of entries) {
    const b = el("button", { type: "button", role: "radio", "data-target": e.id, class: "cl-target" + (e.id === current ? " is-on" : "") +
        (e.hidden ? " is-hidden" : ""), "aria-checked": e.id === current ? "true" : "false",
      title: e.id === "all" ? t("scene_all_structures") : e.label,
      onclick: ev => { ev.stopPropagation(); onPick(e.id); } }, [
      ...(e.colour ? [swatch(el, e.colour)] : []), el("span", { text: e.label })]);
    seg.appendChild(b);
  }
  return seg;
}
export function swatch(el, colour) { const i = el("i", { class: "cl-swatch" }); i.style.background = colour; return i; }

/* Pocket list / whole receptor as one two-way switch, driving the atlas's own button. */
export function residueScope(ctx, P) {
  const { el, t } = ctx;
  if (!P.whole) return null;
  const whole = ctx.isWhole();
  const go = want => { if (want !== ctx.isWhole() && !P.whole.disabled) P.whole.click(); };
  return el("div", { class: "cl-seg cl-scope", role: "radiogroup", "aria-label": t("v_contact_list") }, [
    el("button", { type: "button", role: "radio", class: "cl-seg-btn" + (!whole ? " is-on" : ""), "aria-checked": String(!whole),
      text: L(ctx, "Bağlanma bölgesi", "Binding site"), onclick: () => go(false) }),
    el("button", { type: "button", role: "radio", class: "cl-seg-btn" + (whole ? " is-on" : ""), "aria-checked": String(whole),
      text: L(ctx, "Tüm reseptör", "Whole receptor"), onclick: () => go(true) })]);
}

/* View actions, all through the atlas's own controls. */
export const actions = {
  reset: P => P.reset && P.reset.click(),
  pocket: P => { const b = P.pocket && P.pocket.querySelector("button"); if (b) b.click(); },
  measure: P => P.measure && P.measure.click(),
  snapshot: ctx => ctx.VIEW.snapshot(),
  diagram: svg => {
    const b = document.querySelector(".tp-cap-2d, #viewer-toolbar .canvas-tool-text");
    if (b) b.dispatchEvent(new MouseEvent("click", { bubbles: true, shiftKey: !!svg }));
  },
  background: (ctx, colour) => {
    ctx.VIEW.setBackground(colour);
    // keep the atlas's own sun/moon switch in step
    const sw = document.querySelector("#viewer-toolbar .theme-switch");
    if (sw) { const dark = colour === "black"; sw.classList.toggle("is-dark", dark); sw.setAttribute("aria-checked", String(dark)); }
  },
};

export const ICONS = {
  display: '<svg viewBox="0 0 24 24"><path d="M4 16c3-6 5 2 8-4s5 2 8-4" fill="none" stroke-width="1.8" stroke-linecap="round"/><path d="M4 20c3-6 5 2 8-4s5 2 8-4" fill="none" stroke-width="1.8" stroke-linecap="round" opacity=".45"/></svg>',
  interactions: '<svg viewBox="0 0 24 24"><circle cx="6" cy="7" r="2.6" fill="none" stroke-width="1.8"/><circle cx="18" cy="17" r="2.6" fill="none" stroke-width="1.8"/><path d="M8.2 8.8l1.6 1.6M11.6 12.2l1.6 1.6M15 15.6l.8.8" stroke-width="1.8" stroke-linecap="round"/></svg>',
  surfaces: '<svg viewBox="0 0 24 24"><path d="M5 15c0-5 3-9 7-9s7 3 7 7c0 4-3 6-6 6-2 0-3-1-5-1s-3 1-3-3z" fill="none" stroke-width="1.8"/></svg>',
  structures: '<svg viewBox="0 0 24 24"><rect x="3.5" y="5" width="11" height="11" rx="2" fill="none" stroke-width="1.8"/><rect x="9.5" y="9" width="11" height="11" rx="2" fill="none" stroke-width="1.8"/></svg>',
  selection: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="6.5" fill="none" stroke-width="1.8"/><circle cx="12" cy="12" r="1.8"/><path d="M12 2.5v3M12 18.5v3M2.5 12h3M18.5 12h3" stroke-width="1.8" stroke-linecap="round"/></svg>',
  measure: '<svg viewBox="0 0 24 24"><path d="M3.5 16.5l13-13 4 4-13 13z" fill="none" stroke-width="1.8" stroke-linejoin="round"/><path d="M7 13l2 2M10 10l2 2M13 7l2 2" stroke-width="1.6" stroke-linecap="round"/></svg>',
  scene: '<svg viewBox="0 0 24 24"><rect x="3" y="5" width="18" height="13" rx="2" fill="none" stroke-width="1.8"/><path d="M8 21h8" stroke-width="1.8" stroke-linecap="round"/></svg>',
  reset: '<svg viewBox="0 0 24 24"><path d="M4.5 12a7.5 7.5 0 1 0 2.2-5.3" fill="none" stroke-width="1.9" stroke-linecap="round"/><path d="M4 4v4.5h4.5" fill="none" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/></svg>',
  pocket: '<svg viewBox="0 0 24 24"><path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5" fill="none" stroke-width="1.9" stroke-linecap="round"/><circle cx="12" cy="12" r="2.6"/></svg>',
};
export function icon(el, name) { const s = el("span", { class: "cl-icon", "aria-hidden": "true" }); s.innerHTML = ICONS[name] || ""; return s; }

/* The atlas's scenemenu exports, for a design that draws no cascading menu of its own. */
export function noopFold() {}
