/* The viewer's layer menu, a cascading menu in the manner of a desktop molecular viewer: "Layers"
 * opens a list of the structures on screen; pointing at one (or clicking it, or the right arrow key)
 * opens its layers beside it - cartoon, side chains, ligand, the three interaction layers, distances,
 * labels, surfaces - and ticking one takes effect at once, on that structure, without making it the
 * active one. With more than one structure, "All structures" switches a layer on every structure
 * that has it, and "Display" holds the colour mode.
 *
 * It is the one place layers are switched; the side panel keeps the actions (snapshot, measure, the
 * whole-receptor list and so on). It holds no state of its own beyond which part is open: every item
 * is read from, and written through, the functions passed in as `api`, and the menu is redrawn from
 * them after every change.
 *
 * ARIA menu pattern: the button opens a role=menu; structure rows are menuitems with submenus; layer
 * items are menuitemcheckbox / menuitemradio. Up and down move, right / Enter / Space open a row's
 * submenu, Enter / Space tick an item, left / Escape go back a level, Escape on the top level closes
 * the menu (not the viewer). On a narrow screen a submenu replaces the list instead of opening beside
 * it, with a back item at its top.
 */
import { t } from "../core/i18n.js";
import { el, clear } from "../components/dom.js";

let open = false;        // the menu is unfolded
let sub = null;          // id of the row whose submenu is open ("all", "display" or a structure id)
let sub2 = null;         // a third level opened from an item of that submenu ("<sub>|<layer>")
let focusKey = null;     // what to focus after the redraw a change causes
let hoverTimer = null;
let hoverOpened = false;  // opened by pointing at the button: folds again when the pointer leaves
let leaveTimer = null;

const HOVER_DELAY = 150;
const LEAVE_DELAY = 400;
const narrow = () => !!(window.matchMedia && window.matchMedia("(max-width: 600px)").matches);

/* api: {
 *   rows() -> [{ id, label, colour, isBase, hidden }]
 *   groups(id) -> [{ title, items: [{ layer, label, kind: "check"|"radio"|"action"|"submenu", value?,
 *                                      checked: true|false|"mixed", available, hint? }] }]
 *                 (id is a structure id, "all", "display", or "<id>|<layer>" for a submenu item's panel)
 *   set(id, layer, on, value) -> undefined | Promise
 *   changed()
 * } */
export function renderSceneMenu(host, api) {
  clearTimeout(hoverTimer);
  clear(host);
  const rows = api.rows();
  host.hidden = rows.length === 0;
  if (host.hidden) { open = false; sub = null; return; }
  const many = rows.length > 1;
  const entries = [...rows.map(r => ({ id: r.id, row: r })),
    ...(many ? [{ id: "all", label: t("scene_all_structures") }] : []),
    ...(api.hasDisplay && !api.hasDisplay() ? [] : [{ id: "display", label: t("scene_display") }])];
  if (sub && !entries.some(e => e.id === sub)) sub = null;
  if (!sub || (sub2 && !sub2.startsWith(sub + "|"))) sub2 = null;
  const drill = narrow() && !!sub;
  const drill2 = drill && !!sub2;       // on a narrow screen the deepest open level replaces the others

  const button = el("button", { class: "scene-menu-toggle", type: "button", "aria-haspopup": "menu",
    "aria-expanded": open ? "true" : "false", "aria-controls": "scene-menu-panel",
    text: t("scene_menu") + (open ? " ▴" : " ▾") });
  const panel = el("div", { id: "scene-menu-panel", class: "scene-menu-panel", role: "menu",
    "aria-label": t("scene_menu"), hidden: !open });
  host.appendChild(button);
  host.appendChild(panel);

  function rowItem(e) {
    const r = e.row;
    const label = r ? r.label : e.label;
    const ref = r && r.isBase && many;
    const item = el("div", { class: "scene-mi scene-row-item" + (sub === e.id ? " is-open" : "") +
      (r && r.hidden ? " is-hidden" : ""), role: "menuitem", tabindex: "-1", "aria-haspopup": "menu",
      "aria-expanded": sub === e.id ? "true" : "false", "data-row": e.id,
      "aria-label": t("scene_open_layers", { name: label }) + (ref ? " (" + t("align_reference") + ")" : "") }, [
      r ? swatch(r.colour) : el("i", { class: "align-swatch scene-swatch-blank" }),
      el("span", { class: "scene-mi-label", text: label }),
      ...(ref ? [el("span", { class: "scene-mi-note", text: t("align_reference") })] : []),
      ...(r && r.hidden ? [el("span", { class: "scene-mi-note", text: t("scene_hidden") })] : []),
      el("span", { class: "scene-arrow", "aria-hidden": "true", text: "▸" })]);
    item.addEventListener("click", ev => { ev.stopPropagation(); openSub(e.id, false); });
    // Pointing opens it, after a moment, so sweeping the pointer down the list does not flicker.
    item.addEventListener("mouseenter", () => {
      if (narrow()) return;
      clearTimeout(hoverTimer);
      hoverTimer = setTimeout(() => { if (sub !== e.id) openSub(e.id, false); }, HOVER_DELAY);
    });
    item.addEventListener("mouseleave", () => clearTimeout(hoverTimer));
    return item;
  }
  if (!drill) {
    for (const e of entries) {
      if (e.id === "all" || (e.id === "display" && !many))
        panel.appendChild(el("div", { class: "scene-sep", role: "separator" }));
      panel.appendChild(rowItem(e));
    }
  }

  let subPanel = null;
  if (open && sub) {
    const e = entries.find(x => x.id === sub);
    const name = e.row ? e.row.label : e.label;
    subPanel = el("div", { class: "scene-submenu" + (drill ? " is-drill" : ""), role: "menu",
      "aria-label": t("scene_open_layers", { name }), "data-sub": sub });
    if (drill) {
      const back = el("div", { class: "scene-mi scene-back", role: "menuitem", tabindex: "-1", "data-back": "1",
        "aria-label": t("scene_back", { name }) }, [
        el("span", { class: "scene-arrow", "aria-hidden": "true", text: "◂" }),
        el("span", { class: "scene-mi-label", text: name })]);
      back.addEventListener("click", ev => { ev.stopPropagation(); closeSub(true); });
      subPanel.appendChild(back);
    }
    for (const g of api.groups(sub)) {
      if (!g.items.length) continue;
      const group = el("div", { role: "group", "aria-label": g.title || name, class: "scene-group" });
      if (g.title) group.appendChild(el("div", { class: "scene-group-title", "aria-hidden": "true", text: g.title }));
      for (const it of g.items) group.appendChild(layerItem(sub, it));
      subPanel.appendChild(group);
    }
    if (!drill2) (drill ? panel : host).appendChild(subPanel);
  }
  // The third level: a submenu item's own panel, beside the submenu (or in its place when narrow).
  let sub2Panel = null;
  if (open && sub && sub2) {
    const ownerLabel = (subPanel && subPanel.querySelector('[data-cell="' + cssEscape(sub2) + '"] .scene-mi-label') || {}).textContent || "";
    sub2Panel = el("div", { class: "scene-submenu scene-submenu-2" + (drill2 ? " is-drill" : ""), role: "menu",
      "aria-label": ownerLabel, "data-sub": sub2 });
    if (drill2) {
      const back = el("div", { class: "scene-mi scene-back", role: "menuitem", tabindex: "-1", "data-back": "2",
        "aria-label": t("scene_back", { name: ownerLabel }) }, [
        el("span", { class: "scene-arrow", "aria-hidden": "true", text: "◂" }),
        el("span", { class: "scene-mi-label", text: ownerLabel })]);
      back.addEventListener("click", ev => { ev.stopPropagation(); closeSub2(true); });
      sub2Panel.appendChild(back);
    }
    for (const g of api.groups(sub2)) {
      if (!g.items.length) continue;
      const group = el("div", { role: "group", "aria-label": g.title || ownerLabel, class: "scene-group" });
      if (g.title) group.appendChild(el("div", { class: "scene-group-title", "aria-hidden": "true", text: g.title }));
      for (const it of g.items) group.appendChild(layerItem(sub2, it));
      sub2Panel.appendChild(group);
    }
    (drill2 ? panel : host).appendChild(sub2Panel);
  }

  function layerItem(id, it) {
    const key = id + "|" + it.layer + (it.value !== undefined && it.value !== null ? "|" + it.value : "");
    const nested = it.kind === "submenu", action = it.kind === "action";
    // A layer a structure has nothing on is shown unavailable and unticked, whatever its switch says.
    const checked = !it.available ? "false" : it.checked === "mixed" ? "mixed" : it.checked ? "true" : "false";
    const role = nested || action ? "menuitem" : it.kind === "radio" ? "menuitemradio" : "menuitemcheckbox";
    const item = el("div", { class: "scene-mi scene-layer-item" + (it.available ? "" : " is-disabled") +
      (nested ? " scene-has-sub" + (sub2 === key ? " is-open" : "") : "") + (action ? " scene-action" : ""),
      role, tabindex: "-1",
      "aria-checked": nested || action ? null : checked, "aria-disabled": it.available ? null : "true", "data-cell": key,
      "aria-haspopup": nested ? "menu" : null, "aria-expanded": nested ? (sub2 === key ? "true" : "false") : null,
      title: it.available ? (it.hint || null) : t("scene_unavailable") }, [
      // A submenu row can still show a state (Protein-ligand: some interaction type chosen). Shown,
      // not announced as aria-checked, which a menuitem opening a submenu cannot carry; its note says it.
      el("span", { class: "scene-check", "aria-hidden": "true",
        text: action ? "" : checked === "true" ? (it.kind === "radio" ? "●" : "✓") : checked === "mixed" ? "–" : "" }),
      el("span", { class: "scene-mi-label", text: it.label }),
      ...(it.available ? (it.note ? [el("span", { class: "scene-mi-note", text: it.note })] : [])
                       : [el("span", { class: "scene-mi-note", text: t("scene_unavailable") })]),
      ...(nested ? [el("span", { class: "scene-arrow", "aria-hidden": "true", text: "▸" })] : [])]);
    if (nested) {
      item.__activate = () => { if (it.available) openSub2(key, true); };
      item.addEventListener("click", ev => { ev.stopPropagation(); if (it.available) openSub2(key, false); });
      item.addEventListener("mouseenter", () => {
        if (narrow() || !it.available) return;
        clearTimeout(hoverTimer);
        hoverTimer = setTimeout(() => { if (sub2 !== key) openSub2(key, false); }, HOVER_DELAY);
      });
      item.addEventListener("mouseleave", () => clearTimeout(hoverTimer));
      return item;
    }
    // Pointing at another item of a submenu folds the third level that was open beside it.
    if (id === sub) item.addEventListener("mouseenter", () => {
      if (!sub2 || narrow()) return;
      clearTimeout(hoverTimer);
      hoverTimer = setTimeout(() => { if (sub2) { sub2 = null; focusKey = null; rerender(); } }, HOVER_DELAY);
    });
    const activate = () => {
      if (!it.available || item.getAttribute("aria-busy") === "true") return;
      hoverOpened = false;                    // a reader ticking layers is using the menu: keep it open
      const next = it.kind === "radio" ? true : checked !== "true";
      focusKey = "cell:" + key;
      const res = api.set(id, it.layer, next, it.value);
      // Some layers load first (the helical ones need the numbering table): the item says so until
      // they are drawn, then the menu is redrawn from the scene.
      if (res && typeof res.then === "function") {
        item.setAttribute("aria-busy", "true");
        res.then(() => api.changed(), () => api.changed());
      } else api.changed();
    };
    item.addEventListener("click", ev => { ev.stopPropagation(); activate(); });
    item.__activate = activate;
    return item;
  }
  function rerender() { renderSceneMenu(host, api); }
  function openSub(id, focusFirst) {
    clearTimeout(hoverTimer);
    sub = id; sub2 = null;
    focusKey = focusFirst ? "first" : "row:" + id;
    rerender();
  }
  function closeSub(focusRow) {
    const id = sub;
    sub = null; sub2 = null;
    focusKey = focusRow ? "row:" + id : null;
    rerender();
  }
  function openSub2(key, focusFirst) {
    clearTimeout(hoverTimer);
    sub2 = key;
    focusKey = focusFirst ? "first2" : "cell:" + key;
    rerender();
  }
  function closeSub2(focusOwner) {
    const key = sub2;
    sub2 = null;
    focusKey = focusOwner ? "cell:" + key : null;
    rerender();
  }
  function closeMenu(focusButton) {
    open = false; sub = null; sub2 = null;
    focusKey = focusButton ? "button" : null;
    rerender();
  }

  // Pointing at the button opens the list, as pointing at a structure opens its layers. A menu opened
  // that way folds when the pointer leaves it; clicking (or the keyboard) keeps it open.
  button.addEventListener("mouseenter", () => {
    if (open || narrow()) return;
    clearTimeout(hoverTimer);
    hoverTimer = setTimeout(() => { open = true; sub = null; hoverOpened = true; focusKey = null; rerender(); },
                            HOVER_DELAY);
  });
  button.addEventListener("mouseleave", () => { if (!open) clearTimeout(hoverTimer); });
  button.addEventListener("click", () => {
    clearTimeout(hoverTimer);
    if (open && hoverOpened) { hoverOpened = false; return; }   // pin what pointing opened
    open = !open; sub = null; hoverOpened = false;
    focusKey = open ? "row:" + entries[0].id : null;
    rerender();
  });
  host.onmouseenter = () => clearTimeout(leaveTimer);
  host.onmouseleave = () => {
    if (!open || !hoverOpened) return;
    clearTimeout(leaveTimer);
    leaveTimer = setTimeout(() => {
      if (!hoverOpened || host.matches(":hover")) return;
      open = false; sub = null; hoverOpened = false; rerender();
    }, LEAVE_DELAY);
  };
  button.addEventListener("keydown", ev => {
    if (ev.key === "ArrowDown") {
      // Stopped here: the redraw below moves focus into the list, and the same key reaching the
      // list's own handler would move it one row further.
      ev.preventDefault(); ev.stopPropagation();
      open = true; sub = null; hoverOpened = false; focusKey = "row:" + entries[0].id; rerender();
    }
  });
  host.onkeydown = ev => {
    hoverOpened = false;
    const cur = document.activeElement;
    if (!cur || !host.contains(cur) || cur === button) return;
    const inSub2 = !!(sub2Panel && sub2Panel.contains(cur));
    const inSub = !inSub2 && !!(subPanel && subPanel.contains(cur));
    const box = inSub2 ? sub2Panel : inSub ? subPanel : panel;
    const list = [...box.querySelectorAll(".scene-mi")].filter(x => !sub2Panel || inSub2 || !sub2Panel.contains(x));
    const at = list.indexOf(cur);
    const go = i => { const n = list[(i + list.length) % list.length]; if (n) n.focus(); };
    switch (ev.key) {
      case "ArrowDown": ev.preventDefault(); go(at + 1); break;
      case "ArrowUp": ev.preventDefault(); go(at - 1); break;
      case "Home": ev.preventDefault(); go(0); break;
      case "End": ev.preventDefault(); go(list.length - 1); break;
      case "ArrowRight":
        if (!inSub && !inSub2 && cur.dataset.row) { ev.preventDefault(); openSub(cur.dataset.row, true); }
        else if (inSub && cur.classList.contains("scene-has-sub")) { ev.preventDefault(); cur.__activate(); }
        break;
      case "Enter": case " ":
        ev.preventDefault();
        if (cur.dataset.back === "2") closeSub2(true);
        else if (cur.dataset.back) closeSub(true);
        else if (!inSub && !inSub2 && cur.dataset.row) openSub(cur.dataset.row, true);
        else if (cur.__activate) cur.__activate();
        break;
      case "ArrowLeft":
        if (inSub2) { ev.preventDefault(); closeSub2(true); }
        else if (inSub) { ev.preventDefault(); closeSub(true); }
        break;
      case "Escape":
        // Closes a level of the menu, never the viewer behind it.
        ev.preventDefault(); ev.stopPropagation();
        if (inSub2) closeSub2(true); else if (inSub) closeSub(true); else closeMenu(true);
        break;
      case "Tab":
        open = false; sub = null; sub2 = null; focusKey = null; rerender(); break;
    }
  };

  // Beside the list, level with its row; on a narrow screen it has replaced the list instead.
  if (subPanel && !drill) {
    const row = panel.querySelector('[data-row="' + cssEscape(sub) + '"]');
    if (row) {
      subPanel.style.top = Math.max(0, panel.offsetTop + row.offsetTop - 4) + "px";
      subPanel.style.left = (panel.offsetLeft + panel.offsetWidth + 2) + "px";
    }
  }
  if (sub2Panel && !drill2 && subPanel) {
    const owner = subPanel.querySelector('[data-cell="' + cssEscape(sub2) + '"]');
    if (owner) {
      sub2Panel.style.top = Math.max(0, subPanel.offsetTop + owner.offsetTop - 4) + "px";
      sub2Panel.style.left = (subPanel.offsetLeft + subPanel.offsetWidth + 2) + "px";
    }
  }
  // Focus goes back where the last change was made, so ticking several layers keeps the place.
  if (open) {
    let target = null;
    if (focusKey === "first2" && sub2Panel) target = sub2Panel.querySelector(".scene-layer-item, .scene-back");
    else if (focusKey === "first" && subPanel) target = subPanel.querySelector(".scene-layer-item, .scene-back");
    else if (focusKey && focusKey.startsWith("cell:"))
      target = host.querySelector('[data-cell="' + cssEscape(focusKey.slice(5)) + '"]');
    else if (focusKey && focusKey.startsWith("row:"))
      target = host.querySelector('[data-row="' + cssEscape(focusKey.slice(4)) + '"]') ||
               (subPanel && subPanel.querySelector(".scene-back"));
    if (target) target.focus();
  } else if (focusKey === "button") button.focus();
  focusKey = null;
}

function swatch(c) { const i = el("i", { class: "align-swatch" }); i.style.background = c; return i; }
function cssEscape(s) { return String(s).replace(/["\\]/g, "\\$&"); }

/* Clicking outside the menu folds it. Registered once by the caller. */
export function foldOnOutsideClick(host) {
  document.addEventListener("pointerdown", e => {
    if (!open || host.hidden || host.contains(e.target)) return;
    open = false; sub = null; sub2 = null; hoverOpened = false;
    const p = host.querySelector(".scene-menu-panel"), b = host.querySelector(".scene-menu-toggle");
    if (p) p.hidden = true;
    for (const s of host.querySelectorAll(".scene-submenu")) s.remove();
    if (b) { b.setAttribute("aria-expanded", "false"); b.textContent = t("scene_menu") + " ▾"; }
  });
}
export function resetSceneMenu() {
  open = false; sub = null; sub2 = null; focusKey = null; hoverOpened = false;
  clearTimeout(hoverTimer); clearTimeout(leaveTimer);
}
