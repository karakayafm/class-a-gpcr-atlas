/* The superposition panel's second way in: a structure from the reader's own computer.
 *
 * The steps are shown in the order they are decided - reference receptor, model, receptor chain, what
 * the mapping found, which positions carry the fit - and each can be changed without choosing the
 * file again. The state lives here rather than in the DOM because the viewer side is rebuilt from
 * scratch whenever the scene changes, and a half-finished upload must survive that.
 *
 * Every string that comes from the file (its name, chain and residue names) is set as text, never as
 * markup. Nothing is written to the URL or to browser storage.
 */
import { t } from "../core/i18n.js";
import { el, clear } from "../components/dom.js";
import { download, downloadBlob } from "../components/csv.js";
import * as L from "../data/loader.js";
import * as ALIGN from "../viewer/align.js";
import * as VIEW from "../viewer/viewer.js";
import { LocalStructureError } from "../viewer/local_structure.js";
import * as IDENT from "../viewer/identify.js";
import * as SA from "../viewer/seqalign.js";

let pending = null;
let uploadSeq = 0;       // the newest file chosen; an older one still being read is dropped when it finishes      // { prepared, reference, modelIndex, candidates, chainIndex, fitSet, hetero, confirmed,
                         //   identified, cards, atlas, atlasMap, numbering }
let referenceIndex = null;
let metricDefs = null;
let motifPositions = null;
let catalogue = null;
let signatures = null;

export function resetLocalUpload() { pending = null; uploadSeq++; }

function plain(html) {
  const d = document.createElement("div");
  d.innerHTML = String(html || "");
  return d.textContent || "";
}

function errorText(e) {
  if (e instanceof LocalStructureError) return t("local_err_" + e.code, { detail: e.detail ?? "" });
  return L.errorMessage ? L.errorMessage(e) : String(e && e.message || e);
}

async function ensureCatalogues() {
  if (!referenceIndex) referenceIndex = await L.loadReceptorReferenceIndex();
  if (!metricDefs) {
    try {
      const mc = await L.loadGlobal("motif_catalogue.json");
      metricDefs = mc.geometry_metrics || []; motifPositions = mc.all_positions || [];
    } catch (e) { metricDefs = []; motifPositions = []; }
  }
  if (!catalogue) catalogue = await L.loadReceptorCatalogue();
  if (!signatures) { try { signatures = await L.loadAtlasSignatures(); } catch (e) { signatures = null; } }
}

async function remap(P = pending) {
  const reference = await L.loadReceptorReference(P.referenceEntry);
  P.reference = reference;
  P.candidates = ALIGN.localCandidates(P.prepared, P.modelIndex, reference);
  // The chain the identification picked, when it is among the candidates; otherwise the best ranked.
  const want = P.identified && P.identified.chain;
  const at = P.candidates.chains.findIndex(c => !c.error && c.chain === want);
  P.chainIndex = at >= 0 ? at : 0;
  P.confirmed = false;
  await findAtlasMatch(P);
}

/* Is the chosen chain a structure the atlas already has? Then its structure-based numbering is offered
   beside the sequence-based one (the default), with how many residues the two number differently. */
async function findAtlasMatch(P = pending) {
  P.atlas = null; P.atlasMap = null; P.atlasDiff = null; P.numbering = "sequence";
  const chosen = P.candidates && P.candidates.chains[P.chainIndex];
  if (!chosen || chosen.error || !signatures) return;
  const m = ALIGN.atlasMatch(P.prepared, P.modelIndex, chosen.chain, chosen, signatures);
  if (!m) return;
  try {
    const table = await L.loadReceptorResidues(m.pdb);
    P.atlasMap = ALIGN.atlasMapping(chosen, table, m, chosen.chain);
    const seqPos = new Map(chosen.rows.map(r => [r.n, r.p]));
    const atlasPos = new Map(P.atlasMap.rows.map(r => [r.n, r.p]));
    let diff = 0;
    for (const n of new Set([...seqPos.keys(), ...atlasPos.keys()])) if (seqPos.get(n) !== atlasPos.get(n)) diff++;
    P.atlasDiff = diff; P.atlas = m;
  } catch (e) { P.atlas = null; P.atlasMap = null; }
}

/* The best candidates' exact numbering (the same mapping the reader would get), for the cards: how
   many generic positions each would give the chosen chain. Three reference files at most. */
async function scoreCards(P = pending) {
  const id = P.identified;
  P.cards = [];
  if (!id || !id.candidates.length) return;
  const chain = ALIGN.localChains(P.prepared, P.modelIndex).find(c => c.name === id.chain);
  for (const c of id.candidates) {
    let mapped = null, status = null;
    try {
      const m = SA.mapChain(chain.residues, await L.loadReceptorReference(c.entry));
      mapped = m.mapped; status = SA.assess(m).status;
    } catch (e) { /* the card still shows the alignment numbers */ }
    P.cards.push(Object.assign({ mapped, status }, c));
  }
  // An automatic choice also has to give enough generic positions to fit on.
  if (id.mode === "auto" && P.cards[0] && P.cards[0].status === "reject") id.mode = "none";
}

/* The upload controls. onDone is called when an upload has been superposed (the caller rebuilds the
   panel); repaint redraws just this section. */
export function buildLocalUpload(meta, onDone) {
  const box = el("div", { class: "local-upload" });
  /* An offline family export carries no GPCRdb reference sequences, so nothing could be numbered:
     the control is not offered there, and the reason is given instead of a control that always fails.
     Its manifest is a copy of the full one and still lists the index, so the export flag decides,
     not the listing alone (the browser test on a real export caught exactly that). */
  const manifest = L.getManifest && L.getManifest();
  if (!manifest || manifest.offline_export ||
      !(manifest.global_files || {})["receptor_reference/index.json"]) {
    box.appendChild(el("p", { class: "muted small", text: t("local_unavailable_here") }));
    return box;
  }
  const status = el("p", { class: "align-status", role: "status", "aria-live": "polite", hidden: true });
  const say = (text, isError) => {
    status.textContent = text || ""; status.hidden = !text;
    status.classList.toggle("align-error", !!isError);
  };
  const fileInput = el("input", { type: "file", class: "local-file", id: "local-structure-file",
    accept: ".pdb,.ent,.cif,.mmcif,.gz,chemical/x-pdb,chemical/x-cif", "aria-label": t("local_choose") });
  const steps = el("div", { class: "local-steps" });

  const repaint = () => { clear(steps); if (pending) paintSteps(); };

  fileInput.addEventListener("change", async () => {
    const file = fileInput.files && fileInput.files[0];
    fileInput.value = "";
    if (!file) return;
    /* Each file gets a number; whatever an older one finishes after a newer one was chosen is dropped,
       so a slow identification never paints its result over the file the reader chose next. */
    const mine = ++uploadSeq;
    const current = () => mine === uploadSeq;
    pending = null; repaint();
    say(t("local_reading", { name: "" }) + file.name, false);
    try {
      await ensureCatalogues();
      const prepared = await ALIGN.prepareLocal(file);
      if (!current()) return;
      // Nothing to identify or number: said as it was before identification came first.
      if (!ALIGN.localChains(prepared, 0).some(c => c.residues.length)) {
        say(t("local_err_no_protein"), true); repaint(); return;
      }
      const P = { prepared, referenceEntry: "", modelIndex: 0, fitSet: "all",
                  hetero: new Set(), confirmed: false, candidates: null, chainIndex: 0,
                  identified: null, cards: [], numbering: "sequence" };
      /* Which receptor this is, from the local catalogue - not the receptor on screen, which is only
         the right reference when the upload happens to be the same receptor. */
      say(t("local_identifying"), false);
      P.identified = await IDENT.identifyChains(ALIGN.localChains(prepared, 0), catalogue);
      if (!current()) return;
      await scoreCards(P);
      if (!current()) return;
      if (P.identified.mode === "auto") {
        P.referenceEntry = P.identified.candidates[0].entry;
        await remap(P);
        if (!current()) return;
      }
      pending = P;
      say("", false);
    } catch (e) { if (!current()) return; pending = null; say(errorText(e), true); }
    repaint();
  });

  function paintSteps() {
    const P = pending, prep = P.prepared;
    let stepNo = 0;
    const step = text => (++stepNo) + ". " + text;
    steps.appendChild(el("p", { class: "small" }, [
      el("strong", { text: t("local_file") + " " }), el("span", { text: prep.fileName }),
      el("span", { class: "muted", text: " · " + (prep.format === "cif" ? "mmCIF" : "PDB") +
        (prep.compressed ? " (gzip)" : "") + " · " + t("local_models", { n: prep.models }) })]));

    // 1. Reference receptor: what the local catalogue identified, the close candidates, or a choice.
    const pick = async entry => {
      P.referenceEntry = entry; say("", false);
      try { await remap(); } catch (e) { say(errorText(e), true); }
      repaint();
    };
    const card = c => el("button", { type: "button", class: "local-candidate" +
        (c.entry === P.referenceEntry ? " is-chosen" : ""), "data-entry": c.entry,
        "aria-pressed": c.entry === P.referenceEntry ? "true" : "false", onclick: () => pick(c.entry) }, [
      el("strong", { text: plain(c.name || c.entry) + (c.gene ? " (" + c.gene + ")" : "") }),
      el("span", { class: "muted small", text: c.entry + " · " + (c.species || "") }),
      el("span", { class: "small", text: t("local_candidate_line", { tm: (100 * c.tm_identity).toFixed(1),
        tmPairs: c.tm_compared, whole: (100 * c.identity).toFixed(1), aligned: c.aligned, helices: c.helices,
        mapped: c.mapped == null ? "—" : c.mapped }) }),
      el("span", { class: "muted small", text: t(c.atlas ? "local_candidate_atlas_yes" : "local_candidate_atlas_no") +
        " · " + t("local_candidate_source") })]);
    const cards = list => el("div", { class: "local-candidates" }, list.map(card));
    const id = P.identified;
    if (id) {
      const head = el("div", { class: "local-step local-identify" }, [
        el("span", { class: "local-step-title", text: step(t("local_reference")) })]);
      if (id.mode === "auto" && P.cards[0]) {
        const c = P.cards[0];
        head.appendChild(el("p", { class: "small local-identified" }, [
          el("span", { text: t("local_identified") + " " }),
          el("strong", { text: plain(c.name || c.entry) + (c.gene ? " (" + c.gene + ")" : "") }),
          el("span", { class: "muted", text: " · " + c.entry + " · " + (c.species || "") + " · TM " +
            (100 * c.tm_identity).toFixed(1) + "%" })]));
        if (P.cards.length > 1)
          head.appendChild(el("details", { class: "local-others" }, [
            el("summary", { class: "small", text: t("local_identify_other") }), cards(P.cards)]));
      } else if (id.mode === "choose") {
        head.appendChild(el("p", { class: "small notice", text: t("local_identify_choose") }));
        head.appendChild(cards(P.cards));
      } else {
        head.appendChild(el("p", { class: "small notice", text: t("local_identify_none") }));
        if (P.cards.length) head.appendChild(cards(P.cards));
      }
      steps.appendChild(head);
    }
    const refInput = el("input", { type: "search", class: "align-input", list: "local-ref-list",
      value: P.referenceEntry, placeholder: t("local_reference_placeholder"),
      "aria-label": t("local_reference") });
    const dl = el("datalist", { id: "local-ref-list" });
    for (const r of referenceIndex.receptors || [])
      dl.appendChild(el("option", { value: r.entry_name, label: plain(r.receptor_name) + " · " + (r.species || "") }));
    const applyRef = async () => {
      const v = refInput.value.trim();
      if (v === P.referenceEntry) return;
      if (!(referenceIndex.receptors || []).some(r => r.entry_name === v)) {
        say(t("local_err_reference_unknown"), true); return;
      }
      P.referenceEntry = v; say("", false);
      try { await remap(); } catch (e) { say(errorText(e), true); }
      repaint();
    };
    refInput.addEventListener("change", applyRef);
    refInput.addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); applyRef(); } });
    steps.appendChild(el("label", { class: "local-step" }, [
      el("span", { class: id ? "local-step-sub small muted" : "local-step-title",
        text: id ? t("local_reference_override") : step(t("local_reference")) }), refInput, dl]));
    if (!P.referenceEntry || !P.candidates) {
      steps.appendChild(el("p", { class: "muted small", text: t("local_reference_needed") }));
      return;
    }

    // 2. Model
    if (prep.models > 1) {
      const sel = el("select", { "aria-label": t("local_model") });
      for (let i = 0; i < prep.models; i++)
        sel.appendChild(el("option", { value: String(i), text: String(i + 1), selected: i === P.modelIndex }));
      sel.addEventListener("change", async () => {
        P.modelIndex = Number(sel.value);
        try { await remap(); } catch (e) { say(errorText(e), true); }
        repaint();
      });
      steps.appendChild(el("label", { class: "local-step" }, [
        el("span", { class: "local-step-title", text: step(t("local_model")) }), sel]));
    }

    // 3. Receptor chain
    const C = P.candidates;
    if (!C.chains.length) { steps.appendChild(el("p", { class: "align-status align-error", text: t("local_err_no_protein") })); return; }
    if (C.blankAmbiguous)
      steps.appendChild(el("p", { class: "notice small", text: t("local_warn_blank_chains") }));
    const chainSel = el("select", { "aria-label": t("local_chain") });
    C.chains.forEach((c, i) => chainSel.appendChild(el("option", { value: String(i), selected: i === P.chainIndex,
      text: c.error ? c.label + " — " + t("local_err_" + c.error, { detail: c.errorLength }) :
        c.label + " — " + t("local_chain_option", { identity: (100 * c.identity).toFixed(1),
          tm: (100 * c.tm_identity).toFixed(1), mapped: c.mapped, helices: c.tm_helices.length }) })));
    chainSel.addEventListener("change", async () => {
      P.chainIndex = Number(chainSel.value); P.confirmed = false;
      await findAtlasMatch(); repaint();
    });
    steps.appendChild(el("label", { class: "local-step" }, [
      el("span", { class: "local-step-title", text: step(t("local_chain")) }), chainSel]));
    const chosen = C.chains[P.chainIndex];
    if (chosen.error) { steps.appendChild(el("p", { class: "align-status align-error",
      text: t("local_err_" + chosen.error, { detail: chosen.errorLength }) })); return; }

    // 4. What the mapping found
    const a = chosen.assessment;
    steps.appendChild(el("div", { class: "local-summary small" }, [
      el("p", { text: t("local_mapping_summary", { identity: (100 * chosen.identity).toFixed(1),
        tm: (100 * chosen.tm_identity).toFixed(1), tmPairs: chosen.tm_compared, pairs: chosen.compared,
        aligned: chosen.aligned, mapped: chosen.mapped, helices: chosen.tm_helices.join(", ") || "—",
        mutations: chosen.mutations, dropped: chosen.dropped_low_local_identity }) }),
    ]));
    if (chosen.duplicates)
      steps.appendChild(el("p", { class: "notice small", text: t("local_warn_duplicates", { n: chosen.duplicates }) }));
    for (const issue of a.issues)
      steps.appendChild(el("p", { class: a.status === "reject" ? "align-status align-error" : "notice small",
        text: t("local_issue_" + issue, { receptor: P.referenceEntry }) }));
    // Refused under this reference: the catalogue's best matches, one click away.
    const better = P.cards.filter(c => c.entry !== P.referenceEntry);
    if (a.status === "reject" && better.length) {
      steps.appendChild(el("p", { class: "small", text: t("local_suggestions") }));
      steps.appendChild(cards(better));
    }
    if (a.status === "confirm") {
      const box = el("input", { type: "checkbox", checked: P.confirmed });
      box.addEventListener("change", () => { P.confirmed = box.checked; repaint(); });
      steps.appendChild(el("label", { class: "small local-confirm" }, [box,
        el("span", { text: " " + t("local_confirm", { receptor: P.referenceEntry }) })]));
    }

    /* The chain is a structure the atlas has, residue for residue: its structure-based numbering - what
       superposing that structure by its PDB code uses - is offered beside the sequence-based one, which
       stays the default; how many residues the two number differently is said. */
    if (P.atlas && P.atlasMap && a.status !== "reject") {
      const box = el("div", { class: "local-step", role: "radiogroup", "aria-label": t("local_numbering") });
      box.appendChild(el("span", { class: "local-step-title", text: step(t("local_numbering")) }));
      box.appendChild(el("p", { class: "small", text: t("local_atlas_match", { pdb: P.atlas.pdb, chain: P.atlas.chain,
        n: P.atlas.count }) }));
      for (const [value, label] of [["sequence", t("local_numbering_sequence", { receptor: P.referenceEntry })],
                                    ["atlas", t("local_numbering_atlas", { pdb: P.atlas.pdb })]]) {
        const r = el("input", { type: "radio", name: "local-numbering", value, checked: P.numbering === value });
        r.addEventListener("change", () => { if (r.checked) P.numbering = value; });
        box.appendChild(el("label", { class: "small" }, [r, el("span", { text: " " + label })]));
      }
      box.appendChild(el("p", { class: "muted small", text: t("local_numbering_diff", { n: P.atlasDiff }) }));
      steps.appendChild(box);
    }

    // 5. Hetero groups the reader may show as ligand-like
    const others = C.hetero.filter(g => g.kind === "other");
    const hidden = C.hetero.filter(g => g.kind !== "other").reduce((n, g) => n + g.residues.length, 0);
    if (others.length) {
      const list = el("div", { class: "local-hetero" });
      for (const g of others) {
        const box = el("input", { type: "checkbox", checked: P.hetero.has(g.resname) });
        box.addEventListener("change", () => { if (box.checked) P.hetero.add(g.resname); else P.hetero.delete(g.resname); });
        list.appendChild(el("label", { class: "small" }, [box,
          el("span", { text: " " + g.resname + " ×" + g.residues.length })]));
      }
      steps.appendChild(el("div", { class: "local-step" }, [
        el("span", { class: "local-step-title", text: step(t("local_hetero")) }), list]));
    }
    if (hidden) steps.appendChild(el("p", { class: "muted small", text: t("local_hetero_hidden", { n: hidden }) }));

    // 6. Fit set
    const fit = el("div", { class: "local-step", role: "radiogroup", "aria-label": t("local_fit_set") });
    fit.appendChild(el("span", { class: "local-step-title", text: step(t("local_fit_set")) }));
    for (const [value, label] of [["all", t("local_fit_all")], ["tm", t("local_fit_tm")], ["motifs", t("local_fit_motifs")]]) {
      const r = el("input", { type: "radio", name: "local-fit", value, checked: P.fitSet === value });
      r.addEventListener("change", () => { if (r.checked) P.fitSet = value; });
      fit.appendChild(el("label", { class: "small" }, [r, el("span", { text: " " + label })]));
    }
    steps.appendChild(fit);

    const go = el("button", { class: "btn small", text: t("align_add"),
      disabled: a.status === "reject" || (a.status === "confirm" && !P.confirmed) });
    go.addEventListener("click", async () => {
      go.disabled = true;
      // The residues of the chosen groups, by identity; the names are only for display.
      const heteroResidues = C.hetero.filter(g => P.hetero.has(g.resname))
        .flatMap(g => g.residues.map(r => r.index));
      const mapping = P.numbering === "atlas" && P.atlasMap ? P.atlasMap : chosen;
      // How the reference was chosen, for the exports: automatically, from the candidates, or typed.
      const top = P.identified && P.identified.candidates[0];
      const card = (P.cards || []).find(c => c.entry === P.referenceEntry);
      const selection = !P.identified ? "typed"
        : P.identified.mode === "auto" && top && top.entry === P.referenceEntry ? "automatic"
        : card ? "chosen_from_candidates" : "typed";
      const identification = { selection, mode: P.identified ? P.identified.mode : null,
        tm_identity: card ? card.tm_identity : null, mapped: card ? card.mapped : null };
      const res = await ALIGN.addLocalOverlay(prep, { modelIndex: P.modelIndex, chain: chosen.chain,
        reference: P.referenceEntry, mapping, fitSet: P.fitSet, heteroNames: [...P.hetero],
        heteroResidues, metricDefs, motifPositions, identification });
      if (res && res.stale) return;          // the viewer was reopened meanwhile; this panel is gone
      if (res && res.error) { go.disabled = false; say(res.error, true); return; }
      pending = null; say("", false);
      ALIGN.frameAll();
      onDone(res.pdb);
    });
    steps.appendChild(el("div", { class: "align-controls" }, [go]));
  }

  // One row, like the PDB-code row above it: what it is, and the button. The explanation is in the guide.
  box.appendChild(el("div", { class: "local-row" }, [
    el("span", { class: "local-row-label", text: t("local_title") }),
    el("label", { class: "btn small local-choose", for: "local-structure-file",
      tabindex: "0", role: "button", text: t("local_choose"),
      onkeydown: e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); fileInput.click(); } } })]));
  box.appendChild(fileInput);
  box.appendChild(status);
  box.appendChild(steps);
  repaint();
  return box;
}

/* What an uploaded overlay shows once it is on screen: the mapping, the fit, where it moved, the
   descriptive geometry, and the exports. */
export function buildLocalDetails(id, onChange) {
  const S = ALIGN.localSummary(id);
  if (!S) return null;
  const box = el("div", { class: "local-details" });
  const note = el("p", { class: "align-status align-error", role: "alert", hidden: true });
  const fail = text => { note.textContent = text; note.hidden = false; };
  box.appendChild(el("h4", { class: "viewer-section-title", text: t("local_details_title", { id: S.id }) }));
  box.appendChild(note);
  box.appendChild(el("p", { class: "small", text: t("local_details_line", { file: S.fileName, model: S.model,
    models: S.models, chain: S.chain || "(blank)", reference: S.reference }) }));
  box.appendChild(el("p", { class: "small", text: t("local_mapping_summary", { identity: (100 * S.identity).toFixed(1),
    tm: (100 * S.tmIdentity).toFixed(1), tmPairs: S.tmCompared, pairs: S.compared, aligned: S.aligned, mapped: S.mapped, helices: S.helices.join(", ") || "—", mutations: S.mutations,
    dropped: S.dropped }) }));

  // Fit set, re-fitted from the coordinates as loaded.
  const fit = el("div", { class: "local-step", role: "radiogroup", "aria-label": t("local_fit_set") });
  fit.appendChild(el("span", { class: "local-step-title", text: t("local_fit_set") }));
  for (const [value, label] of [["all", t("local_fit_all")], ["tm", t("local_fit_tm")], ["motifs", t("local_fit_motifs")]]) {
    const r = el("input", { type: "radio", name: "local-fit-" + S.id, value, checked: S.fitSet === value });
    r.addEventListener("change", () => {
      if (!r.checked) return;
      const res = ALIGN.setLocalFitSet(S.id, value);
      if (res.error) { fail(res.error); return; }
      onChange();
    });
    fit.appendChild(el("label", { class: "small" }, [r, el("span", { text: " " + label })]));
  }
  box.appendChild(fit);
  box.appendChild(el("p", { class: "small", text: t("local_fit_result", { rmsd: S.rmsd.toFixed(2), n: S.n,
    set: ({ tm: t("local_fit_tm"), motifs: t("local_fit_motifs") })[S.fitSet] || t("local_fit_all") }) }));
  const how = ALIGN.localNumbering(S.id);
  if (how && how.method === "atlas_structure")
    box.appendChild(el("p", { class: "muted small", text: t("local_numbered_atlas", { structure: how.structure }) }));
  box.appendChild(el("p", { class: "muted small", text: S.pocketFromBase ? t("local_pocket_from_base")
    : S.hetero.length ? t("local_pocket_from_hetero", { groups: S.hetero.join(", ") }) : t("local_pocket_none") }));
  /* Pocket residues the mapping left unnumbered are still drawn; their labels carry their own number
     and a star. Most often this means the reference receptor is not the uploaded one. */
  if (S.unnumberedContacts.length)
    box.appendChild(el("p", { class: "muted small local-unnumbered", text: t("local_unnumbered_contacts",
      { n: S.unnumberedContacts.length }) }));

  // Where it moved
  box.appendChild(el("h5", { text: t("local_displacement_title") }));
  const top = el("table", { class: "local-table small" });
  top.appendChild(el("tr", {}, [el("th", { text: t("local_col_position") }), el("th", { text: t("local_col_residue") }),
    el("th", { text: "Å" })]));
  for (const d of S.top)
    top.appendChild(el("tr", {}, [el("td", { text: d.position }), el("td", { text: d.aa + d.n }),
      el("td", { text: d.distance.toFixed(2) })]));
  box.appendChild(top);
  const seg = el("table", { class: "local-table small" });
  seg.appendChild(el("tr", {}, [el("th", { text: t("local_col_segment") }), el("th", { text: t("local_col_mean") }),
    el("th", { text: "n" })]));
  for (const s of S.segments)
    seg.appendChild(el("tr", {}, [el("td", { text: s.segment }), el("td", { text: s.mean.toFixed(2) }),
      el("td", { text: String(s.n) })]));
  box.appendChild(seg);
  const colourBox = el("input", { type: "checkbox", checked: !!(ALIGN.layerState(S.id) || {}).displacement });
  colourBox.addEventListener("change", () => { ALIGN.setLayer(S.id, "displacement", colourBox.checked); onChange(); });
  box.appendChild(el("label", { class: "small" }, [colourBox, el("span", { text: " " + t("local_colour_displacement") })]));
  // The bands the colouring uses, with how many shared positions fall in each.
  const swatch = c => { const i = el("i", { class: "align-swatch" }); i.style.background = "#" + c.toString(16).padStart(6, "0"); return i; };
  const legend = el("div", { class: "local-legend small" });
  let low = 0;
  for (const b of S.bands) {
    const range = b.max === Infinity ? "≥ " + low + " Å" : (low ? low + "–" + b.max : "< " + b.max) + " Å";
    legend.appendChild(el("span", { class: "local-legend-item" }, [swatch(b.colour), el("span", { text: range + " (" + b.n + ")" })]));
    low = b.max;
  }
  legend.appendChild(el("span", { class: "local-legend-item" }, [swatch(ALIGN.DISPLACEMENT_UNSHARED),
    el("span", { text: t("local_band_unshared") })]));
  box.appendChild(legend);

  // Descriptive geometry
  if (S.geometry) {
    box.appendChild(el("h5", { text: t("local_geometry_title") }));
    const g = el("table", { class: "local-table small" });
    g.appendChild(el("tr", {}, [el("th", { text: t("local_col_metric") }), el("th", { text: t("local_col_base") }),
      el("th", { text: S.id })]));
    const fmt = r => r.value === null ? t("local_not_available") : r.value.toFixed(2) + (r.used === "fallback" ? " *" : "");
    S.geometry.base.forEach((b, i) => {
      const l = S.geometry.local[i];
      g.appendChild(el("tr", {}, [el("td", { text: b.positions.join("–") }), el("td", { text: fmt(b) }),
        el("td", { text: fmt(l) })]));
    });
    box.appendChild(g);
    box.appendChild(el("p", { class: "muted small", text: t("local_geometry_fallback") }));
  }

  // Exports
  const safe = String(S.fileName).replace(/[^A-Za-z0-9._-]+/g, "_").replace(/\.(pdb|ent|cif|mmcif|gz)+$/i, "");
  box.appendChild(el("div", { class: "align-row-actions" }, [
    el("button", { class: "btn small", text: t("local_download_csv"),
      onclick: () => download(safe + "_on_" + VIEW.basePdb() + "_mapping.csv", ALIGN.localCsv(S.id)) }),
    el("button", { class: "btn small", text: t("local_download_pdb"),
      onclick: () => {
        let text;
        try { text = ALIGN.localPdb(S.id); } catch (e) { fail(t("local_err_export", { detail: e.message })); return; }
        downloadBlob(safe + "_on_" + VIEW.basePdb() + ".pdb", new Blob([text], { type: "chemical/x-pdb" }));
      } })]));
  return box;
}
