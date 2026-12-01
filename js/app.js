// Application shell: routing, lazy loading, the 3D modal and the accessibility plumbing.
import { t, initLang, setLang, getLang, methodLabel, ligandClassLabel } from "./core/i18n.js";
import { initTheme, setTheme, getTheme, themes } from "./core/theme.js";
import { parseRoute, navigate, onRoute, startRouter } from "./core/router.js";
import * as ST from "./core/state.js";
import * as L from "./data/loader.js";
import { el, clear } from "./components/dom.js";
import { toCSV, download } from "./components/csv.js";
import { downloadXLSX } from "./components/xlsx.js";
import * as V from "./views/views.js";
import { ligandExplorer } from "./views/ligands.js";
import * as MQ from "./views/motifquery.js";
import { motifFind } from "./views/motiffind.js";
import { contactMap } from "./views/contactmap.js";
import * as VIEW from "./viewer/viewer.js";
import * as ALIGN from "./viewer/align.js";
import { buildLocalUpload, buildLocalDetails, resetLocalUpload } from "./views/localupload.js";
import { renderSceneMenu, foldOnOutsideClick, resetSceneMenu, initModal as designInitModal,
         resetLayout as designResetLayout, layoutSide as designLayoutSide } from "./design/layout.js";
import * as SCENE from "./viewer/scene.js";
import * as IDENT from "./viewer/identify.js";
import * as DIAGRAM from "./viewer/diagram.js";

const MAIN = () => document.getElementById("main");
let lastFamily = null, modalOpener = null;
/* Which residue list the side panel is showing: the ligand's contact shell, or the whole
   receptor. Kept here rather than in the viewer because it is a property of the panel, not of
   the scene - the viewer draws exactly what is selected either way. Reset per structure, and
   deliberately outside buildViewerSide so a redraw (reset view, clear selection, language
   change) does not throw a reader back to the pocket. */
let wholeReceptor = false;

function setStatus(msg) {
  const s = document.getElementById("status");
  s.textContent = msg || "";
  s.setAttribute("aria-busy", msg ? "true" : "false");
}
function fatal(msg) {
  clear(MAIN());
  MAIN().appendChild(el("section", { class: "view" }, [
    el("h2", { text: t("err_route") }), el("p", { class: "notice", text: msg })]));
}

/* ------------------------------------------------------------------ chrome */
function buildChrome(manifest) {
  const nav = document.getElementById("nav");
  const globalSearch = document.getElementById("global-search");
  if (globalSearch && globalSearch.parentNode === nav) nav.removeChild(globalSearch);
  clear(nav);
  const r = parseRoute();
  const items = r.family
    ? [["structures", "nav_structures"], ["panels", "nav_panels"], ["motifsearch", "nav_motifs"],
       ["contactmap", "nav_contactmap"], ["ligands", "nav_ligands"],
       ["guide", "nav_guide"], ["methods", "nav_methods"], ["sources", "nav_sources"],
       ["references", "nav_references"], ["cite", "nav_cite"]]
    : [["landing", "families"], ["panels", "nav_panels"], ["motifsearch", "nav_motifs"],
       ["contactmap", "nav_contactmap"], ["ligands", "nav_ligands"],
       ["guide", "nav_guide"], ["methods", "nav_methods"], ["sources", "nav_sources"],
       ["references", "nav_references"], ["cite", "nav_cite"]];
  for (const [view, key] of items) {
    // Find motif has two readings - the page and its detailed panel - and both are that tab.
    const on = r.view === view || (view === "motifsearch" && (r.view === "motifpanel" || r.view === "motiffind"));
    nav.appendChild(el("a", { class: "navlink" + (on ? " active" : ""),
      href: "#" + (r.family && view !== "landing" ? "family=" + r.family + "&" : "") + "view=" + view,
      "aria-current": on ? "page" : null, text: t(key) }));
  }
  if (globalSearch) nav.appendChild(globalSearch);
  const fam = document.getElementById("famlabel");
  clear(fam);
  if (r.family) {
    const f = (manifest.families || []).find(x => x.slug === r.family);
    fam.appendChild(el("a", { class: "crumb", href: "#view=landing", text: t("back_to_families") }));
    fam.appendChild(el("span", { class: "crumb sep", text: "›" }));
    fam.appendChild(el("span", { class: "crumb", text: f ? V.familyDisplayName(f.name) : r.family }));
  }
  // Chrome labels are translated on every render; leaving them as static English text meant
  // "Lang" and "Theme" stayed English while the rest of the page was Turkish.
  const langLabel = document.querySelector(".lang-label");
  if (langLabel) langLabel.title = t("lang");
  const langSelect = document.getElementById("lang");
  if (langSelect) langSelect.setAttribute("aria-label", t("lang"));
  const themeLabel = document.querySelector(".theme-label");
  if (themeLabel) themeLabel.textContent = t("theme");
  const themeSelect = document.getElementById("theme");
  if (themeSelect) {
    themeSelect.setAttribute("aria-label", t("theme"));
    for (const option of themeSelect.options) option.textContent = t("theme_" + option.value);
  }
  const globalInput = document.getElementById("global-search-input");
  if (globalInput) {
    globalInput.placeholder = t("global_search_placeholder");
    globalInput.setAttribute("aria-label", t("global_search"));
  }
}

/* Answers for the two identifiers a search can legitimately carry and never match: a structure the
   PDB withdrew, and the structure that replaced it. Returns null for anything else, so the ordinary
   empty result is untouched. */
async function supersessionFor(query) {
  const q = String(query || "").trim().toUpperCase();
  if (!/^[0-9A-Z]{4}$/.test(q)) return null;
  let data = null;
  try { data = await L.loadSupersessions(); } catch (e) { return null; }
  const entries = (data && data.entries) || [];
  const withdrawn = entries.find(e => e.pdb_id === q);
  const replaces = entries.find(e => (e.replaced_by || []).includes(q));
  const entry = withdrawn || replaces;
  if (!entry) return null;
  const replacement = (entry.replaced_by || [])[0] || "";
  const line = withdrawn
    ? t(entry.replacement_in_atlas ? "search_withdrawn_here" : "search_withdrawn_elsewhere",
        { pdb: entry.pdb_id, date: entry.remove_date || "", replacement })
    : t(entry.replacement_in_atlas ? "search_replacement_here" : "search_replacement_elsewhere",
        { pdb: q, withdrawn: entry.pdb_id, date: entry.remove_date || "" });
  const box = el("div", { class: "global-search-message search-superseded" },
    [el("p", { text: line })]);
  // Whichever of the two this atlas actually carries is offered as somewhere to go.
  const offer = withdrawn && entry.replacement_in_atlas
    ? { pdb: replacement, family: entry.replacement_family_slug }
    : (entry.withdrawn_in_atlas ? { pdb: entry.pdb_id, family: entry.family_slug } : null);
  if (offer && offer.family) box.appendChild(el("button", { class: "btn small", type: "button",
    text: t("search_open_structure", { pdb: offer.pdb }),
    onclick: () => {
      const input = document.getElementById("global-search-input");
      if (input) input.value = "";
      const panel = document.getElementById("global-search-results");
      if (panel) panel.hidden = true;
      navigate({ family: offer.family, view: "structures", pdb: offer.pdb });
    } }));
  if (entry.source) box.appendChild(el("a", { class: "link small", href: entry.source,
    target: "_blank", rel: "noopener", text: t("search_removal_record") }));
  return box;
}

function setupGlobalSearch() {
  const input = document.getElementById("global-search-input");
  const panel = document.getElementById("global-search-results");
  if (!input || !panel) return;
  let timer = null, request = 0;
  const hide = () => { panel.hidden=true; input.setAttribute("aria-expanded", "false"); };
  const show = () => { panel.hidden=false; input.setAttribute("aria-expanded", "true"); };
  const resultText = row => {
    const receptor = V.plainName(row.receptor_name || row.receptor_entry_name || "—");
    const ligands = (row.ligands || []).map(V.plainName).join(", ");
    return { receptor, ligands };
  };
  const openHit = hit => {
    if (!hit) return;
    input.value=""; hide();
    navigate({ family:hit.row.family_slug, view:"structures", pdb:hit.row.pdb_id });
  };
  const run = async (activateFirst=false) => {
    const raw = input.value.trim(), q = raw.toLocaleLowerCase(getLang() === "tr" ? "tr" : "en");
    const token = ++request;
    clear(panel);
    if (q.length < 2) { hide(); return; }
    panel.appendChild(el("p", { class:"global-search-message", text:t("global_search_loading") }));
    show(); input.setAttribute("aria-busy", "true");
    let index;
    try { index = await L.loadSearchIndex(); }
    catch (e) { if (token === request) { clear(panel); panel.appendChild(el("p", {
      class:"global-search-message", text:L.errorMessage(e) })); } return; }
    finally { if (token === request) input.removeAttribute("aria-busy"); }
    if (token !== request) return;
    const scored = [];
    for (const row of index) {
      const txt = resultText(row), pdb = String(row.pdb_id || "").toLowerCase();
      const aliases = (row.aliases || []).map(x => String(x).toLowerCase());
      const receptor = (txt.receptor + " " + (row.receptor_entry_name || "")).toLocaleLowerCase();
      const ligands = txt.ligands.toLocaleLowerCase();
      let score = pdb === q || aliases.includes(q) ? 0 : pdb.startsWith(q) ||
        aliases.some(x => x.startsWith(q)) ? 1 : receptor.startsWith(q) ? 2 :
        ligands.startsWith(q) ? 3 : (pdb + " " + receptor + " " + ligands).includes(q) ? 4 : 99;
      if (score < 99) scored.push({ row, txt, score });
    }
    scored.sort((a,b) => a.score-b.score || a.row.pdb_id.localeCompare(b.row.pdb_id));
    const exact = scored.find(hit => String(hit.row.pdb_id).toLowerCase() === q ||
      (hit.row.aliases || []).some(alias => String(alias).toLowerCase() === q));
    if (activateFirst) { openHit(exact || scored[0]); return; }
    clear(panel);
    if (!scored.length) {
      /* A withdrawn entry is kept out of the index on purpose - leading a reader to a retracted
         structure is worse than not finding it - and where its replacement is here, the
         replacement carries the old identifier and the search resolves it. Where the replacement
         is *not* here, neither identifier matched anything and the reader got silence from an
         atlas that knows exactly what happened to it. Now it says so. */
      const note = await supersessionFor(q);
      if (note) panel.appendChild(note);
      else panel.appendChild(el("p", { class:"global-search-message", text:t("global_search_empty") }));
    }
    for (const hit of scored.slice(0, 15)) {
      panel.appendChild(el("button", { class:"global-search-result", role:"option",
        onclick:() => openHit(hit) }, [
        el("strong", { text:hit.row.pdb_id }),
        el("span", { text:hit.txt.receptor }),
        el("small", { text:(hit.txt.ligands || t("apo")) + " · " + V.plainName(hit.row.family_name) })
      ]));
    }
    show();
  };
  input.addEventListener("input", () => { clearTimeout(timer); timer=setTimeout(run, 160); });
  input.addEventListener("focus", () => { if (panel.childElementCount && input.value.trim().length >= 2) show(); });
  input.addEventListener("keydown", e => {
    if (e.key === "Escape") { hide(); input.blur(); }
    else if (e.key === "Enter" && input.value.trim().length >= 2) {
      e.preventDefault(); clearTimeout(timer); run(true);
    }
  });
  document.addEventListener("pointerdown", e => {
    const host = document.getElementById("global-search");
    if (host && !host.contains(e.target)) hide();
  });
}

/* Superposition. Its own section rather than a mode like measurement, because an overlay stays on
   screen and goes on being true while the reader does other things - picking residues, measuring,
   switching observation - and a mode would have to be left before any of that. */
function buildAlignSection(meta) {
  const section = el("div", { class: "viewer-section align-section" });
  section.appendChild(el("h3", { class: "align-title", text: t("align_title") }));
  const status = el("p", { class: "align-status", hidden: true });
  const list = el("div", { class: "align-list" });
  const input = el("input", { type: "search", class: "align-input",
    placeholder: t("align_placeholder"), "aria-label": t("align_placeholder") });
  const addButton = el("button", { class: "btn small", text: t("align_add") });

  const say = (text, isError) => {
    status.textContent = text || "";
    status.hidden = !text;
    status.classList.toggle("align-error", !!isError);
  };
  function paint() {
    clear(list);
    const rows = ALIGN.overlayList();
    if (!rows.length) return;               // nothing to list; the panel says nothing rather than "none yet"
    /* The base structure is recoloured the moment the first overlay lands, so it needs a swatch
       here too - otherwise green is the one colour in the scene the panel does not explain. */
    const baseId = String(meta.pdb_id).toUpperCase();
    const baseSwatch = colourPicker(baseId, ALIGN.baseColour(), true, () => buildViewerSide(meta));
    /* Each card makes its structure the active one - the list is where the structures are named in
       full, so it is where a reader looks for them - and carries its colour, which can be changed. */
    /* Switching the active structure moves the motif shortcuts with it while they are limited to
       one: left pointing at the structure the reader has just switched away from, the chips would
       draw on a structure that is no longer the active one. */
    const makeActive = pdb => {
      activeStructure = pdb;
      if (VIEW.motifScope() !== null) VIEW.setMotifScope(pdb);
      buildViewerSide(meta);
    };
    const activate = pdb => ({ role: "button", tabindex: "0",
      title: t("align_activate", { pdb }),
      onclick: e => { if (e.target.closest("button")) return; makeActive(pdb); },
      onkeydown: e => { if (e.target.closest("button, input")) return;
        if (e.key === "Enter" || e.key === " ") { e.preventDefault(); makeActive(pdb); } } });
    const current = activePdb(meta);
    const isCurrent = pdb => pdb === current ? " is-active" : "";
    list.appendChild(el("div", Object.assign({ class: "align-row align-row-base" +
      isCurrent(String(meta.pdb_id).toUpperCase()) }, activate(String(meta.pdb_id).toUpperCase())), [
      baseSwatch,
      el("div", { class: "align-row-text" }, [
        el("strong", { text: meta.pdb_id }),
        el("span", { class: "muted small", text: V.plainName(meta.receptor_name || "") }),
        el("span", { class: "muted small", text: t("align_reference") })
      ])
    ]));
    for (const row of rows) {
      // The colour is decided by the align module, so the row has to be told rather than styled.
      const swatch = colourPicker(row.pdb, "#" + row.colour.toString(16).padStart(6, "0"), false,
                                  () => buildViewerSide(meta));
      list.appendChild(el("div", Object.assign({ class: "align-row" + isCurrent(row.pdb) },
        activate(row.pdb)), [
        swatch,
        el("div", { class: "align-row-text" }, [
          el("strong", { text: row.pdb }),
          // An uploaded file's name is shown as text, whatever it contains.
          el("span", { class: "muted small", text: ALIGN.isLocal(row.pdb) ? row.name : V.plainName(row.name || "") }),
          // The fit is only as good as what carried it, so both numbers are always shown.
          el("span", { class: "muted small", text: t("align_rmsd", {
            rmsd: row.rmsd.toFixed(2), n: row.n }) }),
          ...(ALIGN.isLocal(row.pdb) ? [el("span", { class: "muted small", text:
            (ALIGN.localNumbering(row.pdb) || {}).method === "atlas_structure"
              ? t("local_row_method_atlas", { structure: ALIGN.localNumbering(row.pdb).structure })
              : t("local_row_method") })] : [])
        ]),
        el("button", { class: "btn tiny", "aria-label": t("align_remove"), text: "✕",
          // The whole panel is rebuilt, not just this list: the structure switcher and the toggles
          // above describe what is in the scene, and removing a structure changes both.
          onclick: () => { ALIGN.removeOverlay(row.pdb); buildViewerSide(meta); } })
      ]));
    }
    list.appendChild(el("div", { class: "align-row-actions" }, [
      el("button", { class: "btn small", text: t("align_frame"),
        onclick: () => ALIGN.frameAll() }),
      el("button", { class: "btn small", text: t("align_clear"),
        onclick: () => { ALIGN.clearOverlays(); buildViewerSide(meta); } })
    ]));
  }
  const add = async () => {
    const pdb = input.value.trim();
    if (!pdb) return;
    addButton.disabled = true;
    const res = await ALIGN.addOverlay(pdb, text => say(text, false));
    addButton.disabled = false;
    if (res && res.stale) return;            // the viewer was reopened meanwhile; this panel is gone
    if (res && res.error) { say(res.error, true); return; }
    say("", false);
    input.value = "";
    ALIGN.frameAll();
    // Rebuilt rather than repainted, so the structure switcher appears with the first overlay and
    // the layer toggles start addressing whichever structure is active.
    buildViewerSide(meta);
  };
  addButton.addEventListener("click", add);
  input.addEventListener("keydown", e => {
    if (e.key === "Enter") { e.preventDefault(); add(); }
  });
  section.appendChild(el("div", { class: "align-controls" }, [input, addButton]));
  section.appendChild(status);
  /* A structure from the reader's own computer: numbered by sequence against a GPCRdb reference,
     fitted the same way, and never sent anywhere (views/localupload.js). How it works is in the
     guide, not here. */
  section.appendChild(buildLocalUpload(meta, id => { activeStructure = id; buildViewerSide(meta); }));
  section.appendChild(list);
  for (const row of ALIGN.overlayList())
    if (ALIGN.isLocal(row.pdb)) {
      const details = buildLocalDetails(row.pdb, () => buildViewerSide(meta));
      if (details) section.appendChild(details);
    }
  paint();
  return section;
}

/* ------------------------------------------------------------------ 3D modal */
function ensureModal() {
  let m = document.getElementById("modal");
  if (m) return m;
  m = el("div", { id: "modal", class: "modal", hidden: true, role: "dialog",
    "aria-modal": "true", "aria-label": t("viewer") });
  m.appendChild(el("div", { class: "modal-inner" }, [
    el("header", { class: "modal-head" }, [
      el("h2", { id: "modal-title", text: t("viewer") }),
      el("button", { class: "btn close", id: "modal-close", "aria-label": "Esc", text: "✕" })
    ]),
    el("div", { class: "modal-body" }, [
      el("div", { class: "viewport-shell" }, [
        el("div", { id: "viewport", class: "viewport" }),
        // The superposition scene's quick layer menu (views/scenemenu.js); hidden with one structure.
        el("div", { id: "scene-menu", class: "scene-menu", hidden: true }),
        el("div", { id: "viewer-obs-switch", class: "obs-switch", hidden: true }),
        el("div", { id: "viewer-toolbar", class: "viewer-toolbar", role: "toolbar",
          "aria-label": t("v_view_tools"), hidden: true })
      ]),
      el("aside", { id: "viewer-side", class: "viewer-side" })
    ]),
    el("p", { id: "viewer-status", class: "notice", hidden: true })
  ]));
  document.body.appendChild(m);
  designInitModal(m, { t, el, clear, VIEW });
  foldOnOutsideClick(m.querySelector("#scene-menu"));
  m.querySelector("#modal-close").addEventListener("click", closeModal);
  m.addEventListener("keydown", ev => {
    if (ev.key === "Escape") { ev.preventDefault(); closeModal(); return; }
    if (ev.key !== "Tab") return;
    const f = m.querySelectorAll("button, [href], select, input, [tabindex]:not([tabindex='-1'])");
    if (!f.length) return;
    const first = f[0], last = f[f.length - 1];
    if (ev.shiftKey && document.activeElement === first) { ev.preventDefault(); last.focus(); }
    else if (!ev.shiftKey && document.activeElement === last) { ev.preventDefault(); first.focus(); }
  });
  return m;
}
function setBackgroundInert(on) {
  // Everything except the dialog itself, rather than a list of landmark selectors - a list
  // silently misses whatever gets added later, and it already missed the skip link and the
  // breadcrumb, both of which sit directly on <body>.
  const m = document.getElementById("modal");
  for (const el of Array.from(document.body.children)) {
    if (el === m) continue;
    if (on) { el.setAttribute("inert", ""); el.setAttribute("aria-hidden", "true"); }
    else { el.removeAttribute("inert"); el.removeAttribute("aria-hidden"); }
  }
}

async function openModal(pdb, observationId, focusResidue, opts) {
  const m = ensureModal();
  wholeReceptor = !!(opts && opts.whole);
  modalOpener = document.activeElement;
  m.hidden = false;
  document.body.classList.add("modal-open");
  // The Tab handler below cycles focus inside the dialog, but a screen reader's virtual cursor
  // and find-in-page ignore it and walk straight into the page behind. `inert` is what actually
  // removes that content from the accessibility tree.
  setBackgroundInert(true);
  const st = document.getElementById("viewer-status");
  st.hidden = false; st.textContent = t("loading_structure");
  /* Overlays belong to the stage VIEW.open is about to destroy and rebuild, so they are forgotten
     here rather than removed - the components are already going. Opening a second structure while
     the modal stays open, which changing the address does, comes through here too. */
  ALIGN.reset(); resetLocalUpload(); resetSceneMenu(); SCENE.reset();
  activeStructure = null; baseToggles = null;
  /* The previous structure's side panel and layer menu are cleared before the new one loads. Left in
     place they stayed usable during the load, and a structure superposed from them landed on the
     scene being torn down and vanished without a message. */
  clear(document.getElementById("viewer-side"));
  designResetLayout();
  const menuHost = document.getElementById("scene-menu");
  if (menuHost) { clear(menuHost); menuHost.hidden = true; }
  const toolHost = document.getElementById("viewer-toolbar");
  if (toolHost) { clear(toolHost); toolHost.hidden = true; }
  // the viewport is visible now; the viewer resizes only after this point
  const meta = await VIEW.open(document.getElementById("viewport"), pdb, observationId,
    msg => { st.textContent = msg; st.hidden = !msg; });
  if (!meta) return;
  updateModalTitle(meta);
  if (focusResidue && !VIEW.isResidueSelected(focusResidue.chain, focusResidue.seq))
    VIEW.toggleResidue(focusResidue.chain, focusResidue.seq);
  // A residue picked from the pocket table opens on that residue, not on the whole pocket.
  if (focusResidue) VIEW.frameResidue(focusResidue.chain, focusResidue.seq);
  // Opening straight into the whole receptor is one fetch and one reframe; both are skipped on
  // the ordinary path, so a reader who came for the pocket pays nothing for this.
  if (wholeReceptor) { await ensureResidueTable(meta); VIEW.frameReceptor(); }
  /* Positions carried over from the motif panel. Applied after the table is loaded, because that
     is what resolves a generic position to an atom, and framed on them: a reader who arrived by
     asking about six positions came to look at those six, not at the default view. */
  const marks = String((opts && opts.mark) || "").split(",").map(x => x.trim()).filter(Boolean);
  if (marks.length) {
    await ensureResidueTable(meta);
    VIEW.setQueryPositions(marks);
    VIEW.frameQuery();
  }
  buildViewerSide(meta);
  buildObservationSwitch(meta);
  const note = VIEW.statusMessage();
  st.textContent = note; st.hidden = !note;
  document.getElementById("modal-close").focus();
  const r = parseRoute(); navigate(Object.assign({}, r, { pdb, observation: VIEW.currentObservation(),
    view: "3d", whole: wholeReceptor ? "1" : null,
    mark: marks.length ? marks.join(",") : null }), true);
}

/* Fetched once per structure and kept by the loader's cache, so toggling the list back and forth
   is not a second request. A structure whose residue mapping the pipeline could not resolve has
   no file; the panel then says so rather than showing seven empty columns. */
async function syncWholeReceptor(want) {
  const meta = VIEW.meta_();
  if (!meta || want === wholeReceptor) return;
  if (want) await ensureResidueTable(meta);
  wholeReceptor = want;
  if (want) VIEW.frameReceptor(); else VIEW.focusPocket();
  buildViewerSide(meta);
}

async function ensureResidueTable(meta) {
  if (VIEW.hasResidueTable()) return true;
  let table = null;
  try { table = await L.loadReceptorResidues(meta.pdb_id); } catch (e) { table = null; }
  VIEW.setResidueTable(table && table.residues);
  return VIEW.hasResidueTable();
}
function updateModalTitle(meta) {
  const title = document.getElementById("modal-title");
  clear(title);
  title.appendChild(el("span", { text:meta.pdb_id + " · " +
    V.plainName(meta.receptor_name || "") + " · " + t("binding_site_workspace") }));
  const current = (meta.observations || []).find(o =>
    o.observation_id === VIEW.currentObservation());
  if (current && current.binding_mode) title.appendChild(el("span", {
    class:"mode-pill modal-mode-pill" + V.modeClass(current.binding_mode),
    text:current.binding_mode
  }));
  if (current && (current.ligand_name || current.ligand_entity_id)) {
    const list = meta.observations || [];
    const label = V.plainName(current.ligand_name || current.ligand_entity_id);
    // With a single ligand the name is just a caption; with several it is the control that
    // advances to the next one, which is where a reader looks first.
    if (list.length < 2) title.appendChild(el("span", { class:"modal-ligand-name", text:label }));
    else {
      const at = currentIndex(meta);
      title.appendChild(el("button", { class:"modal-ligand-name modal-ligand-switch", type:"button",
        title:t("observation_hint"), onclick:() =>
          applyObservation(meta, list[(at + 1) % list.length].observation_id) }, [
        el("span", { text:label }),
        el("span", { class:"obs-switch-count", text:(at + 1) + " / " + list.length })]));
    }
  }
}
function closeModal() {
  const m = document.getElementById("modal");
  if (!m || m.hidden) return;
  VIEW.close();
  ALIGN.reset(); resetLocalUpload(); resetSceneMenu(); SCENE.reset();
  activeStructure = null; baseToggles = null;
  m.hidden = true;
  document.body.classList.remove("modal-open");
  setBackgroundInert(false);
  /* The structure stays named in the address. The page behind is showing it - closing the viewer
     is leaving the 3D view, not the structure - and dropping it left an address that no longer
     described the page. The viewer's own keys do go, because nothing behind the modal reads them. */
  const r = parseRoute(); delete r.observation; delete r.whole; delete r.mark;
    if (r.view === "3d") r.view = r.family ? "structures" : "landing";
    if (!r.family) delete r.pdb;
  navigate(r, true);
  if (modalOpener && modalOpener.focus) modalOpener.focus();
  modalOpener = null;
}
/* A structure can hold several ligands, and readers were missing that the view is showing only
   one of them. The choice is offered in three places now - the modal title, the side panel and an
   overlay on the viewer - so they all route through here and refresh each other. */
function applyObservation(meta, id) {
  /* setObservation puts every layer back to default. The reader's display choices - cartoon, side
     chains, labels - are about how they like to look, not about one ligand, so they carry over to
     the next ligand and back (owner review, 2026-11-30: turned off, they came back on). */
  const keep = baseToggles && { cartoon: baseToggles.cartoon, contacts: baseToggles.contacts,
                                motifLabels: baseToggles.motifLabels };
  VIEW.setObservation(id); baseToggles = null;
  if (keep) {
    const bt = baseToggleState();
    if (keep.cartoon === false) { bt.cartoon = false; VIEW.toggles.cartoon(false); }
    if (keep.contacts === false) { bt.contacts = false; VIEW.toggles.contacts(false); }
    if (keep.motifLabels === false) { bt.motifLabels = false; VIEW.toggles.motifLabels(false); }
  }
  const status = VIEW.statusMessage(), node = document.getElementById("viewer-status");
  node.textContent = status; node.hidden = !status;
  navigate(Object.assign({}, parseRoute(), { observation:id }), true);
  updateModalTitle(meta); buildViewerSide(meta); buildObservationSwitch(meta);
}
function observationList(meta) { return meta.observations || []; }
/* "Carazolol - Inverse agonist": the ligand's mode in words, and nothing after the name where the
   source gives none ("TRV023 - unresolved" read as a fault, and the role was a pipeline identifier). */
function observationMode(o) {
  const m = o.binding_mode;
  return m && !["unknown", "Not specified", "unresolved"].includes(m) ? " - " + ligandClassLabel(m) : "";
}
function observationText(o) { return V.plainName(o.ligand_name || o.ligand_entity_id) + observationMode(o); }
/* An observation with no coordinates or no atom selection stays in the list - it is a real
   annotation - but it is labelled, so switching to it does not look like a broken viewer. */
function observationDrawable(o) {
  return o.coordinate_status === "observed" && !!o.ligand_selection;
}
function currentIndex(meta) {
  const list = observationList(meta);
  const at = list.findIndex(o => o.observation_id === VIEW.currentObservation());
  return at < 0 ? 0 : at;
}
/* Overlay in the corner of the canvas: previous / position / next. Stepping through the ligands
   is the common action, so it is one click away without opening any list. */
function buildObservationSwitch(meta) {
  const box = document.getElementById("viewer-obs-switch");
  if (!box) return;
  const list = observationList(meta);
  clear(box);
  box.hidden = list.length < 2;
  if (box.hidden) return;
  const at = currentIndex(meta);
  const step = delta => applyObservation(meta, list[(at + delta + list.length) % list.length].observation_id);
  box.appendChild(el("span", { class:"obs-switch-label", text:t("observation") }));
  box.appendChild(el("button", { class:"obs-switch-step", type:"button",
    "aria-label":t("observation_previous"), text:"‹", onclick:() => step(-1) }));
  box.appendChild(el("span", { class:"obs-switch-count", text:(at + 1) + " / " + list.length }));
  box.appendChild(el("button", { class:"obs-switch-step", type:"button",
    "aria-label":t("observation_next"), text:"›", onclick:() => step(1) }));
  box.appendChild(el("span", { class:"obs-switch-name", title:observationText(list[at]),
    text:V.plainName(list[at].ligand_name || list[at].ligand_entity_id) }));
}
/* Which structure the panel's controls act on. The viewer was written around one structure, so
   every toggle, every list and the whole-receptor columns addressed it implicitly. With something
   superposed there are two, and a reader who wants the other one's side chains, or its positions
   outside the pocket, had no way to say so. Named rather than inferred, so the panel can say which
   structure it is describing. */
let activeStructure = null;
/* The base structure's layer toggles, carried across rebuilds of the panel. Forgotten whenever the
   viewer goes back to its defaults: a new structure, the modal closing, Reset view. */
let baseToggles = null;
function activePdb(meta) {
  const want = String(activeStructure || "").toUpperCase();
  if (want && want !== String(meta.pdb_id).toUpperCase() && !ALIGN.isOverlaid(want))
    activeStructure = null;         // it was removed while active
  return String(activeStructure || meta.pdb_id).toUpperCase();
}

/* The fixed colours offered for a structure, in the order the atlas assigns them - the base
   structure's green first, then the four overlay colours, then a few more that stay distinct on
   the black background. */
const PRESET_COLOURS = [["#3fa96a", "colour_green"], ["#4f9de0", "colour_blue"],
  ["#d95f9a", "colour_pink"], ["#c9a227", "colour_yellow"], ["#a07ad6", "colour_violet"],
  ["#ee7a22", "colour_orange"], ["#e34948", "colour_red"], ["#1baf7a", "colour_teal"],
  ["#9aa2aa", "colour_grey"]];
document.addEventListener("click", e => {
  if (!e.target.closest || !e.target.closest(".structure-chip-wrap"))
    for (const pop of document.querySelectorAll(".colour-pop")) pop.hidden = true;
});

/* A structure's colour, chosen from its row in the superposition list - three agonist structures green
   and two antagonists orange, for instance. The well shows the colour with a ▾, so it reads as
   something that opens; the palette is a row of fixed colours, and "+" opens the system picker for
   anything else. The structure is repainted once, when a colour is chosen, not on every movement of
   the picker. (This used to sit in an "Active structure" strip above the panel, which repeated the
   list below it; the list rows now make a structure active and carry its colour.) */
function colourPicker(pdb, colour, isBase, onChange) {
  const apply = hex => {
    if (isBase) ALIGN.setBaseColour(hex); else ALIGN.setOverlayColour(pdb, hex);
    onChange();
  };
  const custom = el("input", { type:"color", class:"structure-colour-custom", value:colour,
    tabindex:"-1", "aria-hidden":"true", onchange:e => apply(e.target.value) });
  const pop = el("div", { class:"colour-pop", hidden:true, role:"group",
    "aria-label":t("v_colour_pick", { pdb }) }, [
    ...PRESET_COLOURS.map(([hex, name]) => {
      const c = el("button", { type:"button", class:"colour-preset" +
        (hex.toLowerCase() === colour.toLowerCase() ? " selected" : ""),
        title:t(name), "aria-label":t(name), onclick:e => { e.stopPropagation(); apply(hex); } });
      c.style.background = hex;
      return c;
    }),
    el("button", { type:"button", class:"colour-preset colour-add", text:"+",
      title:t("v_colour_custom"), "aria-label":t("v_colour_custom"),
      onclick:e => { e.stopPropagation(); custom.click(); } }),
    custom]);
  const swatch = el("i", { class:"structure-colour-swatch" });
  swatch.style.background = colour;
  const well = el("button", { type:"button", class:"structure-colour",
    title:t("v_colour_pick", { pdb }), "aria-label":t("v_colour_pick", { pdb }), "aria-haspopup":"true",
    "aria-expanded":"false", onclick:e => {
      e.stopPropagation();
      for (const other of document.querySelectorAll(".colour-pop")) if (other !== pop) other.hidden = true;
      pop.hidden = !pop.hidden; well.setAttribute("aria-expanded", pop.hidden ? "false" : "true");
      /* The palette is fixed so the scrolling side panel cannot clip it, which means it is placed
         here rather than by the stylesheet. Kept inside the window on both axes: at the right edge
         the grid would otherwise run off screen, and low down it opens upwards. */
      if (!pop.hidden) {
        pop.style.visibility = "hidden";
        const r = well.getBoundingClientRect(), box = pop.getBoundingClientRect(), gap = 4;
        const below = r.bottom + gap, fits = below + box.height <= window.innerHeight - gap;
        pop.style.left = Math.max(gap, Math.min(r.left, window.innerWidth - box.width - gap)) + "px";
        pop.style.top = (fits ? below : Math.max(gap, r.top - box.height - gap)) + "px";
        pop.style.visibility = "";
      }
    } }, [swatch, el("span", { class:"structure-colour-caret", "aria-hidden":"true", text:"▾" })]);
  return el("span", { class:"structure-chip-wrap" }, [well, pop]);
}

/* The layers the layer menu offers, read and written for any structure on screen - the base
   structure's through VIEW (and baseToggles, which outlives a rebuild of the side panel), an
   overlay's through ALIGN. The menu holds no state of its own. */
const BASE_DEFAULTS = { cartoon: true, ligand: true, contacts: true, motifs: false, motifLabels: true,
  surface: false, surfaceReceptor: false, surfaceLigand: false, lines: false, allLigands: false,
  ions: false, aux: false, spin: false, lipids: false, transducer: false };
/* Whether the base structure has anything to draw on a layer: no ligand, contacts or contact labels in
   an apo structure or an observation without a ligand. */
function baseHasLigand(meta) {
  const cur = (meta.observations || []).find(o => o.observation_id === VIEW.currentObservation());
  return meta.apo_status !== "confirmed_apo" && !!(cur && cur.ligand_selection);
}
function baseToggleState() {
  if (!baseToggles) baseToggles = Object.assign({}, BASE_DEFAULTS, VIEW.surfaceState(),
                                                { ligand: VIEW.ligandIsShown() });
  return baseToggles;
}
/* One structure's layers: its live state, and whether it has anything to draw on each. */
function baseLayer(meta, layer) {
  const lig = baseHasLigand(meta), shown = VIEW.ligandIsShown(), ix = VIEW.interactionLayerState();
  const bt = baseToggles || BASE_DEFAULTS;
  switch (layer) {
    case "shown": return { checked: VIEW.isVisible(), available: true };
    case "cartoon": return { checked: VIEW.cartoonShown(), available: true };
    case "sidechains": return { checked: !!bt.contacts, available: lig };
    case "labels": return { checked: !!bt.motifLabels, available: lig };
    case "ligand": return { checked: shown, available: lig };
    // On exactly when some interaction type is chosen for this structure (scene.js).
    case "interactions": return { checked: SCENE.hasContactTypes(meta.pdb_id), available: lig && shown };
    case "inter": return { checked: !!ix.inter, available: true };
    case "intra": return { checked: !!ix.intra, available: true };
    case "waterIons": return { checked: !!ix.waterIon, available: VIEW.hasWatersOrIons() };
    // The distance text belongs to the protein-ligand lines; with them off there is none to show.
    case "distances": return { checked: VIEW.distancesShown(),
                               available: lig && shown && SCENE.hasContactTypes(meta.pdb_id) };
    case "surfaceReceptor": return { checked: !!VIEW.surfaceState().surfaceReceptor, available: lig };
    case "surfaceLigand": return { checked: !!VIEW.surfaceState().surfaceLigand, available: lig };
    case "waters": return { checked: VIEW.watersShown(), available: VIEW.hasWaters() };
    case "lipids": return { checked: !!bt.lipids, available: VIEW.hasLipids() };
    case "transducer": return { checked: !!bt.transducer, available: VIEW.hasTransducer() };
    case "dimer": return { checked: VIEW.dimerShown(), available: VIEW.hasDimer() };
  }
  return { checked: false, available: false };
}
function overlayLayer(id, layer) {
  if (layer === "shown") return { checked: ALIGN.isVisible(id), available: true };
  const st = ALIGN.layerState(id) || {};
  let available = ALIGN.layerAvailable(id, layer);
  if (layer === "interactions") return { checked: SCENE.hasContactTypes(id), available };
  if (layer === "distances") available = available && SCENE.hasContactTypes(id);
  return { checked: !!st[layer], available };
}
function setBaseLayer(meta, layer, on, value) {
  const bt = baseToggleState();
  switch (layer) {
    case "shown": VIEW.setVisible(on); return;
    case "cartoon": bt.cartoon = on; VIEW.toggles.cartoon(on); return;
    case "sidechains": bt.contacts = on; VIEW.toggles.contacts(on); return;
    case "labels": bt.motifLabels = on; VIEW.toggles.motifLabels(on); return;
    case "ligand": bt.ligand = on; VIEW.toggles.ligand(on); return;
    case "waters": VIEW.toggles.waters(on); return;
    case "ligandMode": VIEW.toggles.ligandMode(value); return;
    // The protein-ligand layer only; the helical layers keep whatever the reader chose.
    // The layer is the chosen interaction types (scene.js): switching it as a whole means all or none.
    case "interactions": bt.lines = on; SCENE.applyContactPreset(meta.pdb_id, on ? "all" : "none"); return;
    case "distances": VIEW.setDistances(on); return;
    case "inter": case "intra":
      // Grouped by helix, and only the numbering table says which helix a residue is in: loaded
      // before the layer goes on, or it would draw nothing.
      if (!on) { VIEW.setInteractionLayer(layer, false); return; }
      return ensureResidueTable(meta).then(() => { VIEW.setInteractionLayer(layer, true); });
    case "waterIons": VIEW.setInteractionLayer("waterIon", on); return;
    case "surfaceReceptor": case "surfaceLigand":
      bt[layer] = on; bt.surface = bt.surfaceReceptor || bt.surfaceLigand; VIEW.toggles[layer](on); return;
    case "dimer": VIEW.toggles.dimer(on); return;
    case "lipids": case "transducer": {
      bt[layer] = on;
      const r = VIEW.toggles[layer](on);
      return r && typeof r.then === "function" ? r : undefined;
    }
  }
}
function setOverlayLayer(id, layer, on) {
  if (layer === "interactions") { SCENE.applyContactPreset(id, on ? "all" : "none"); return; }
  if (layer === "shown") ALIGN.setVisible(id, on); else ALIGN.setLayer(id, layer, on);
}
/* The groups of one structure's menu, in reading order. The helical interaction layers, the lipids
   and the transducer exist only for the base structure, so an overlay's menu does not list them. */
function sceneGroups(meta, id, many) {
  const baseId = String(meta.pdb_id).toUpperCase();
  const isBase = id === baseId;
  const st = layer => isBase ? baseLayer(meta, layer) : overlayLayer(id, layer);
  const item = (layer, label, extra) => Object.assign({ layer, label, kind: "check" }, st(layer), extra || {});
  const groups = [];
  groups.push({ title: t("scene_group_structure"), items: [
    ...(many ? [item("shown", t("scene_shown"))] : []),
    item("cartoon", t("scene_cartoon")), item("sidechains", t("v_side_chains")), item("labels", t("scene_labels"))] });
  const ligandItems = [item("ligand", t("v_ligand"))];
  if (isBase && baseHasLigand(meta) && VIEW.isPolymerLigand()) {
    const mode = VIEW.ligandModeNow();
    for (const [value, label] of [["cartoon", "v_ligand_cartoon"], ["licorice", "v_ligand_licorice"]])
      ligandItems.push({ layer: "ligandMode", value, kind: "radio", label: t(label), checked: mode === value,
                         available: VIEW.ligandIsShown() });
  }
  if (isBase) ligandItems.push(item("waters", t("scene_waters", { n: VIEW.waterCount() }),
    { hint: t(VIEW.hasWaters() ? "v_waters_hint" : "v_waters_none") }));
  groups.push({ title: t("scene_group_ligand"), items: ligandItems });
  groups.push({ title: t("scene_group_interactions"), items: [
    /* Protein-ligand opens its own panel - presets and interaction types - and is on exactly when some
       type is chosen: one control, so a type ticked is a type seen. */
    { layer: "ligandix", kind: "submenu", label: t("v_interactions_ligand"), hint: t("v_interactions_ligand_hint"),
      available: st("interactions").available, checked: SCENE.hasContactTypes(id), note: contactSummary([id]) },
    ...(isBase ? [item("inter", t("v_interactions_inter"), { hint: t("v_interactions_inter_hint") }),
                  item("intra", t("v_interactions_intra"), { hint: t("v_interactions_intra_hint") }),
                  item("waterIons", t("v_interactions_waterions"), { hint: t("v_interactions_waterions_hint") })] : []),
    item("distances", t("scene_distances"))] });
  groups.push({ title: t("scene_group_surfaces"), items: [
    item("surfaceReceptor", t("v_surface_receptor")), item("surfaceLigand", t("v_surface_ligand"))] });
  if (isBase) groups.push({ title: t("scene_group_partners"), items: [
    item("lipids", t("scene_lipids"), { hint: t(VIEW.hasLipids() ? "v_lipids_hint" : "v_lipids_none") }),
    item("transducer", t("v_transducer_layer"), { hint: VIEW.hasTransducer()
      ? t("v_transducer_hint", { chains: VIEW.transducerSummary() }) : t("v_transducer_none") }),
    item("dimer", t("v_dimer_layer"), { hint: VIEW.hasDimer()
      ? t("v_dimer_hint", { chains: VIEW.dimerSummary() }) : t("v_dimer_none") })] });
  return groups;
}
/* "All structures": the layers every structure can carry, each counted over the structures that
   have it and switched only on those. */
const ALL_LAYERS = [
  ["scene_group_structure", [["shown", "scene_shown"], ["cartoon", "scene_cartoon"], ["sidechains", "v_side_chains"],
                             ["labels", "scene_labels"]]],
  ["scene_group_ligand", [["ligand", "v_ligand"]]],
  ["scene_group_interactions", [["ligandix", "v_interactions_ligand"], ["distances", "scene_distances"]]],
  ["scene_group_surfaces", [["surfaceReceptor", "v_surface_receptor"], ["surfaceLigand", "v_surface_ligand"]]]];
function sceneIds(meta) {
  return [String(meta.pdb_id).toUpperCase(), ...ALIGN.overlayList().map(r => r.pdb)];
}
function layerOf(meta, id, layer) {
  return id === String(meta.pdb_id).toUpperCase() ? baseLayer(meta, layer) : overlayLayer(id, layer);
}
function allGroups(meta) {
  const ids = sceneIds(meta);
  return ALL_LAYERS.map(([title, layers]) => ({ title: t(title), items: layers.map(([layer, label]) => {
    if (layer === "ligandix") {
      const able = ids.filter(id => layerOf(meta, id, "interactions").available);
      const on = able.filter(id => SCENE.hasContactTypes(id)).length;
      return { layer, label: t(label), kind: "submenu", available: able.length > 0, note: contactSummary(able),
               checked: !on ? false : on === able.length ? true : "mixed" };
    }
    const able = ids.map(id => layerOf(meta, id, layer)).filter(s => s.available);
    const on = able.filter(s => s.checked).length;
    return { layer, label: t(label), kind: "check", available: able.length > 0,
             checked: !able.length ? false : on === able.length ? true : on === 0 ? false : "mixed" };
  }) }));
}
function displayGroups() {
  const items = [];
  // Colour mode only means something with more than one structure, where each takes its own colour.
  if (ALIGN.hasOverlays())
    for (const [value, label] of [["structure", "scene_colour_structure"], ["element", "scene_colour_element"]])
      items.push({ layer: "mode", value, kind: "radio", label: t(label), checked: SCENE.colourMode() === value,
                   available: true });
  return [{ title: "", items }];
}
/* The protein-ligand panel (third level, opened from Protein-ligand under a structure or All
   structures): presets first, as actions, then one box per interaction type. For All structures a box
   is ticked when every structure that can have the layer has the type, mixed when some do. */
function ligandixTargets(meta, target) {
  return target === "all"
    ? sceneIds(meta).filter(id => layerOf(meta, id, "interactions").available) : [target];
}
function contactTypeGroups(meta, target) {
  const ids = ligandixTargets(meta, target);
  return [
    { title: t("scene_contact_presets"), items: ["all", "hbond_ionic", "none"].map(name =>
        ({ layer: "preset", value: name, kind: "action", label: t("scene_preset_" + name), available: ids.length > 0 })) },
    { title: t("scene_contact_types"), items: SCENE.CONTACT_TYPES.map(([key]) => {
        const on = ids.filter(id => SCENE.contactTypeOn(id, key)).length;
        return { layer: "ctype", value: key, kind: "check", label: t("scene_ctype_" + key), available: ids.length > 0,
                 checked: !ids.length || on === 0 ? false : on === ids.length ? true : "mixed" }; }) }];
}
/* What the Protein-ligand row says beside its arrow: off, all, or how many types. */
function contactSummary(ids) {
  const sizes = ids.map(id => SCENE.contactTypesOf(id).size);
  if (!sizes.length || sizes.every(n => n === 0)) return t("scene_ix_off");
  if (sizes.every(n => n === SCENE.CONTACT_TYPES.length)) return t("scene_preset_all");
  if (new Set(sizes).size !== 1) return t("scene_ix_mixed");
  return sizes[0] === 1 ? t("scene_ix_count_one") : t("scene_ix_count", { n: sizes[0] });
}
function setSceneItem(meta, id, layer, on, value) {
  const baseId = String(meta.pdb_id).toUpperCase();
  if (id.endsWith("|ligandix")) {
    for (const x of ligandixTargets(meta, id.slice(0, -"|ligandix".length))) {
      if (layer === "preset") SCENE.applyContactPreset(x, value);
      else if (layer === "ctype") SCENE.setContactType(x, value, on);
    }
    return;
  }
  if (id === "display") {
    if (layer === "mode") SCENE.setColourMode(value);
    return;
  }
  if (id === "all") {
    const waits = [];
    for (const x of sceneIds(meta)) if (layerOf(meta, x, layer).available) {
      const r = x === baseId ? setBaseLayer(meta, layer, on) : setOverlayLayer(x, layer, on);
      if (r && r.then) waits.push(r);
    }
    return waits.length ? Promise.all(waits) : undefined;
  }
  return id === baseId ? setBaseLayer(meta, layer, on, value) : setOverlayLayer(id, layer, on);
}
function paintSceneMenu(meta) {
  const host = document.getElementById("scene-menu");
  if (!host) return;
  const baseId = String(meta.pdb_id).toUpperCase();
  const many = ALIGN.hasOverlays();
  renderSceneMenu(host, {
    ctx: designContext(meta),
    rows: () => [{ id: baseId, label: meta.pdb_id, isBase: true, hidden: !VIEW.isVisible(),
                   colour: many ? ALIGN.baseColour() : "#646a73" }]
      .concat(ALIGN.overlayList().map(r => ({ id: r.pdb, label: r.pdb, isBase: false, hidden: !ALIGN.isVisible(r.pdb),
        colour: "#" + r.colour.toString(16).padStart(6, "0") }))),
    groups: id => id.endsWith("|ligandix") ? contactTypeGroups(meta, id.slice(0, -"|ligandix".length))
      : id === "display" ? displayGroups()
      : id === "all" ? allGroups(meta) : sceneGroups(meta, id, many),
    set: (id, layer, on, value) => setSceneItem(meta, id, layer, on, value),
    // Display holds the colour mode, which only means something with more than one structure.
    hasDisplay: () => many,
    changed: () => buildViewerSide(meta),
  });
}

/* The view's own tools, on the canvas rather than in the side panel: the background (a sun / moon
   switch), a snapshot of the 3D view, and the 2D diagram. The diagram takes whatever is on screen -
   the structure being viewed, then each superposed one in the order it was added - so a three-way
   superposition downloads as three panels side by side. */
const ICON_SUN = '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4.2"/><g stroke-width="2" stroke-linecap="round"><path d="M12 2.5v2.6M12 18.9v2.6M2.5 12h2.6M18.9 12h2.6M5.3 5.3l1.8 1.8M16.9 16.9l1.8 1.8M5.3 18.7l1.8-1.8M16.9 7.1l1.8-1.8"/></g></svg>';
const ICON_MOON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 14.6A8.3 8.3 0 0 1 9.4 4a8.3 8.3 0 1 0 10.6 10.6z"/><path d="M17.6 3.2l.6 1.5 1.5.6-1.5.6-.6 1.5-.6-1.5-1.5-.6 1.5-.6z"/></svg>';
const ICON_CAMERA = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h3.2l1.6-2.2h6.4L16.8 7H20a1.5 1.5 0 0 1 1.5 1.5v9A1.5 1.5 0 0 1 20 19H4a1.5 1.5 0 0 1-1.5-1.5v-9A1.5 1.5 0 0 1 4 7z" fill="none" stroke-width="1.8"/><circle cx="12" cy="12.8" r="3.4" fill="none" stroke-width="1.8"/></svg>';
function buildViewerToolbar() {
  const host = document.getElementById("viewer-toolbar");
  if (!host) return;
  clear(host);
  host.hidden = false;
  /* One switch: the background is either dark or light. The track shows the sun on light and the moon
     on dark; aria-checked is "dark background". */
  const bg = el("button", { class: "theme-switch", type: "button", role: "switch",
    "aria-label": t("v_background_switch") });
  const paint = () => {
    const dark = VIEW.currentBackground() === "black";
    bg.setAttribute("aria-checked", dark ? "true" : "false");
    bg.classList.toggle("is-dark", dark);
    bg.title = dark ? t("v_background_black") : t("v_background_white");
    bg.innerHTML = '<span class="theme-icon">' + (dark ? ICON_MOON : ICON_SUN) + '</span><span class="theme-knob"></span>';
  };
  bg.addEventListener("click", () => {
    VIEW.setBackground(VIEW.currentBackground() === "black" ? "white" : "black");
    paint();
  });
  paint();
  const snap = el("button", { class: "canvas-tool", type: "button", "aria-label": t("v_snapshot"),
    title: t("v_snapshot"), onclick: () => VIEW.snapshot() });
  snap.innerHTML = ICON_CAMERA;
  const diagram = el("button", { class: "canvas-tool canvas-tool-text", type: "button", text: "2D",
    "aria-label": t("v_diagram"), title: t("v_diagram_hint"), onclick: ev => {
      const specs = [VIEW.diagramSpec(), ...ALIGN.diagramSpecs()].filter(Boolean);
      const name = specs.map(x => x.meta.pdb_id).join("-") + "-2d";
      // Shift gives the vector original, which is what a figure needs and a PNG cannot be turned
      // back into. The plain click stays a PNG because that is what most people want to look at.
      const done = ev.shiftKey ? DIAGRAM.downloadSVG(specs, name) : DIAGRAM.downloadPNG(specs, name);
      /* Said on the canvas, not only in the tooltip: a click that downloads nothing and changes nothing
         visible reads as a broken button. The diagram sketches small molecules; a peptide or antibody
         ligand has no such sketch. */
      if (!done) {
        const why = VIEW.isPolymerLigand() ? t("v_diagram_polymer") : t("v_diagram_none");
        diagram.title = why; diagram.classList.add("is-empty");
        note.textContent = why; note.hidden = false;
        setTimeout(() => { diagram.title = t("v_diagram_hint"); diagram.classList.remove("is-empty");
                           note.hidden = true; }, 4000);
      }
    } });
  const note = el("span", { class: "canvas-tool-note", role: "status", hidden: true });
  host.append(note, bg, snap, diagram);
}

/* "Focus on": one or more generic positions (6x51, or 6.51 as Ballesteros-Weinstein writes it) or
   motif names (DRY, NPxxY, CWxP, PIF, ionic lock, sodium pocket, TM5-TM7 tyrosines). Confirmed, the
   positions are marked on every structure on screen - each at its own residue there - the scene shows
   only what is marked, and the camera goes to it. Clearing goes back to the pocket. */
const FOCUS_MOTIFS = [[/^dry$/i, "DRY_region"], [/^npxxy$/i, "NPxxY_region"], [/^cwxp$/i, "CWxP_W6x48_switch"],
  [/^pif$/i, "PIF_connector"], [/^ionic[\s_-]*lock$/i, "ionic_lock_pair"], [/^sodium([\s_-]*pocket)?$/i, "sodium_pocket_network"],
  [/^(tm5[\s_-]*tm7[\s_-]*)?tyrosines?([\s_-]*network)?$/i, "TM5_TM7_tyrosine_network"],
  [/^aromatic([\s_-]*pocket)?$/i, "aromatic_pocket"], [/^tm5[\s_-]*polar$/i, "tm5_polar"]];
export function parseFocusQuery(text) {
  const positions = new Set(), unknown = [];
  // Multi-word motif names first, so "ionic lock" is not read as two unknown words.
  let rest = " " + String(text || "").replace(/[,;]+/g, " ") + " ";
  for (const [re, id] of FOCUS_MOTIFS) {
    const src = re.source.replace(/^\^/, "").replace(/\$$/, "");
    const words = new RegExp("\\s(" + src + ")(?=\\s)", "ig");
    rest = rest.replace(words, () => { for (const p of VIEW.motifPositions(id) || []) positions.add(p); return " "; });
  }
  for (const tok of rest.split(/\s+/).filter(Boolean)) {
    const m = /^(\d{1,2})[x.](\d{2,3})$/i.exec(tok);
    if (m) positions.add(m[1] + "x" + m[2]); else unknown.push(tok);
  }
  return { positions: [...positions], unknown };
}
function buildFocusField(meta) {
  const marked = VIEW.queryPositionList();
  const input = el("input", { type: "search", class: "focus-input", spellcheck: "false",
    placeholder: t("v_focus_placeholder"), "aria-label": t("v_focus_label"), value: marked.join(" ") });
  const note = el("p", { class: "muted small focus-note", hidden: true, role: "status" });
  const apply = async () => {
    const { positions, unknown } = parseFocusQuery(input.value);
    if (!positions.length) {
      note.hidden = false; note.textContent = unknown.length ? t("v_focus_unknown", { list: unknown.join(", ") }) : "";
      if (!unknown.length) clearFocus();
      return;
    }
    await ensureResidueTable(meta);
    VIEW.setQueryPositions(positions);
    VIEW.setFocusSelection(true);
    if (!VIEW.frameQuery() && ALIGN.hasOverlays()) ALIGN.frameAll();
    // The scene shows what was asked for; the panel only speaks up about what it could not read.
    note.hidden = !unknown.length;
    note.textContent = unknown.length ? t("v_focus_unknown", { list: unknown.join(", ") }) : "";
    paintSceneMenu(meta);
  };
  const clearFocus = () => {
    input.value = "";
    VIEW.setQueryPositions([]);
    VIEW.setFocusSelection(false);
    VIEW.focusPocket();
    note.hidden = true;
  };
  input.addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); apply(); } });
  return el("div", { class: "focus-field" }, [
    el("label", { class: "focus-label", text: t("v_focus_label") }),
    el("div", { class: "focus-controls" }, [input,
      el("button", { class: "btn small", type: "button", text: t("v_focus_go"), onclick: apply }),
      el("button", { class: "btn small", type: "button", text: "×", title: t("v_focus_clear"),
        "aria-label": t("v_focus_clear"), onclick: clearFocus })]),
    note]);
}

function buildViewerSide(meta) {
  const side = document.getElementById("viewer-side");
  clear(side);
  paintSceneMenu(meta);
  /* What the panel changes - the observation, the active structure, an overlay - changes what the layer
     menu offers, so the menu is redrawn after any click here (a property, so rebuilding the panel does
     not stack listeners). */
  side.onclick = () => setTimeout(() => paintSceneMenu(meta), 0);
  side.appendChild(el("h3", { class: "side-title", text: meta.pdb_id + " - " + V.plainName(meta.receptor_name || "") }));
  side.appendChild(el("p", { class: "muted small side-meta", text: meta.species + " · " +
    (meta.experimental_method ? methodLabel(meta.experimental_method) : "") + " · " +
    (meta.resolution != null ? meta.resolution + " Å" : "") }));
  if ((meta.observations || []).length > 1) {
    const selectObservation = id => applyObservation(meta, id);
    // Keep a native selector for assistive technology and automated keyboard checks, while the
    // visible disclosure below can wrap very long chemical/peptide names inside the side panel.
    const sel = el("select", { class:"observation-native", "aria-label": t("observation"),
      onchange:e => selectObservation(e.target.value) });
    for (const o of meta.observations) sel.appendChild(el("option", { value: o.observation_id,
      text: (o.ligand_name || o.ligand_entity_id) + observationMode(o),
      selected: o.observation_id === VIEW.currentObservation() }));
    const currentObservation = meta.observations.find(o =>
      o.observation_id === VIEW.currentObservation()) || meta.observations[0];
    const picker = el("details", { class:"observation-picker", open:true }, [
      el("summary", { text:observationText(currentObservation) }),
      el("div", { class:"observation-options" }, meta.observations.map(o => el("button", {
        class:"observation-option" + (o === currentObservation ? " selected" : ""),
        type:"button", "aria-current":o === currentObservation ? "true" : null,
        onclick:() => selectObservation(o.observation_id) }, [
        el("span", { text:observationText(o) }),
        observationDrawable(o) ? null
          : el("span", { class:"observation-flag", text:t("observation_undisplayable") })
      ].filter(Boolean))))
    ]);
    side.appendChild(el("label", { class:"observation-heading" }, [
      el("span", { text:t("observation") }),
      el("span", { class:"observation-count", text:String(meta.observations.length) })]));
    side.appendChild(el("p", { class:"observation-hint", text:t("observation_hint") }));
    side.appendChild(sel); side.appendChild(picker);
  }
  const active = activePdb(meta);
  const onBase = active === String(meta.pdb_id).toUpperCase();
  const ctrl = el("div", { class: "viewer-tools" });
  /* The layer switches - cartoon, side chains, labels, ligand, the three interaction layers,
     surfaces, lipids, transducer - are in the layer menu over the canvas (views/scenemenu.js), for
     every structure on screen at once. This row keeps the actions. */
  const cur = (meta.observations || []).find(o => o.observation_id === VIEW.currentObservation());
  ctrl.appendChild(el("button", { class: "viewer-tool viewer-tool-reset", text: t("v_reset"),
    onclick: () => { VIEW.resetView(); baseToggles = null; buildViewerSide(meta); } }));
  buildViewerToolbar();
  /* The switch between the two residue lists. It sits with the other quick controls because that
     is where a reader is already looking when they decide the pocket is not the thing they came
     for; the framing follows, because a position on the intracellular end of TM6 is off screen
     while the camera is still on the ligand. */
  const wholeButton = el("button", { class:"viewer-tool viewer-tool-whole",
    "aria-pressed": wholeReceptor ? "true" : "false",
    text: wholeReceptor ? t("v_back_to_pocket") : t("v_whole_receptor"),
    onclick: async () => {
      const next = !wholeReceptor;
      if (next) {
        wholeButton.disabled = true;
        wholeButton.textContent = t("v_whole_loading");
        await ensureResidueTable(meta);
        wholeButton.disabled = false;
      }
      wholeReceptor = next;
      if (wholeReceptor) VIEW.frameReceptor(); else VIEW.focusPocket();
      buildViewerSide(meta);
      const r = parseRoute();
      if (r.view === "3d") navigate(Object.assign({}, r, { whole: wholeReceptor ? "1" : null }), true);
    } });
  ctrl.appendChild(wholeButton);
  /* Measurement is a mode, not an action: while it is on, a click in the scene picks an atom
     instead of doing nothing, and the panel below reports what the picks add up to. */
  const measureButton = el("button", { class:"viewer-tool viewer-tool-measure",
    "aria-pressed": VIEW.isMeasuring() ? "true" : "false",
    text: t("v_measure"), onclick: () => {
      VIEW.setMeasureMode(!VIEW.isMeasuring(), () => paintMeasure());
      // The overlays switch to ball-and-stick with the base structure, or half the scene stays
      // unclickable in a mode whose whole purpose is clicking atoms.
      ALIGN.refreshStyle();
      paintMeasure();
    } });
  ctrl.appendChild(measureButton);
  side.appendChild(ctrl);
  side.appendChild(buildFocusField(meta));

  side.appendChild(el("div", { class: "viewer-actions" }, [
    el("button", { class: "btn", text: t("v_pocket"), onclick: () => VIEW.focusPocket() })
  ]));

  /* Redrawn in place rather than by rebuilding the side panel, so picking an atom does not reset
     the scroll position or the disclosure states around it. */
  const measureSection = el("div", { class: "viewer-section measure-section", hidden: true });
  function paintMeasure() {
    const on = VIEW.isMeasuring();
    measureButton.setAttribute("aria-pressed", on ? "true" : "false");
    measureButton.classList.toggle("selected", on);
    // Kept measurements outlive measurement mode, so their list stays while any are kept.
    const anyKept = VIEW.measureKeptList().length > 0;
    measureSection.hidden = !on && !anyKept;
    clear(measureSection);
    if (!on && !anyKept) return;
    measureSection.appendChild(el("h4", { class:"viewer-section-title", text:t("v_measure_title") }));
    const picks = VIEW.measureList();
    const result = VIEW.measureResult();
    const kept = VIEW.measureKeptList();
    const format = r => r.unit === "angstrom"
      ? r.value.toFixed(2) + " Å" : r.value.toFixed(1) + "°";
    /* With something superposed, "F6x52 CE1 - F6x52 CE1" names the same position in two different
       receptors and reads as a measurement from an atom to itself. The structure is prefixed only
       when there is more than one on screen, so the ordinary single-structure readout is unchanged. */
    const many = ALIGN.hasOverlays();
    const atomText = a => (many && a.struct ? a.struct + " " : "") + a.residue + " " +
      (a.atomName || "?");
    const atomsLine = atoms => atoms.map(atomText).join(" - ");
    /* Kept measurements first: they are answers, and they stay on screen while the next question
       is being picked out. */
    if (kept.length) {
      const list = el("div", { class:"measure-kept" });
      kept.forEach(r => list.appendChild(el("div", { class:"measure-kept-row" }, [
        el("div", {}, [
          el("span", { class:"measure-kind", text:t("v_measure_" + r.kind) }),
          el("strong", { class:"measure-kept-value", text:r.value === null ? "—" : format(r) })]),
        el("div", { class:"muted small", text:atomsLine(r.atoms) }),
        el("button", { class:"measure-remove", type:"button", "aria-label":t("v_measure_remove"),
          title:t("v_measure_remove"), text:"×", onclick:() => VIEW.measureRemoveKept(r.id) })])));
      measureSection.appendChild(list);
    }
    if (on) measureSection.appendChild(el("p", { class:"muted small",
      text: VIEW.measureFull() ? t("v_measure_full") : t("v_measure_hint") }));
    if (picks.length) {
      const list = el("ol", { class:"measure-picks" });
      for (const p of picks) list.appendChild(el("li", {}, [
        el("strong", { text:(many && p.struct ? p.struct + " " : "") + p.residue }),
        el("span", { class:"muted", text:" · " + (p.atomName || "?") })]));
      measureSection.appendChild(list);
    }
    if (result && result.value !== null) {
      measureSection.appendChild(el("p", { class:"measure-value" }, [
        el("span", { class:"measure-kind", text:t("v_measure_" + result.kind) }),
        el("strong", { text:format(result) })]));
    } else if (picks.length) {
      measureSection.appendChild(el("p", { class:"muted small", text:t("v_measure_need_more") }));
    }
    const actions = el("div", { class:"measure-actions" });
    if (result && result.value !== null) actions.appendChild(el("button",
      { class:"btn small btn-primary", type:"button", text:t("v_measure_keep"),
        title:t("v_measure_keep_hint"), onclick:() => VIEW.measureKeep() }));
    if (picks.length) actions.appendChild(el("button", { class:"btn small", type:"button",
      text:t("v_measure_undo"), onclick:() => VIEW.measureUndo() }));
    if (picks.length || kept.length) actions.appendChild(el("button", { class:"btn small",
      type:"button", text:t("v_measure_clear"), onclick:() => VIEW.measureClear() }));
    /* Everything the panel is showing, in the order it is showing it: the kept measurements and,
       if it resolves, the one still being picked. A reader who took a measurement wants it in a
       notebook, not retyped. */
    const exportable = kept.concat(result && result.value !== null
      ? [Object.assign({ id:null, atoms:picks }, result)] : []);
    if (exportable.length) {
      const options = el("div", { class:"measure-download-options", hidden:true });
      const cell = (r, i) => { const a = r.atoms[i];
        return a ? (a.struct ? a.struct + " " : "") + a.chain + ":" + a.seq + " " +
          a.residue + " " + (a.atomName || "?") : ""; };
      const columns = [
        { key:"n", label:"#", get:(r, i) => i + 1 },
        { key:"type", label:t("v_measure_type"), get:r => r.kind },
        { key:"value", label:t("v_measure_value"),
          get:r => r.unit === "angstrom" ? r.value.toFixed(3) : r.value.toFixed(2) },
        { key:"unit", label:t("v_measure_unit"), get:r => r.unit === "angstrom" ? "angstrom" : "degree" },
        { key:"pdb", label:"PDB", get:() => meta.pdb_id },
        { key:"atoms", label:t("v_measure_atoms"),
          get:r => r.atoms.map(a => (a.struct ? a.struct + " " : "") + a.residue + " " +
            (a.atomName || "?")).join(" - ") },
        { key:"atom1", label:"atom 1", get:r => cell(r, 0) },
        { key:"atom2", label:"atom 2", get:r => cell(r, 1) },
        { key:"atom3", label:"atom 3", get:r => cell(r, 2) },
        { key:"atom4", label:"atom 4", get:r => cell(r, 3) }];
      // toCSV passes only the row, so the running number is materialised here instead.
      const rows = exportable.map((r, i) => Object.assign({}, r, { n:i + 1 }));
      const cols = columns.map(c => c.key === "n"
        ? { key:"n", label:"#", get:r => r.n } : c);
      const metaLines = () => ({
        structure: meta.pdb_id, receptor: V.plainName(meta.receptor_name || ""),
        note: "geometry computed from the deposited coordinates; distances in angstrom, "
            + "angles and dihedrals in degrees" });
      const base = "measurements_" + meta.pdb_id;
      options.appendChild(el("button", { class:"btn small", type:"button", text:t("export_csv"),
        onclick:() => download(base + ".csv", toCSV(cols, rows, metaLines())) }));
      options.appendChild(el("button", { class:"btn small", type:"button", text:t("export_xlsx"),
        onclick:() => downloadXLSX(base + ".xlsx",
          [{ name:t("v_measure_title"), columns:cols, rows }]) }));
      const toggle = el("button", { class:"btn small", type:"button", "aria-expanded":"false",
        text:t("v_measure_download"), onclick:() => {
          options.hidden = !options.hidden;
          toggle.setAttribute("aria-expanded", options.hidden ? "false" : "true");
        } });
      actions.appendChild(toggle);
      measureSection.appendChild(actions);
      measureSection.appendChild(options);
    } else if (actions.childNodes.length) measureSection.appendChild(actions);
  }
  VIEW.setMeasureMode(VIEW.isMeasuring(), () => paintMeasure());

  // The residue list is what a reader works with; the motif shortcuts sit under it.
  const contactSection = el("div", { class: "viewer-section contact-section" });
  const motifSection = el("div", { class: "viewer-section motif-section" });
  const motifs = VIEW.motifGroups();
  if (motifs.length || VIEW.hasCovalentBond()) {
    motifSection.appendChild(el("h4", { class: "viewer-section-title", text: t("v_motif_shortcuts") }));
    /* With structures superposed the shortcuts answer on all of them, which is what they are
       pressed for. This limits them to the active structure instead, for the reader comparing four
       receptors who wants to see one of them on its own. Offered only when there is something to
       choose between. */
    if (ALIGN.hasOverlays()) {
      const scoped = () => VIEW.motifScope() !== null;
      const scopeButton = el("button", { class:"motif-scope-toggle",
        "aria-pressed":scoped() ? "true" : "false",
        text:scoped() ? t("v_motif_scope_active") : t("v_motif_scope_all"),
        title:t("v_motif_scope_hint"),
        onclick:() => {
          VIEW.setMotifScope(scoped() ? null : activePdb(meta));
          scopeButton.setAttribute("aria-pressed", scoped() ? "true" : "false");
          scopeButton.classList.toggle("selected", scoped());
          scopeButton.textContent = scoped() ? t("v_motif_scope_active") : t("v_motif_scope_all");
          paintFocus();
        } });
      scopeButton.classList.toggle("selected", scoped());
      motifSection.appendChild(el("div", { class:"motif-scope-row" }, [scopeButton]));
    }
    const list = el("div", { class: "motif-picker" });
    if (VIEW.hasCovalentBond()) {
      list.appendChild(el("div", { class:"motif-group-title group-covalent",
        text:t("v_group_covalent") }));
      const row = el("div", { class:"motif-group-row" });
      // Hiding the ligand hides its covalent bond too; the panel is rebuilt after either changes.
      const shown = VIEW.ligandIsShown();
      const b = el("button", { class:"motif-button covalent-button" + (shown ? " selected" : ""),
        "aria-pressed":shown ? "true" : "false", text:t("v_covalent_toggle"), onclick:() => {
          const on = b.getAttribute("aria-pressed") !== "true";
          b.setAttribute("aria-pressed", on ? "true" : "false");
          b.classList.toggle("selected", on);
          VIEW.toggles.covalent(on);
        } });
      row.appendChild(b); list.appendChild(row);
    }
    for (const group of ["ligand", "activation", "structural"]) {
      const rows = motifs.filter(m => m.group === group);
      if (!rows.length) continue;
      list.appendChild(el("div", { class: "motif-group-title group-" + group,
        text: t("v_group_" + group) }));
      const row = el("div", { class: "motif-group-row" });
      for (const motif of rows) {
        const b = el("button", { class: "motif-button motif-" + motif.group, "aria-pressed": "false",
          text: motif.label,
          "aria-label":motif.label + " - " + motif.tooltip,
          onclick: () => {
            const selected = VIEW.toggleMotif(motif.id);
            b.classList.toggle("selected", selected);
            b.setAttribute("aria-pressed", selected ? "true" : "false");
            paintFocus();
          } });
        const tip = el("span", { class:"motif-pattern-popover", role:"tooltip" });
        motif.pattern.forEach((token, index) => {
          if (index) tip.appendChild(document.createTextNode(", "));
          if (token.wildcard) tip.appendChild(el("span", { class:"motif-pattern-wildcard",
            text:token.wildcard }));
          else {
            tip.appendChild(el("strong", { text:token.aa }));
            tip.appendChild(el("span", { text:token.position }));
          }
        });
        if (motif.differenceText) tip.appendChild(el("span", {
          class:"motif-pattern-warning", text:motif.differenceText }));
        row.appendChild(el("span", { class:"motif-button-wrap" }, [b, tip]));
      }
      list.appendChild(row);
    }
    motifSection.appendChild(list);
  }
  /* Clears whichever structure is active. Without this, residues picked on an overlay could be
     taken off only one at a time, because this control reached past the switcher to the base
     structure - the same class of bug the switcher was added to end. */
  motifSection.appendChild(el("button", { class: "clear-selection", text: t("v_clear_selection"),
    onclick: () => {
      if (onBase) VIEW.clearSelections(); else ALIGN.clearOverlaySelection(active);
      buildViewerSide(meta);
    } }));

  /* Offered wherever a selection is made, and only while there is one: with nothing selected the
     control would be promising to hide everything. */
  const focusRow = el("div", { class:"focus-row" });
  function paintFocus() {
    clear(focusRow);
    if (!VIEW.hasSelection()) { focusRow.hidden = true; return; }
    focusRow.hidden = false;
    const on = VIEW.isFocusSelection();
    focusRow.appendChild(el("button", { class:"btn small focus-toggle" + (on ? " selected" : ""),
      type:"button", "aria-pressed": on ? "true" : "false", title: t("v_focus_hint"),
      text: on ? t("v_focus_off") : t("v_focus_on"),
      onclick: () => { VIEW.setFocusSelection(!VIEW.isFocusSelection()); buildViewerSide(meta); } }));
  }
  paintFocus();

  /* The binding-site list of the active structure: the base structure's from its observation, an
     overlay's its own. It used to list the base structure's whatever was active, while the
     whole-receptor grid beside it followed the active structure. */
  const contacts = onBase ? VIEW.contactResidues() : ALIGN.contactList(active);
  const isPicked = r => onBase ? VIEW.isResidueSelected(r.chain, r.seq)
                               : ALIGN.isOverlayResidueSelected(active, r.chain, r.seq);
  const pick = r => onBase ? VIEW.toggleResidue(r.chain, r.seq)
                           : ALIGN.toggleOverlayResidue(active, r.chain, r.seq);
  if (wholeReceptor) {
    buildReceptorColumns(contactSection, meta, paintFocus);
  } else if (contacts.length) {
    contactSection.appendChild(el("h4", { class: "viewer-section-title",
      text: t("v_contact_list") + (ALIGN.hasOverlays() ? " - " + active : "") }));
    contactSection.appendChild(el("p", { class: "muted small", text: t("v_click_hint") }));
    const list = el("div", { class: "residue-picker" });
    for (const r of contacts) {
      const initiallySelected = isPicked(r);
      const b = el("button", { class: "residue-button" + (initiallySelected ? " selected" : ""),
        "aria-pressed": initiallySelected ? "true" : "false", onclick: () => {
          const selected = pick(r);
          b.classList.toggle("selected", selected);
          b.setAttribute("aria-pressed", selected ? "true" : "false");
          paintFocus();
        } });
      if (r.motif) {
        b.appendChild(el("strong", { class: "residue-motif", text: r.motif }));
        b.appendChild(el("span", { class: "residue-name", text: r.residue }));
        b.appendChild(el("span", { class: "residue-distance", text: r.distance }));
      } else b.textContent = r.label;
      list.appendChild(b);
    }
    contactSection.appendChild(list);
  }
  side.appendChild(focusRow);
  side.appendChild(measureSection);
  paintMeasure();
  side.appendChild(buildAlignSection(meta));
  side.appendChild(contactSection);
  side.appendChild(motifSection);

  const legend = el("div", { class: "viewer-legend" });
  const legendRow = (cls, text) => el("div", { class: "legend-row" }, [
    el("i", { class: "legend-swatch " + cls }), el("span", { text }) ]);
  legend.appendChild(legendRow("ligand", (cur && cur.ligand_name) || t("ligand")));
  legend.appendChild(legendRow("contact", t("v_legend_contact")));
  legend.appendChild(legendRow("selected", t("v_legend_selected")));
  legend.appendChild(legendRow("motif-ligand", t("v_legend_motif_ligand")));
  legend.appendChild(legendRow("motif-activation", t("v_legend_motif_activation")));
  if (cur && cur.binding_site_class === "covalent_core_site")
    legend.appendChild(legendRow("covalent", t("v_legend_covalent")));
  side.appendChild(legend);
  side.appendChild(el("p", { class: "viewer-hint", text: t("v_mouse_hint") }));
  side.appendChild(el("a", { class: "btn link side-source", href: meta.full_structure_url, target: "_blank",
    rel: "noopener", text: t("v_source") }));
  if (!meta.auxiliary_chains_included)
    side.appendChild(el("p", { class: "muted small side-aux", text:
      (document.documentElement.lang === "tr" ? meta.auxiliary_note_tr : meta.auxiliary_note_en) ||
      meta.auxiliary_note_en }));
  designLayoutSide(Object.assign(designContext(meta), { side }));
}

/* What a design module may use: the atlas's own modules and a few of this file's helpers. */
function designContext(meta) {
  return { meta, t, el, clear, getLang, VIEW, ALIGN, SCENE,
    activePdb: () => activePdb(meta),
    setActive: pdb => { activeStructure = pdb; if (VIEW.motifScope() !== null) VIEW.setMotifScope(pdb); buildViewerSide(meta); },
    isWhole: () => wholeReceptor,
    rebuild: () => buildViewerSide(meta),
    paintLayers: () => paintSceneMenu(meta),
    // The structure opened afresh on the same observation: overlays, layers, picks, focus all gone.
    reopen: () => openModal(String(meta.pdb_id), VIEW.currentObservation()) };
}

/* The whole receptor, as seven columns - one helix each, read from the extracellular end down,
   which is the order the positions themselves are numbered in. A column rather than a single long
   list because the question a reader brings here is almost always about one helix ("what is along
   TM3?"), and a flat list of two hundred and fifty buttons answers it only by scrolling.

   Clicking a position draws that residue and labels it; clicking again takes it away. That is the
   same control the pocket list already offered, so the two lists behave identically and only their
   contents differ. */
/* `onSelectionChange` is passed in rather than reached for: this function lives outside
   buildViewerSide, so the panel's own repaint is not in its scope - a click here was throwing
   silently while every assertion still passed. */
function buildReceptorColumns(container, meta, onSelectionChange) {
  /* Reads whichever structure the switcher has active, so the question "what is along TM6 of the
     structure I superposed" has the same answer path as it does for the base structure. */
  const active = activePdb(meta);
  const onBase = active === String(meta.pdb_id).toUpperCase();
  container.appendChild(el("h4", { class:"viewer-section-title",
    text:t("v_whole_list") + (onBase ? "" : " - " + active) }));
  const segments = onBase ? VIEW.receptorSegments() : ALIGN.segmentsOf(active);
  if (!segments.length) {
    container.appendChild(el("p", { class:"notice small", text:t("v_whole_unavailable") }));
    return;
  }
  const helices = segments.filter(s => s.helix);
  const other = segments.find(s => !s.helix);
  container.appendChild(el("p", { class:"muted small", text:t("v_whole_hint") }));
  // Said once, where a reader can act on it: the green cards are not something they clicked.
  if (onBase && VIEW.hasQueryMarks())
    container.appendChild(el("p", { class:"muted small tm-query-note",
      text:t("v_whole_query_note", { n:VIEW.queryPositionList().length }) }));
  const isSelected = row => onBase ? VIEW.isResidueSelected(row.c, row.n)
    : ALIGN.isOverlayResidueSelected(active, row.c, row.n);
  const toggle = row => onBase ? VIEW.toggleResidue(row.c, row.n)
    : ALIGN.toggleOverlayResidue(active, row.c, row.n);
  const residueButton = row => {
    const selected = isSelected(row);
    const mutated = !!row.w;
    const title = [
      row.a + row.p,
      row.u ? row.a + row.u + " · PDB " + row.c + ":" + row.n : row.c + ":" + row.n,
      row.query ? t("v_whole_is_query") : null,
      row.contact ? t("v_whole_is_contact") : null,
      mutated ? t("v_whole_mutated", { wild:row.w, construct:row.a }) : null
    ].filter(Boolean).join(" · ");
    const b = el("button", {
      class:"tm-residue" + (selected ? " selected" : "") + (row.contact ? " is-contact" : "") +
        (row.query ? " is-query" : "") + (mutated ? " is-mutated" : ""),
      "aria-pressed":selected ? "true" : "false", title,
      "aria-label":title,
      onclick:() => {
        const on = toggle(row);
        b.classList.toggle("selected", on);
        b.setAttribute("aria-pressed", on ? "true" : "false");
        if (onSelectionChange) onSelectionChange();
      } }, [
      el("strong", { class:"tm-residue-aa", text:row.a }),
      el("span", { class:"tm-residue-pos", text:row.p })]);
    return b;
  };
  const grid = el("div", { class:"tm-columns" });
  for (const g of helices) {
    const list = el("div", { class:"tm-column-list" });
    for (const row of g.residues) list.appendChild(residueButton(row));
    grid.appendChild(el("div", { class:"tm-column" }, [
      el("div", { class:"tm-column-head" }, [
        el("span", { class:"tm-column-name", text:g.segment }),
        el("span", { class:"tm-column-count", text:String(g.residues.length) })]),
      list]));
  }
  container.appendChild(grid);
  /* A helix with nothing to list is left out of the grid, and left out silently a reader cannot
     tell "this structure does not resolve TM6" from "the atlas could not number it" - they had to
     ask. It is the second: the residues are usually there in the coordinates, but the alignment
     the generic numbering is derived from did not reach them, so there is no position to click.
     Three structures out of 1346 are in this state, which is exactly why it needs saying: nobody
     will have seen it before and nothing else on the page accounts for the gap. */
  const absent = VIEW.helixOrder().filter(h => !helices.some(g => g.segment === h));
  if (absent.length) container.appendChild(el("p", { class:"notice small tm-missing",
    text:t("v_whole_missing_helices", { list: absent.join(", ") }) }));
  // H8 and the resolved loop residues are as real as the helical ones; they are simply not one of
  // the seven columns, so they get a disclosure of their own instead of being dropped.
  if (other) {
    /* One column per loop, in the order they run along the chain, like the helices above. As a
       single run of buttons a reader looking for ECL2 had to find where ICL2 stopped. */
    const LOOP_ORDER = ["ICL1", "ECL1", "ICL2", "ECL2", "ICL3", "ECL3", "H8"];
    const bySegment = new Map();
    for (const row of other.residues) {
      if (!bySegment.has(row.s)) bySegment.set(row.s, []);
      bySegment.get(row.s).push(row);
    }
    const order = [...bySegment.keys()].sort((a, b) =>
      (LOOP_ORDER.indexOf(a) + 1 || 99) - (LOOP_ORDER.indexOf(b) + 1 || 99));
    const loops = el("div", { class:"tm-columns tm-loop-columns" });
    for (const seg of order) {
      const list = el("div", { class:"tm-column-list" });
      for (const row of bySegment.get(seg)) list.appendChild(residueButton(row));
      loops.appendChild(el("div", { class:"tm-column" }, [
        el("div", { class:"tm-column-head" }, [
          el("span", { class:"tm-column-name", text:seg }),
          el("span", { class:"tm-column-count", text:String(bySegment.get(seg).length) })]),
        list]));
    }
    // Open, like the seven columns beside it. A reader who asked for the whole receptor asked for
    // this part of it too; closing it by default would hide the only H8 and loop positions there
    // are behind a disclosure they have no reason to suspect.
    container.appendChild(el("details", { class:"tm-other", open:true }, [
      el("summary", { text:t("v_segment_other") + " (" + other.residues.length + ")" }), loops,
      el("p", { class:"muted small", text:t("v_loops_note") })]));
  }
}

/* ------------------------------------------------------------------ render */
async function render(r) {
  const manifest = L.getManifest();
  // The motif query panel keeps its whole state in the address. A route change confined to that
  // panel's own keys is handed to the mounted panel, because re-rendering the view would take
  // the query input out of the document and the caret with it - which is what stopped the panel
  // from being addressable in the first place.
  if (MQ.canUpdateInPlace(r)) { MQ.applyRoute(r); buildChrome(manifest); setStatus(""); return; }
  buildChrome(manifest);
  setStatus(t("loading"));
  const main = MAIN();
  clear(main);
  try {
    if (r.family && r.family !== lastFamily) { ST.resetFilters(); if (lastFamily) L.evictFamily(lastFamily); lastFamily = r.family; }
    let node;
    switch (r.view) {
      case "landing": node = await V.landing(main); break;
      case "overview": navigate({ family: r.family, view: "structures" }, true); return;
      case "structures": node = await V.structures(main, r.family, openModal, r.site, r.pdb); break;
      // The panel view is the same explorer as Yapılar, sourced from a panel payload.
      case "panels": {
        // Fall back to whatever panel this build actually carries; an offline single-family
        // export may not include Gs at all.
        const available = Object.keys(L.getManifest().panel_files || {});
        /* "Every panel at once" is not one of the carried payloads - it is joined from them - so it
           has to be let through here, and only where there is more than one panel to join. It is
           also where the view opens: landing in Gs answers a question the reader did not ask, and
           the strip is right there to narrow it. */
        const anyUsable = available.length > 1;
        const panel = ((r.panel === L.ANY_PANEL || !r.panel) && anyUsable) ? L.ANY_PANEL
          : available.includes(r.panel) ? r.panel
          : (available.includes("gs") ? "gs" : available[0]);
        if (!panel) { fatal(t("err_route")); return; }
        node = await V.structures(main, null, openModal, null, r.pdb, { panelSlug: panel }); break;
      }
      // The ligand route used to be the structure list with a class filter applied, which made it
      // a second copy of that page and counted a compound once per deposition. It now has its own
      // view, whose unit is the ligand; the class filter it replaced still exists in Structures.
      case "ligands": node = await ligandExplorer(main, r.ligand); break;
      // Rebuilt as its own module: the panel scores receptors rather than filtering depositions,
      // and its state is restored from the route rather than from a closure.
      // Find motif: one question and its answer. The detailed panel (entropy, weights, the position
      // reference) is the same scoring read in full, linked from the page's settings.
      case "motifsearch": case "motiffind": node = await motifFind(main, r); break;
      case "motifpanel": node = await MQ.motifQuery(main, r); break;
      // A family taken apart by ligand class and distance threshold; its state is in the route.
      case "contactmap": node = await contactMap(main, r); break;
      case "evidence": node = await V.evidence(main, r.family, r.open === "1"); break;
      case "contacts": case "interfaces": case "motifs": case "compare":
        // replaceState fires no hashchange, so the redirected route is rendered here; returning
        // without it left a reader who followed an old link with an empty page.
        navigate(r.family ? { family: r.family, view: "structures" } : { view: "landing" }, true);
        return render(parseRoute());
      case "guide": node = await V.guide(main); break;
      case "methods": node = await V.methods(); break;
      case "sources": node = await V.sources(); break;
      case "references": node = await V.references(main, r.family); break;
      case "cite": node = await V.cite(main, r.pdb, r.family); break;
      case "3d":
        // A deep link may name a structure without naming a family. The modal is the point of
        // the route, so render whatever context we can behind it rather than failing.
        node = r.family ? await V.structures(main, r.family, openModal, r.site, r.pdb) : await V.landing(main);
        break;
      default: node = null;
    }
    if (!node) { fatal(t("err_route")); setStatus(""); return; }
    main.appendChild(node);
    // Re-entering render() while the same structure is already open - which a language change
    // does - must not tear the stage down and rebuild it; the user would lose the camera and
    // every toggle. Only open when the modal is not already showing this structure.
    if (r.view === "3d" && r.pdb) {
      const m = document.getElementById("modal");
      const already = m && !m.hidden && VIEW.meta_() && VIEW.meta_().pdb_id === r.pdb;
      if (!already) await openModal(r.pdb, r.observation, null,
        { whole: r.whole === "1", mark: r.mark });
      /* The address can change while the modal stays open - Back and Forward between the two
         residue lists do exactly that, and so does editing the hash by hand. Without this the
         panel kept whatever the last click left behind and the address quietly lied about it. */
      else await syncWholeReceptor(r.whole === "1");
    }
  } catch (e) {
    fatal(L.errorMessage(e));
  }
  setStatus("");
}

/* ------------------------------------------------------------------ boot */
async function boot() {
  initLang(); initTheme();
  const langSel = document.getElementById("lang");
  const themeSel = document.getElementById("theme");
  for (const l of ["tr", "en"]) langSel.appendChild(el("option", { value: l, text: l.toUpperCase(),
    selected: getLang() === l }));
  for (const th of themes()) themeSel.appendChild(el("option", { value: th,
    text: t("theme_" + th), selected: getTheme() === th }));
  langSel.addEventListener("change", e => {
    setLang(e.target.value);
    // language change must not resize a hidden stage
    VIEW.lifecycle.resizeStageIfVisible();
    render(parseRoute());
    const m = document.getElementById("modal");
    if (m && !m.hidden) { const meta = VIEW.meta_(); if (meta) buildViewerSide(meta); }
  });
  themeSel.addEventListener("change", e => {
    setTheme(e.target.value);
    VIEW.lifecycle.resizeStageIfVisible();
  });
  if (L.isFileProtocol) {
    document.getElementById("filewarn").hidden = false;
    document.getElementById("filewarn").textContent = t("err_file");
  }
  try { await L.loadManifest(); }
  catch (e) { fatal(L.errorMessage(e)); return; }
  const m = L.getManifest();
  setupGlobalSearch();
  // No release banner (owner review, 2026-11-30): scope and limitations are stated in context, in
  // Methods, in each family overview and beside the numbers they qualify.
  document.title = m.atlas_title;
  onRoute(render);
  startRouter();
}
window.addEventListener("DOMContentLoaded", boot);
window.__atlas = { diagnostics: () => VIEW.lifecycle.diagnostics(), cache: () => L.cacheStats(),
  overlays: () => ALIGN.overlayDiagnostics(),
  // Read-only, for the browser tests: whether receptor identification ran in a worker.
  identifyWorker: () => IDENT.usesWorker(),
  // For the browser tests only: a controlled workload / forced paths, and the last ranking's timing.
  identifyTest: o => IDENT.setTestOptions(o || {}),
  identifyLast: () => IDENT.lastRunInfo(),
  // Read-only, for the browser tests: the names of the components on the current stage.
  stageComponents: () => { const s = VIEW.lifecycle.getStage(); return s ? s.compList.map(c => c.name) : []; },
  localExport: (id, kind) => kind === "pdb" ? ALIGN.localPdb(id) : ALIGN.localCsv(id),
  // Read-only, for the browser tests: every representation in the scene, by component.
  sceneReps: () => {
    const describe = c => !c ? null : { name: c.name, visible: c.visible !== false,
      reps: c.reprList.map(r => { const p = r.getParameters ? r.getParameters() : {};
        const type = r.repr ? r.repr.type : r.name;
        return { type, colorScheme: p.colorScheme, colorValue: p.colorValue,
                 radiusScale: p.radiusScale, opacity: p.opacity, visible: r.visible !== false,
                 labelVisible: p.labelVisible, sele: type === "contact" || type === "label" ? p.sele : undefined,
                 // What was actually built, not that a representation exists: vertices in its buffers.
                 vertices: type === "contact" ? ((r.repr && r.repr.bufferList) || []).reduce((n, b) => {
                   const pos = b && b.geometry && b.geometry.attributes && b.geometry.attributes.position;
                   return n + (pos ? pos.count : 0); }, 0) : undefined,
                 labels: type === "label" && p.labelText ? Object.values(p.labelText) : undefined }; }) };
    return { scene: SCENE.snapshot(), base: describe(VIEW.baseComponent()),
             overlays: ALIGN.overlayList().map(o => Object.assign({ id: o.pdb }, describe(ALIGN.componentOf(o.pdb)))) };
  } };
