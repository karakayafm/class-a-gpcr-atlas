// Site-aware 3D viewer. Small-molecule pockets and polymer interfaces use different
// terminology, different default representations and different camera framing.
import { t, siteClassLabel } from "../core/i18n.js";
import * as SCENE from "./scene.js";
import { el, clear } from "../components/dom.js";
import { residueNumberLabel } from "../views/names.js";
import { loadBundleMeta, bundleCifUrl, loadReceptorResidues, errorMessage, loadOverlay, base }
  from "../data/loader.js";
import * as LC from "./lifecycle.js";

let comp = null, meta = null, current = null, reps = {};
let ligandMode = "cartoon";
// White by default; the Scene palette switches it.
let viewerBackground = "white";
/* Every generic-numbered residue of the receptor chain, not only the ligand's contact shell.
   The coordinates always held the whole chain; what was missing was the table saying which
   residue carries which generic number, so a position outside the pocket could be named in the
   motif panel and then not clicked on here. Loaded on demand - a reader who stays in the pocket
   never fetches it - so an empty table means "not asked for yet" or "not available for this
   structure", and the panel says which. */
let residueTable = [];
/* Whether the contact-label layer is on. Tracked rather than inferred from the representation,
   because a selection can legitimately empty that layer - every contact residue picked - and an
   absent representation would then be read as "the reader turned them off". */
let contactLabelsOn = true;
/* Set while a second structure is superposed on this one, and null otherwise. The ordinary scene
   spends colour on meaning - element colours on the ligand, a tint on the contacting side chains,
   another on the motifs - and all of that is worth more than telling two structures apart, right up
   until there are two structures. Then it is worth less than that, and this takes over. */
let uniformColour = null;
/* Measurement. The reader picks atoms in the scene and the viewer reports what can be computed
   from however many they have picked: two give a distance, three an angle at the middle one, four
   a dihedral. Held here rather than in the panel because the picking happens in the scene and the
   atom indices only mean anything against the loaded structure. */
let measureMode = false;
/* Whether the contacting side chains are on screen, so switching measurement mode can redraw them
   in the other form without turning on a layer the reader had switched off. */
let contactsOn = true;
/* Whether the receptor cartoon is on screen, so redrawing the scene (a colour or stick-weight change)
   does not bring back a cartoon the reader switched off. */
let cartoonOn = true;
/* The distance text on the protein-ligand lines, kept apart from the lines themselves: on by default
   for a single structure, off in a superposition, where two sets of numbers in one pocket are most of
   what clutters it. One value per case, so switching one does not change the other. */
const distancesOn = { single: true, superposed: false };
/* Show only what the reader picked. The pocket layer is a good default and a poor place to work:
   twenty side chains, their labels and the interaction lines between them are most of what is on
   screen, and a reader who has chosen three residues is looking past all of it. */
let focusSelection = false;
let measureChanged = null;
const measureAtoms = [];
/* Measurements the reader has kept. The picking set above is the one being built; once it says
   something worth keeping it moves here and the picking starts again empty, so a second question
   - the distance across the pocket, say, beside the one just measured at the ligand - does not
   have to inherit the atoms of the first. */
const measureKept = [];
const MEASURE_MAX = 4;
const MEASURE_COLOUR = 0xff8a3d;
/* The positions a reader arrived with, carried over from the motif panel's query. Held apart from
   the manual selection on purpose: they are not something clicked here and must survive the two
   residue lists, so switching between the pocket and the whole receptor does not lose the reason
   the reader opened the structure. */
const queryResidues = new Set();
let queryPositions = [];
const selectedResidues = new Set();
const selectedMotifs = new Set();
const HELICES = ["TM1", "TM2", "TM3", "TM4", "TM5", "TM6", "TM7"];
const POLYMER = { extracellular_polymer_interface: 1, tethered_ligand_interface: 1 };
/* A protein or peptide ligand is drawn as a chain wherever it binds. The site class alone used to decide,
   so an antibody on the intracellular face (3VG9 Fab2838, 5JQH Nb60) fell to the small-molecule path,
   which selects hetero atoms only, and nothing was drawn. */
function polymerObs(o) {
  return !!(o && (POLYMER[o.binding_site_class] ||
    (o.ligand_selection && o.ligand_selection.selection_kind === "polymer_chain")));
}
/* Labels carry identity in their text colour on one shared near-black background. Tinting the
   background instead fails both ways: dark enough to read white text against it is
   indistinguishable from black, light enough to recognise and the text stops being legible.
   The align module paints an overlay's labels with the same value, so a label means the same
   thing whichever structure carries it. */
export const LABEL_BACKGROUND = "#111111";
const MOTIF_SPECS = {
  PIF_connector: { positions:["3x40","5x50","6x44"], expected:{
    "3x40":["I"], "5x50":["P"], "6x44":["F"] } },
  DRY_region: { positions:["3x49","3x50","3x51"], expected:{
    "3x49":["D","E"], "3x50":["R"], "3x51":["Y"] } },
  ionic_lock_pair: { positions:["3x50","6x30"], expected:{
    "3x50":["R"], "6x30":["D","E"] } },
  CWxP_W6x48_switch: { positions:["6x47","6x48","6x50"], expected:{
    "6x47":["C"], "6x48":["W"], "6x50":["P"] } },
  NPxxY_region: { positions:["7x49","7x50","7x51","7x52","7x53"], expected:{
    "7x49":["N"], "7x50":["P"], "7x53":["Y"] } },
  TM5_TM7_tyrosine_network: { positions:["5x58","7x53"], expected:{
    "5x58":["Y"], "7x53":["Y"] } }
};
const MOTIF_POSITIONS = {
  tm5_polar:["5x42","5x43","5x46","5x461"],
  aromatic_pocket:["6x48","6x51","6x52","7x42"],
  sodium_pocket_network:["2x50","3x39","7x45","7x46","7x49"]
};
function backgroundColor() { return viewerBackground === "white" ? "#ffffff" : "#0b0d10"; }
/* Light-background palette: W(dark, light) picks the shade for the current
   background. The light shades are the same hues, darkened until they read on white. */
const onWhite = () => viewerBackground === "white";
const W = (dark, light) => (onWhite() ? light : dark);
/* Ligand carbons and the ribbon on white: yellow ligand, slate ribbon (chosen from three candidates).
   Ligand colour is one of the atlas's structure colours. */
const LIGHT = { ligand: "#c9a227", cartoon: "#9fb0bf", opacity: 0.5 };
function cartoonColour() { return W("#646a73", LIGHT.cartoon); }
/* Only the front faces on white: the back faces of a translucent ribbon read as dark stripes there. */
function cartoonOpacity() { return W(CARTOON_OPACITY, LIGHT.opacity); }
export function currentBackground() { return viewerBackground; }
export function setBackground(mode) {
  viewerBackground = mode === "white" ? "white" : "black";
  const stage = LC.getStage();
  if (stage) stage.setParameters({ backgroundColor:backgroundColor() });
  /* The distance labels are legible against one background and not the other, so they follow the
     switch rather than waiting for the next redraw. Rebuilt rather than repainted: going back to
     white has to restore NGL's own per-interaction label colouring, and rebuilding restores it by
     construction instead of by naming a value we would be guessing at. Only rebuilt if the lines
     are on screen - if the reader turned them off, they stay off. */
  // Every interaction layer, not only the protein-ligand one: waters and ions or the helical layers
  // can be on alone, and their metal and hydrogen-bond colours depend on the background too.
  if (Object.keys(reps).some(k => k.startsWith("lines"))) addDisplayedInteractions();
  // The carbon overlay is background-dependent for the same reason and is rebuilt with it.
  if (reps.ligand) addDisplayedLigands();
  if (contactsOn) addContactSideChains();
  if (reps.cartoon) addRep("cartoon", "cartoon", { sele: receptorSelection(), color: cartoonColour(), opacity: cartoonOpacity(), side: W("double", "front") });
  measureDraw();
  restylePartners();
}

function sel(residues) {
  if (!residues || !residues.length) return "none";
  return residues.map(r => r[1] + ":" + r[0]).join(" or ");
}

function activeReceptorChain() {
  const o = obs();
  const chain = o && (o.contact_receptor_details || [])[0] && o.contact_receptor_details[0].auth_asym_id;
  // With no ligand to choose the copy, the one the G protein is bound to (9VPM, 9VPN), so the
  // transducer layer does not float beside a copy it never touched.
  const tx = transducerEntry() && transducerEntry().receptor_chain;
  const copies = (meta && meta.receptor_chains) || [];
  return chain || (tx && copies.includes(tx) ? tx : copies[0]) || "";
}

/* The receptor copies drawn: the active chain, and any other receptor copy the active observation
   touches. A ligand between two protomers (9M88 AF64394) would otherwise leave the second
   protomer's contact side chains floating beside a single cartoon. */
function shownReceptorChains() {
  const first = activeReceptorChain();
  const receptors = new Set((meta && meta.receptor_chains) || []);
  const out = first ? [first] : [];
  for (const d of (obs() && obs().contact_receptor_details) || [])
    if (receptors.has(d.auth_asym_id) && !out.includes(d.auth_asym_id)) out.push(d.auth_asym_id);
  return out;
}

/* The other receptor copies of the deposited assembly (a dimer's second protomer): the bundle's
   dimer_chains, and any receptor chain in it that the current ligand does not reach. Display only -
   contacts, residue lists and the pooled analyses stay on the copy the ligand is paired with. */
function dimerChains() {
  const shown = new Set(shownReceptorChains());
  return [...new Set([...((meta && meta.receptor_chains) || []), ...((meta && meta.dimer_chains) || [])])]
    .filter(c => !shown.has(c));
}
export function hasDimer() { return dimerChains().length > 0; }
export function dimerSummary() { return dimerChains().join(", "); }
export function dimerShown() { return !!reps.dimer; }

function receptorSelection() {
  const chains = shownReceptorChains();
  return chains.length ? chains.map(c => ":" + c).join(" or ") : "polymer";
}

function withoutHydrogen(selection) { return "(" + selection + ") and not hydrogen"; }

function ligandSelection(o) {
  if (!o || !o.ligand_selection) return "none";
  if (o.ligand_selection.selection_kind === "polymer_segment")
    return sel(o.ligand_selection.residues || []);
  // Contact residues are intentionally sparse.  Using them as the displayed
  // selection fragments peptide/protein ligands and makes their backbone look
  // missing.  The bundle already records the ligand chain paired with this
  // receptor instance, so polymer interfaces must display that complete chain.
  if (polymerObs(o) && (o.ligand_selection.chains || []).length)
    return o.ligand_selection.chains.map(chain => ":" + chain).join(" or ");
  // Ligand selections may contain symmetry-related copies from every protomer.
  // The contact list identifies the copy paired with the active receptor chain, so it is
  // preferred - but only where it agrees with the residues this observation declares. A
  // structure can hold two copies of one component in different sites (7CFN: INT-777 at R:403
  // orthosteric and R:401 lipid-facing), and there the contact list names both copies. Taking
  // it whole made the two observations resolve to the same atoms, so switching between them
  // changed nothing on screen.
  const declared = o.ligand_selection.residues || [];
  const contacts = o.contact_ligand_residues || [];
  const residueKey = r => r[0] + ":" + r[1];
  const declaredKeys = new Set(declared.map(residueKey));
  const narrowed = contacts.filter(r => declaredKeys.has(residueKey(r)));
  const residueSele = sel(narrowed.length ? narrowed : (declared.length ? declared : contacts));
  // Author residue numbers are not globally unique across ATOM and HETATM records.  Without
  // this guard, a ligand such as A:301 also selects receptor residue A:301 and creates a false
  // second ligand/contact focus. Polymer ligands take the complete-chain branch above.
  return residueSele === "none" ? residueSele : "(" + residueSele + ") and hetero";
}

function heavyAtomsWithContactHydrogens(residueSelection, ligandSele, cutoff=2.7) {
  if (!comp || !window.NGL) return withoutHydrogen(residueSelection);
  const ligandHeavy = [], chosen = [];
  try {
    comp.structure.eachAtom(a => {
      if (a.number === 7 || a.number === 8 || a.number === 16)
        ligandHeavy.push([a.x, a.y, a.z]);
    }, new window.NGL.Selection(withoutHydrogen(ligandSele)));
    const cutoff2 = cutoff * cutoff;
    comp.structure.eachAtom(a => {
      if (a.number !== 1) { chosen.push(a.index); return; }
      let donorHydrogen = false;
      try { a.eachBondedAtom(b => { if (b.number === 7 || b.number === 8 || b.number === 16) donorHydrogen = true; }); }
      catch (e) {}
      if (!donorHydrogen) return;
      for (const p of ligandHeavy) {
        const dx=a.x-p[0], dy=a.y-p[1], dz=a.z-p[2];
        if (dx*dx + dy*dy + dz*dz <= cutoff2) { chosen.push(a.index); break; }
      }
    }, new window.NGL.Selection(residueSelection));
  } catch (e) { return withoutHydrogen(residueSelection); }
  return chosen.length ? "@" + chosen.join(",") : withoutHydrogen(residueSelection);
}

function addCovalentHighlight(o) {
  if (!comp || !o || o.binding_site_class !== "covalent_core_site") return;
  const ligandAtoms = [], receptorAtoms = [];
  try {
    comp.structure.eachAtom(a => { if (a.number !== 1) ligandAtoms.push({ i:a.index, x:a.x, y:a.y, z:a.z }); },
      new window.NGL.Selection(withoutHydrogen(ligandSelection(o))));
    comp.structure.eachAtom(a => { if (a.number !== 1) receptorAtoms.push({ i:a.index, x:a.x, y:a.y, z:a.z }); },
      new window.NGL.Selection(withoutHydrogen(sel(o.contact_receptor_residues))));
  } catch (e) { return; }
  let best = null, best2 = Infinity;
  for (const a of ligandAtoms) for (const b of receptorAtoms) {
    const dx=a.x-b.x, dy=a.y-b.y, dz=a.z-b.z, d2=dx*dx+dy*dy+dz*dz;
    if (d2 < best2) { best2=d2; best=[a.i,b.i]; }
  }
  // A generous upper bound covers deposited covalent bonds while excluding ordinary contacts.
  if (!best || best2 > 2.2*2.2) return;
  addRep("covalent_atoms", "ball+stick", { sele:"@" + best.join(","),
    colorScheme:"element", scale:1.18, aspectRatio:2.2 });
  addRep("covalent_bond", "distance", { atomPair:[best], colorValue:0xf28c00,
    labelColor:W(0xffb14a, 0xb25f00), labelUnit:"angstrom", labelSize:0.9, labelFixedSize:true,
    useCylinder:false, linewidth:5 });
}

/* The ligand under discussion is the subject of the picture, so its carbon skeleton is the
   brightest thing in it - white against the dark receptor rather than NGL's default grey, which
   sits at about the same value as the cartoon behind it. Which colour that is has to follow the
   background: white carbons on the white background would be an invisible ligand. */
function ligandCarbonColour() { return viewerBackground === "black" ? "#ffffff" : LIGHT.ligand; }

/* An overlay on the carbons only, not a recolour of the ligand: N, O, S and the halogens keep
   their element colours, which is most of what makes a ligand readable as a chemical structure. */
function addSelectedCarbonHighlight(key, type, selection, params={}) {
  addRep(key + "_selected_carbon", type, Object.assign({
    sele:"(" + withoutHydrogen(selection) + ") and _C", color:ligandCarbonColour(), opacity:1
  }, params));
}

function addLigandRepresentation(o, key="ligand", selected=false) {
  if (!o || !o.ligand_selection) return;
  const lsel = ligandSelection(o);
  if (polymerObs(o)) {
    if (ligandMode === "licorice") {
      addRep(key, "licorice", { sele:withoutHydrogen(lsel),
        colorScheme:"element", opacity:0.96, radiusScale:1.08 });
      if (selected) addSelectedCarbonHighlight(key, "licorice", lsel, { radiusScale:1.1 });
    } else {
      addRep(key, "cartoon", { sele:lsel, color:"#eadb72", opacity:0.96 });
      // Keep the old hybrid view: the whole peptide is a cartoon, while only
      // ligand residues that contact the receptor remain atomically readable.
      const contacting = sel(o.contact_ligand_residues || []);
      if (contacting !== "none")
        addRep(key + "_stick", "licorice", { sele:withoutHydrogen(contacting),
          colorScheme:"element", opacity:0.96, radiusScale:1.08 });
      if (selected && contacting !== "none")
        addSelectedCarbonHighlight(key + "_stick", "licorice", contacting, { radiusScale:1.1 });
    }
  } else {
    addRep(key, "ball+stick", { sele:withoutHydrogen(lsel), colorScheme:"element" });
    if (selected) addSelectedCarbonHighlight(key, "ball+stick", lsel);
  }
}

function ligandObservations() {
  return (meta && meta.observations || []).filter(o => o.ligand_selection);
}
/* The ligands drawn: the current one, and the others whose receptor copy is on screen. A ligand on a
   copy the cartoon leaves out (5DSG pentaglyme on copy B while tiotropium is shown on A) floated
   beside the receptor with its contact side chains; it comes in with the copy (Receptor dimer). */
function ligandsOnScreen() {
  const active = obs();
  const chains = new Set([...shownReceptorChains(), ...(reps.dimer ? dimerChains() : [])]);
  return ligandObservations().filter(o => {
    if (o === active) return true;
    const own = (o.contact_receptor_details || []).map(d => d.auth_asym_id);
    const sel = ((o.ligand_selection || {}).residues || []).map(r => r[0]);
    return (own.length ? own : sel).some(c => chains.has(c));
  });
}

function dropByPrefix(prefix) {
  for (const key of Object.keys(reps)) if (key === prefix || key.startsWith(prefix + "_")) dropRep(key);
}

function addDisplayedLigands() {
  const active = obs();
  dropByPrefix("ligand_extra");
  const ligands = ligandsOnScreen();
  const ordered = ligands.slice().sort((a, b) =>
    (a === active ? -1 : 0) - (b === active ? -1 : 0));
  /* Applied to the active ligand however many there are. It used to be conditional on there being
     more than one, so the ordinary case - one ligand - was the one that never got it, and the
     carbons stayed grey exactly where nothing else was competing for attention. Where a structure
     does hold several, the others keep the default grey and the distinction the condition was
     there to make still holds. */
  ordered.forEach((o, i) => addLigandRepresentation(o,
    i ? "ligand_extra_" + i : "ligand", o === active));
}

export function hasCovalentBond() {
  const o = obs();
  return !!(o && o.binding_site_class === "covalent_core_site");
}

export function isPolymerLigand() {
  const o = obs();
  return polymerObs(o);
}

export async function open(host, pdb, observationId, onStatus) {
  const NGL = window.NGL;
  if (!NGL) { onStatus(t("err_webgl")); return null; }
  onStatus(t("loading_structure"));
  /* The previous base structure is let go at once, as close() does: until the new one has loaded there
     is no structure to superpose onto, and an add started in this window must be refused, not fitted
     to a component of the stage about to be replaced. */
  comp = null;
  /* Cleared before the new structure loads, not only in close(). Opening a second structure while
     the modal stays open - which changing the address does - left the previous structure's residue
     table in place, and every position in it keyed by an auth_seq_id that means something else
     here. It survived only because the chain letters usually differ and the chain filter emptied
     the list; where two structures share a chain letter it would have drawn one receptor's
     positions on another's coordinates. */
  residueTable = []; queryResidues.clear(); queryPositions = [];
  measureAtoms.length = 0; measureKept.length = 0; measureMode = false;
  focusSelection = false; uniformColour = null; foreignTables.clear();
  interactionLayers.ligand = false; interactionLayers.inter = false;
  interactionLayers.intra = false; interactionLayers.waterIon = false;
  ligandShown = true; cartoonOn = true; watersOn = true;
  distancesOn.single = true; distancesOn.superposed = false; lipidOverlay = null; transducerOverlay = null;
  partnerContacts.lipids = null; partnerContacts.transducer = null;
  partnerLabels.lipids = null; partnerLabels.transducer = null; partnerWanted.lipids = false;
  partnerWanted.transducer = false;
  // Which structures have their lipids in the lipid overlay rather than the bundle. Fetched once;
  // a build without the overlay answers null, and the bundle's own lipids still work.
  if (lipidIndex === undefined) {
    try { lipidIndex = await loadOverlay("lipids_index.json"); } catch (e) { lipidIndex = null; }
  }
  if (transducerIndex === undefined) {
    try { transducerIndex = await loadOverlay("transducer_index.json"); } catch (e) { transducerIndex = null; }
  }
  try { meta = await loadBundleMeta(pdb); }
  catch (e) { onStatus(errorMessage(e)); return null; }
  let stage;
  try { stage = LC.createStage(NGL, host, { backgroundColor: backgroundColor(), quality: "high" }); }
  catch (e) { onStatus(t("err_webgl")); return null; }
  // the host is visible by the time we get here; resize after creation and after load
  LC.resizeStageIfVisible();
  try {
    comp = await stage.loadFile(bundleCifUrl(pdb), { ext: "cif" });
  } catch (e) { onStatus(t("err_bundle")); LC.destroyStage(); return null; }
  // NGL appends the component name to its atom hover tooltip.  The transport
  // filename "viewer.cif" is an implementation detail; use the meaningful PDB id.
  try { comp.setName(meta.pdb_id); comp.structure.name = meta.pdb_id; } catch (e) {}
  // A WebGL canvas is opaque to assistive technology: without a name it is announced as nothing
  // at all. Name it after the structure it is showing, and re-name it whenever that changes.
  labelCanvas(host, pdb);
  try { stage.signals.clicked.add(onScenePick); } catch (e) {}
  LC.resizeStageIfVisible();
  // Open on the ligand the structure is about, not a lone ion listed beside it (21LT, 7F53, 4EIY
  // listed calcium or sodium first and opened on it).
  const drawn = meta.observations.filter(o => o.ligand_selection);
  const loneIon = o => ION_COMPONENTS.has(String(o.ligand_entity_id || "").split(":")[3]);
  current = observationId ||
    (drawn.find(o => !loneIon(o)) || drawn[0] || meta.observations[0] || {}).observation_id;
  applyDefaults();
  onStatus("");
  return meta;
}

function labelCanvas(host, pdb) {
  const cv = host && host.querySelector("canvas");
  if (!cv) return;
  cv.setAttribute("role", "img");
  cv.setAttribute("aria-label", t("viewer_canvas_label").replace("{pdb}", pdb || ""));
}

export function close() { LC.destroyStage(); comp = null; meta = null; current = null; reps = {};
  residueTable = []; queryResidues.clear(); queryPositions = []; uniformColour = null;
  foreignTables.clear(); measureShapeComp = null;
  measureAtoms.length = 0; measureKept.length = 0; measureMode = false; measureChanged = null;
  selectedResidues.clear(); selectedMotifs.clear(); }

/* Resolved through the residue table, so a position the structure does not resolve simply does not
   appear rather than being drawn at the wrong atom. Returns how many of the asked-for positions
   this structure actually has, which is what the panel reports. */
export function setQueryPositions(positions) {
  queryPositions = Array.isArray(positions) ? positions.filter(Boolean) : [];
  queryResidues.clear();
  const chain = activeReceptorChain();
  const want = new Set(queryPositions);
  for (const r of residueTable) {
    if (chain && r.c !== chain) continue;
    if (want.has(r.p)) queryResidues.add(residueKey(r.c, r.n));
  }
  redrawSelections();
  repaintOverlays();                     // each superposed structure marks its own residues there
  releaseFocusIfEmpty();
  return queryResidues.size;
}
export function queryPositionList() { return queryPositions.slice(); }
export function hasQueryMarks() { return queryResidues.size > 0; }
export function isQueryPosition(position) { return queryPositions.indexOf(position) >= 0; }
/* The marks alone, so a reader who came with a query lands looking at it rather than at whatever
   the default framing chose. Falls back to the receptor when nothing resolved. */
export function frameQuery() {
  if (!comp) return false;
  if (!queryResidues.size) return false;
  frame(Array.from(queryResidues).join(" or "));
  return true;
}

/* --------------------------------------------------------------- measurement */
/* Plain geometry on the coordinates as deposited, in the units the field reads them in: angstroms
   for a distance, degrees for an angle and for a torsion. Nothing here is rounded before display. */
function measureDistance(a, b) {
  return Math.hypot(a.x - b.x, a.y - b.y, a.z - b.z);
}
function subtract(a, b) { return { x:a.x - b.x, y:a.y - b.y, z:a.z - b.z }; }
function dot(a, b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
function cross(a, b) {
  return { x:a.y * b.z - a.z * b.y, y:a.z * b.x - a.x * b.z, z:a.x * b.y - a.y * b.x };
}
function norm(a) { return Math.hypot(a.x, a.y, a.z); }
function measureAngle(a, b, c) {
  const u = subtract(a, b), v = subtract(c, b);
  const denom = norm(u) * norm(v);
  if (!denom) return null;
  return Math.acos(Math.min(1, Math.max(-1, dot(u, v) / denom))) * 180 / Math.PI;
}
/* Signed, by the IUPAC convention: the angle between the plane through the first three atoms and
   the plane through the last three, positive clockwise looking along b to c.
   The leading minus is the convention, not a correction factor. Without it this returns the
   mirror image of the IUPAC angle, which is not a harmless offset: a side chain in the rotamer
   the literature calls gauche-minus reads as gauche-plus, and an isoleucine chi1 near -60 - the
   commonest rotamer there is - is reported as +60, which is one of the rarest. Checked against a
   constructed case whose answer is +90 by geometry. */
function measureDihedral(a, b, c, d) {
  const b1 = subtract(b, a), b2 = subtract(c, b), b3 = subtract(d, c);
  const n1 = cross(b1, b2), n2 = cross(b2, b3), m = cross(n1, b2);
  const l = norm(b2);
  if (!l || !norm(n1) || !norm(n2)) return null;
  return -Math.atan2(dot(m, n2) / l, dot(n1, n2)) * 180 / Math.PI;
}

/* Numbering tables for the superposed structures, keyed by the name their NGL structure carries.
   Registered by the align module rather than imported from it, because this module knows nothing
   about superposition and importing it back would close a cycle. Without these, an atom picked in
   an overlay was named from the base structure's table - which is a different receptor with
   different residue numbers - so it fell through to the deposited name and the readout said
   PHE275 where every other part of the atlas says 6x52. */
const foreignTables = new Map();
export function registerStructureTable(name, rows) {
  foreignTables.set(String(name || "").toUpperCase(), Array.isArray(rows) ? rows : []);
}
export function forgetStructureTables() { foreignTables.clear(); }

function structureNameOf(atom) {
  return String((atom && atom.structure && atom.structure.name) || (meta && meta.pdb_id) || "")
    .toUpperCase();
}
/* The base structure's own table is the lazy one loaded for the whole-receptor list; a foreign
   structure falls back to nothing rather than to the base table, because naming an overlay's
   residue from the base receptor's numbering is worse than not naming it. */
function tableFor(name) {
  if (meta && name === String(meta.pdb_id).toUpperCase()) return residueTable;
  return foreignTables.get(name) || [];
}

/* What to call the atom in the readout: the generic position where the structure has one, because
   that is the name the rest of the atlas uses, and the deposited residue otherwise. */
function measureAtomLabel(atom) {
  const struct = structureNameOf(atom);
  const chain = atom.chainname, seq = String(atom.resno);
  const row = tableFor(struct).find(r => r.c === chain && r.n === seq);
  /* A residue without a generic position - a ligand, mostly - is named by its component code and
     residue number. Written together they read as one code ("43I401" for 43I, residue 401). */
  const residue = row ? row.a + row.p : (atom.resname || "") + " #" + seq;
  return { residue, atomName: atom.atomname || "", chain, seq, struct };
}

/* Licorice draws bonds and no atom centres, so in measurement mode there is often nothing to aim
   at: at some angles an atom is simply not clickable and the reader has to rotate until it is.
   Ball-and-stick puts a sphere on every atom. Modest spheres - a target to hit, not a change of
   representation the reader has to look past. */
function contactRepType() { return measureMode ? "ball+stick" : "licorice"; }
function contactRepParams(residues) {
  const base = { sele:withoutHydrogen(sel(residues)), colorScheme:"element", colorValue:W(0x8ab8e8, 0x3d7cc0) };
  return measureMode ? Object.assign({ aspectRatio:1.9, scale:0.30 }, base) : base;
}
/* Every contacting side chain the current observations name, in whichever form the mode calls for.
   One place, so the two ways it used to be drawn cannot drift apart. */
function addContactSideChains() {
  dropByPrefix("contacts"); dropByPrefix("iface");
  if (focusSelection) return;
  ligandsOnScreen().forEach((o, i) =>
    addRep((polymerObs(o) ? "iface_" : "contacts_") + i,
      contactRepType(), contactRepParams(o.contact_receptor_residues)));
}

/* Measurement geometry is drawn in world coordinates on a shape of its own, not as representations
   of the structure the atoms came from.
 *
 * NGL's distance, angle and dihedral representations take atom *indices*, and an index only means
 * anything against one structure. That was fine while there was one structure. With a second
 * superposed on it, a measurement that spans the two has no single structure to be a representation
 * of, and asking the base component to draw an overlay's index silently drew a different atom -
 * the number in the panel was right and the marker on screen was somewhere else.
 *
 * A shape takes positions, and the overlay's coordinates have already been moved into this frame by
 * the superposition, so both cases are the same operation. What is given up is NGL's dashed arc on
 * angles; what is bought is that the picture agrees with the number. */
const MEASURE_RGB = [1, 0.541, 0.239];   // MEASURE_COLOUR as a shape colour
let measureShapeComp = null;

function measureDrop() {
  dropByPrefix("measure");
  const stage = LC.getStage();
  if (measureShapeComp && stage) { try { stage.removeComponent(measureShapeComp); } catch (e) {} }
  measureShapeComp = null;
}

function measureValueText(atoms) {
  const r = resultFor(atoms);
  if (!r || r.value == null || !isFinite(r.value)) return null;
  /* The scene label goes through NGL's text atlas, which carries printable ASCII, the degree sign
     and U+212B ANGSTROM SIGN - not U+00C5, the letter Å everything else here uses. The two look
     the same and only one has a glyph; the other was drawn as a replacement character. */
  return r.unit === "angstrom" ? r.value.toFixed(2) + " \u212B" : r.value.toFixed(1) + "°";
}

function measureDraw() {
  measureDrop();
  const NGL = window.NGL, stage = LC.getStage();
  if (!NGL || !stage) return;
  const sets = measureKept.map(atoms => ({ atoms, marked:false }));
  if (measureAtoms.length) sets.push({ atoms:measureAtoms, marked:true });
  if (!sets.length) return;
  const shape = new NGL.Shape("measurement");
  let drew = false;
  for (const { atoms, marked } of sets) {
    const p = atoms.map(a => [a.x, a.y, a.z]);
    /* Only the set being built gets spheres: those are the atoms a click will take back, and a kept
       set is a result rather than a selection. */
    if (marked) for (const q of p) { shape.addSphere(q, MEASURE_RGB, 0.34); drew = true; }
    for (let i = 0; i + 1 < p.length; i++) {
      shape.addCylinder(p[i], p[i+1], MEASURE_RGB, 0.09);
      drew = true;
    }
    const text = measureValueText(atoms);
    if (text) {
      // At the vertex for an angle, at the midpoint for a distance: in both cases the point the
      // reader is looking at while they read the number.
      const at = p.length === 2
        ? [(p[0][0]+p[1][0])/2, (p[0][1]+p[1][1])/2, (p[0][2]+p[1][2])/2]
        : p[1];
      shape.addText(at, onWhite() ? [0.12, 0.13, 0.15] : [1, 1, 1], 2.2, text);
      drew = true;
    }
  }
  if (!drew) return;
  try {
    measureShapeComp = stage.addComponentFromObject(shape);
    measureShapeComp.addRepresentation("buffer");
  } catch (e) { measureShapeComp = null; }
}

/* The one answer the current picks support. Reported as a kind and a number so the panel decides
   how to word it and nothing here has to know the interface language. */
function resultFor(p) {
  if (p.length === 2) return { kind:"distance", value:measureDistance(p[0], p[1]), unit:"angstrom" };
  if (p.length === 3) return { kind:"angle", value:measureAngle(p[0], p[1], p[2]), unit:"degree" };
  if (p.length === 4)
    return { kind:"dihedral", value:measureDihedral(p[0], p[1], p[2], p[3]), unit:"degree" };
  return null;
}
export function measureResult() { return resultFor(measureAtoms); }
export function measureKeptList() {
  return measureKept.map((set, i) => Object.assign({ id:i, atoms:set.map(a => Object.assign({}, a)) },
    resultFor(set)));
}
/* Banks the set being built, if it says anything, and starts an empty one. */
export function measureKeep() {
  if (!resultFor(measureAtoms)) return false;
  measureKept.push(measureAtoms.slice());
  measureAtoms.length = 0;
  measureDraw();
  if (measureChanged) measureChanged();
  return true;
}
export function measureRemoveKept(i) {
  if (i < 0 || i >= measureKept.length) return;
  measureKept.splice(i, 1);
  measureDraw();
  if (measureChanged) measureChanged();
}
export function measureList() { return measureAtoms.map(a => Object.assign({}, a)); }
export function isMeasuring() { return measureMode; }
export function measureFull() { return measureAtoms.length >= MEASURE_MAX; }

export function measureClear() {
  measureAtoms.length = 0;
  measureKept.length = 0;
  measureDraw();
  if (measureChanged) measureChanged();
}
export function measureUndo() {
  measureAtoms.pop();
  measureDraw();
  if (measureChanged) measureChanged();
}
export function isFocusSelection() { return focusSelection; }
export function hasSelection() {
  return selectedResidues.size > 0 || selectedMotifs.size > 0 || queryResidues.size > 0;
}
export function setFocusSelection(on) {
  focusSelection = !!on && hasSelection();
  if (contactsOn) addContactSideChains();
  addContactLabels(claimedResidues());
  addDisplayedInteractions();
  // The superposed structures drop their own contact layers with this one; without the repaint
  // "only the selection" emptied the base structure's pocket and left every overlay's in place.
  repaintOverlays();
  if (focusSelection) frameSelection();
  return focusSelection;
}
/* The camera follows, because "only the selection" and "still framed on the pocket you just
   emptied" is not what the words promise. */
function frameSelection() {
  const keys = Array.from(claimedResidues());
  if (keys.length) frame(keys.join(" or "));
}
/* A focus with nothing to focus on is a blank pocket and a reader wondering what broke, so
   emptying the selection releases it. */
function releaseFocusIfEmpty() {
  if (focusSelection && !hasSelection()) setFocusSelection(false);
}

export function setMeasureMode(on, onChange) {
  const was = measureMode;
  measureMode = !!on;
  measureChanged = onChange || measureChanged;
  if (was !== measureMode && contactsOn) addContactSideChains();
  // The ligand too, so every ball-and-stick on screen is at the measurement weight together.
  if (was !== measureMode && ligandShown) addDisplayedLigands();
  if (was !== measureMode) restylePartners();
  // Leaving measurement mode drops the set being built, never the kept measurements: they stay on
  // screen and in the list until cleared. A new structure clears them.
  if (!measureMode) { measureAtoms.length = 0; measureDraw(); }
  if (measureChanged) measureChanged();
  return measureMode;
}

/* Attached once per stage. The guard is here rather than on the binding so that turning the mode
   off and on again does not accumulate handlers on a stage that outlives both. */
/* A click on a stick lands on a bond at least as often as on an atom - on thin licorice, such as a
   lipid tail, almost always - and a bond pick carries no atom. Those clicks used to be dropped
   without a word. NGL knows which end of the bond is nearer the mouse, and that is the atom meant. */
function pickedAtom(pick) {
  if (pick.atom) return pick.atom;
  try { return pick.type === "bond" ? pick.closestBondAtom || null : null; } catch (e) { return null; }
}
function onScenePick(pick) {
  if (!measureMode || !pick) return;
  const found = pickedAtom(pick);
  if (!found) return;
  // A bond proxy's atoms are reused as the proxy moves; the measurement keeps coordinates, but the
  // atom handed on must stay the one picked.
  const atom = found.structure.getAtomProxy(found.index);
  /* Clicking a picked atom takes it back, the way clicking a selected residue does in the lists.
     Without this a second click on the same atom added a duplicate, and a duplicate can never
     produce an answer - two coincident points have no angle - so the reader was left with a
     measurement that silently could not resolve. */
  /* Keyed by structure as well as index: an index is only unique within one structure, so with an
     overlay on screen clicking an atom in one could take back an atom in the other. */
  const struct = structureNameOf(atom);
  const already = measureAtoms.findIndex(a => a.index === atom.index && a.struct === struct);
  if (already >= 0) {
    measureAtoms.splice(already, 1);
    measureDraw();
    if (measureChanged) measureChanged();
    return;
  }
  if (measureAtoms.length >= MEASURE_MAX) return;
  const info = measureAtomLabel(atom);
  measureAtoms.push({ index:atom.index, struct, x:atom.x, y:atom.y, z:atom.z,
    residue:info.residue, atomName:info.atomName, chain:info.chain, seq:info.seq });
  measureDraw();
  if (measureChanged) measureChanged();
}

/* ------------------------------------------------- the receptor beyond the pocket */
export function setResidueTable(rows) { residueTable = Array.isArray(rows) ? rows : []; }
export function hasResidueTable() { return residueTable.length > 0; }

/* ------------------------------------------------- what superposition needs from here
   The align module fits a second structure onto this one over the generic positions they share, so
   it needs the loaded component, which chain of it is the receptor, and the numbering table. The
   table is lazy - a reader who never leaves the pocket never fetches it - so this loads it on
   demand rather than reporting an empty receptor for a structure that has one. */
export function baseComponent() { return comp; }
/* Which surfaces the base structure is actually showing. The panel used to keep this in a local
   that was rebuilt - and reset to false - every time the reader switched structures, so a surface
   left on came back with its button reading off. Reading it from the representations that exist
   means the button cannot disagree with the scene. */
export function surfaceState() {
  return { surfaceReceptor: !!reps.surface_receptor, surfaceLigand: !!reps.surface_ligand };
}
/* What the diagram module needs from the structure this module loaded: the component to read
   coordinates from, its metadata, and which observation is on screen - a structure with two ligands
   should diagram the one the reader is looking at, not the first one in the file. */
export function diagramSpec() {
  return comp && meta ? { comp, meta, observation: current,
                          name: meta.receptor_name || meta.receptor_entry_name || "" } : null;
}
/* Deliberately not applyDefaults: that clears the selection, resets the ligand display and reframes
   the camera, and none of those should happen because a second structure arrived. This rebuilds the
   structural layers only - addRep replaces by key - and leaves everything the reader had set. */
export function setUniformColour(hex) {
  const next = hex || null;
  if (next === uniformColour) return;
  uniformColour = next;
  // Back to a single structure: whatever the scene menu hid comes back, as it was before.
  if (!next && comp) { try { comp.setVisibility(true); } catch (e) {} }
  repaintCoat();
}
/* The base structure's visibility in a superposition scene - the scene menu's row switch. Only the
   component is hidden; its fit, the overlays' RMSD and displacements, and every export are unchanged. */
export function setVisible(on) { if (comp) { try { comp.setVisibility(!!on); } catch (e) {} } }
export function isVisible() { return comp ? comp.visible !== false : true; }
/* Redraw every structure in the scene after the colour mode or the stick weight changes. */
export function repaintScene() { repaintCoat(); if (overlayRepaint) overlayRepaint(); }
function repaintCoat() {
  if (!comp || !meta) return;
  if (cartoonOn) addRep("cartoon", "cartoon", { sele: receptorSelection(), color: cartoonColour(), opacity: cartoonOpacity(), side: W("double", "front") });
  else dropRep("cartoon");
  const o = obs();
  if (o && o.ligand_selection) {
    // A ligand the reader hid stays hidden when the coat changes - superposing a structure or
    // choosing a colour is not a request to see it again.
    if (ligandShown) { addDisplayedLigands(); addCovalentHighlight(o); }
    if (contactsOn) addContactSideChains();
    addDisplayedInteractions();
  }
  if (partnerWanted.lipids) {
    const s = lipidSelection(), ls = lipidStyle();
    if (s) addRep("lipids", ls.type, Object.assign({ sele: s }, ls.params));
  }
  if (watersOn) addWaters();
  redrawSelections();
}
export function uniformColourValue() { return uniformColour; }
export function basePdb() { return meta ? meta.pdb_id : ""; }
export function receptorChain() { return activeReceptorChain(); }
export async function ensureBaseResidueRows() {
  if (residueTable.length || !meta) return residueTable.slice();
  try {
    const payload = await loadReceptorResidues(meta.pdb_id);
    setResidueTable((payload && payload.residues) || []);
  } catch (e) { /* a structure without a numbering table simply cannot be aligned on */ }
  return residueTable.slice();
}

/* Grouped for the panel: one list per helix, in position order, for the chain on screen. H8 and
   the resolved loop residues are kept in a group of their own rather than dropped - they are as
   real as the helical ones, they just are not one of the seven columns the panel draws. */
/* The seven the panel draws, so a caller can tell which of them a structure has nothing for. */
export function helixOrder() { return HELICES.slice(); }

/* The same grouping for a structure that is not the one this module loaded - a superposed overlay.
   Kept here rather than duplicated in the align module so the two lists are built by one piece of
   code and cannot drift; what differs between them is only which rows and which contacts go in. */
export function segmentRows(rows, chain, contactKeys) {
  const contacts = contactKeys instanceof Set ? contactKeys : new Set(contactKeys || []);
  const groups = new Map();
  for (const r of (rows || [])) {
    if (chain && r.c !== chain) continue;
    const key = HELICES.indexOf(r.s) >= 0 ? r.s : "other";
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(Object.assign({ contact:contacts.has(residueKey(r.c, r.n)), query:false }, r));
  }
  const out = HELICES.filter(h => groups.has(h)).map(h => ({ segment:h, helix:true,
    residues:groups.get(h) }));
  if (groups.has("other")) out.push({ segment:"other", helix:false, residues:groups.get("other") });
  return out;
}

export function receptorSegments() {
  const chain = activeReceptorChain();
  const rows = residueTable.filter(r => !chain || r.c === chain);
  /* Which of these the ligand is already in contact with. Marked rather than listed separately:
     the pocket list and this one then describe the same residues the same way, and a reader can
     see at a glance which of the positions they are browsing the pocket panel would have shown. */
  const contacts = new Set();
  const o = obs();
  for (const r of (o && o.contact_receptor_details) || [])
    contacts.add(residueKey(r.auth_asym_id, r.auth_seq_id));
  for (const [c, seq] of (o && o.contact_receptor_residues) || [])
    contacts.add(residueKey(c, seq));
  const groups = new Map();
  for (const r of rows) {
    const key = HELICES.indexOf(r.s) >= 0 ? r.s : "other";
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(Object.assign({ contact:contacts.has(residueKey(r.c, r.n)),
      query:queryResidues.has(residueKey(r.c, r.n)) }, r));
  }
  const out = HELICES.filter(h => groups.has(h)).map(h => ({ segment:h, helix:true,
    residues:groups.get(h) }));
  if (groups.has("other")) out.push({ segment:"other", helix:false, residues:groups.get("other") });
  return out;
}

/* The whole bundle rather than the pocket. Used when a reader opens a structure to look at a
   position the ligand never touches: framing the pocket would put it off screen.

   Framed on the receptor's own residues, not on its chain. A crystallisation construct puts the
   fusion partner on the same auth chain - 6E59 carries the receptor at 28-320 and a BRIL domain
   at 1001-1196 - so framing the chain fits a bounding sphere around both, leaves the receptor at
   a third of the viewport and shrinks the residue labels to a few pixels. The generic-numbered
   residues are exactly the receptor, which is what the reader asked to see. */
export function frameReceptor() {
  if (!comp) return;
  frame(receptorFrameSelection());
}

function receptorFrameSelection() {
  const chain = activeReceptorChain();
  const numbers = residueTable.filter(r => !chain || r.c === chain)
    .map(r => parseInt(r.n, 10)).filter(n => Number.isFinite(n)).sort((a, b) => a - b);
  if (!numbers.length) return receptorSelection();
  // Collapsed into runs so the selection stays short. A structure resolved in many fragments
  // falls back to its span rather than emitting a selection string of unbounded length.
  const runs = [];
  for (const n of numbers) {
    const last = runs[runs.length - 1];
    if (last && n <= last[1] + 1) last[1] = Math.max(last[1], n);
    else runs.push([n, n]);
  }
  const suffix = chain ? ":" + chain : "";
  if (runs.length > 24) return numbers[0] + "-" + numbers[numbers.length - 1] + suffix;
  return runs.map(([a, b]) => (a === b ? a : a + "-" + b) + suffix).join(" or ");
}
export function meta_() { return meta; }
export function currentObservation() { return current; }
export function setObservation(id) { if (!comp) { current = id; return; } current = id; applyDefaults(); }

function obs() { return (meta && meta.observations || []).find(o => o.observation_id === current) || null; }

// A late event - a toggle fired while the modal is closing, or a stray change handler - must
// not throw against a torn-down component. Every representation helper is a no-op once the
// stage is gone.
/* Layers that keep their own colour while the structure is painted uniform. Two kinds: the ones
   that answer a different question from "which structure is this" - what the reader picked, what
   they measured, what they arrived asking about - and the text, which has to stay legible against
   whatever colour the structure took. Losing those to the uniform coat would make superposition a
   mode in which selection stops giving feedback. */
function keepsOwnColour(key, type) {
  // Selected residues are part of the receptor, so under a coat they wear its colour, as the
  // superposed structures' selected residues already do; their labels and the motif picks do not.
  // Interaction lines are not atoms: they keep their interaction-type colours under any coat, as the
  // superposed structures' lines always have.
  return type === "label" || type === "contact" || key.startsWith("measure") ||
    (key.startsWith("picked_") && key !== "picked_residues") || key.startsWith("query_") ||
    key === "lipids" || key === "waters" ||
    key.endsWith("_labels");
}

/* The contact labels are the exception to the exception. They are excluded from the uniform coat
   above because a label painted the structure's colour on a dark background is a label, whereas a
   label whose *background* is painted that colour stops being readable. But leaving them white made
   the identity vanish exactly where it matters most: with a second structure superposed, two labels
   land on the same position - V3x33 from one receptor and I3x33 from the other - and two white tags
   do not say which is which. So the glyphs take the colour and the background stays black. */
function labelColour(fallback) { return uniformColour || fallback; }

/* Representations that draw atoms, where "uniform" is applied as element colouring with the
   structure's colour standing in for carbon. A cartoon has no atoms to distinguish and takes the
   colour flat. */
const ATOMISTIC = { licorice:1, "ball+stick":1, spacefill:1, hyperball:1, line:1, point:1 };

/* The uniform coat, as representation parameters. Carbon carries the structure's identity and the
   heteroatoms keep theirs: nitrogen blue, oxygen red, sulfur yellow. Which is the compromise the
   scene actually needs - the colour still says which structure a ligand belongs to, because carbon
   is most of every ligand, while the atoms that decide what a contact *is* stay readable. */
function uniformParams(type, coat) {
  // The superposition scene's colour mode decides (scene.js): the structure's colour on every atom,
  // or on carbon with the heteroatoms in their element colours.
  const p = SCENE.colourParams(type, coat);
  return ATOMISTIC[type] ? p : { color: coat, colorScheme: undefined };
}


function addRep(key, type, params) {
  if (!comp) return null;
  if (reps[key]) { try { comp.removeRepresentation(reps[key]); } catch (e) {} }
  let p = params;
  /* While something is superposed on this structure, every structural layer of it is one colour,
     so the eye separates the two structures before it reads anything else. `color` overrides
     whatever the layer would have chosen - element colouring on the ligand, the contact tint on the
     side chains - so both are removed rather than left to fight it. */
  if (uniformColour && !keepsOwnColour(key, type)) {
    p = Object.assign({}, params);
    /* Both are dropped before the coat goes on. `color` is what the layer chose for itself - the
       white carbon overlay on the active ligand, the grey cartoon - and NGL lets it override
       colorScheme, so leaving it in place kept that ligand white on a structure painted green. */
    delete p.color; delete p.colorScheme; delete p.colorValue;
    Object.assign(p, uniformParams(type, uniformColour));
    if (p.colorScheme === undefined) delete p.colorScheme;
    // And at the scene's stick weight: thinner than a single structure (scene.js).
    p = SCENE.weighted(type, p, measureMode);
  } else {
    // A structure on its own is thinned less, and its cartoon not at all (scene.js).
    p = SCENE.weighted(type, params, measureMode, false);
  }
  try { reps[key] = comp.addRepresentation(type, p); } catch (e) { return null; }
  return reps[key];
}
function dropRep(key) {
  if (reps[key] && comp) { try { comp.removeRepresentation(reps[key]); } catch (e) {} }
  delete reps[key];
}

export function applyDefaults() {
  if (!comp || !meta) return;
  for (const k of Object.keys(reps)) dropRep(k);
  // The lipid and transducer layers live partly outside this component; a reset puts the panel's
  // buttons back to off, so what they drew goes too rather than staying on under an "off" button.
  for (const kind of ["lipids", "transducer"]) { partnerWanted[kind] = false; dropPartnerContacts(kind); }
  if (lipidOverlay) lipidOverlay.setVisibility(false);
  if (transducerOverlay) transducerOverlay.setVisibility(false);
  const rc = receptorSelection();
  ligandMode = "cartoon";
  // What is redrawn below is what the layer menu must read back: the cartoon and the ligand are on.
  cartoonOn = true; ligandShown = true; watersOn = true;
  selectedResidues.clear(); selectedMotifs.clear();
  addRep("cartoon", "cartoon", { sele: rc, color: cartoonColour(), opacity: cartoonOpacity(), side: W("double", "front") });
  const o = obs();
  if (o && o.ligand_selection) {
    const all = ligandObservations();
    addDisplayedLigands();
    addContactSideChains();
    addDisplayedInteractions();
    addCovalentHighlight(o);
    addWaters();
    contactsOn = true;
    contactLabelsOn = true;
    addContactLabels();
    /* Framed on the observation being shown, not on every ligand drawn: in a structure with an
       orthosteric and an allosteric ligand (8FX5) the two sites together pulled the camera back to
       hold both, and the pocket the reader opened was small in the middle of the canvas. */
    framePocket(ligandSelection(o), ligandSelection(o) + " or " + sel(o.contact_receptor_residues));
    orientUpright(ligandSelection(o));
  } else {
    comp.autoView(400);
  }
}

/* Framing alone kept the deposited coordinate frame, so the pocket opened at whatever angle the
   depositors' axes gave - often from below, through the intracellular half. The receptor is turned
   so the extracellular side is up and the transducer side down, and looked at from the side where
   the fewest receptor atoms stand between the camera and the ligand. The membrane normal comes
   from the seven helices' directions, which the generic numbers sign: an odd helix runs from the
   extracellular side inwards as its numbers rise, an even one outwards. Without a numbering table
   the view is left as framed. */
const UPRIGHT_SIDES = 12;                // candidate viewing directions around the membrane normal
const UPRIGHT_CORRIDOR = 4;              // Å: atoms this close to the line of sight count as in the way
const UPRIGHT_DEPTH = 30;                // Å: how far out from the ligand that line is followed
async function orientUpright(ligandSele) {
  const owner = comp, stage = LC.getStage();
  if (!owner || !stage || !window.NGL) return;
  await ensureBaseResidueRows();
  if (comp !== owner) return;
  try {
    const chain = activeReceptorChain();
    const positions = new Map();
    for (const r of residueTable) {
      if (chain && r.c !== chain) continue;
      const m = String(r.p || "").match(/^([1-7])(?:\.\d+)?x(\d+)$/);
      if (m) positions.set(r.c + ":" + parseInt(r.n, 10), { helix: +m[1], index: +m[2] });
    }
    const helices = {}, centre = [0, 0, 0];
    let nCa = 0;
    owner.structure.eachAtom(a => {
      const pos = positions.get(a.chainname + ":" + a.resno);
      if (!pos) return;
      (helices[pos.helix] = helices[pos.helix] || []).push({ index: pos.index, p: [a.x, a.y, a.z] });
      centre[0] += a.x; centre[1] += a.y; centre[2] += a.z; nCa++;
    }, new window.NGL.Selection(".CA"));
    const normal = [0, 0, 0];
    let used = 0;
    for (const [helix, rows] of Object.entries(helices)) {
      if (rows.length < 8) continue;
      rows.sort((x, y) => x.index - y.index);
      const third = Math.floor(rows.length / 3);
      const mean = list => [0, 1, 2].map(k => list.reduce((s, r) => s + r.p[k], 0) / list.length);
      const first = mean(rows.slice(0, third)), last = mean(rows.slice(-third));
      const d = [0, 1, 2].map(k => last[k] - first[k]);
      const len = Math.hypot(...d), sign = Number(helix) % 2 ? 1 : -1;
      if (!len) continue;
      for (let k = 0; k < 3; k++) normal[k] += sign * d[k] / len;
      used++;
    }
    if (used < 3) return;
    const unit = v => { const l = Math.hypot(...v); return v.map(x => x / l); };
    const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
    const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
    const down = unit(normal);                                   // towards the intracellular side
    for (let k = 0; k < 3; k++) centre[k] /= nCa;
    const lc = owner.getCenter(ligandSele), lig = [lc.x, lc.y, lc.z];
    const helper = Math.abs(down[0]) < 0.9 ? [1, 0, 0] : [0, 1, 0];
    const e1 = unit(cross(down, helper)), e2 = cross(down, e1);
    const outward = [0, 1, 2].map(k => lig[k] - centre[k]);
    const atoms = [];
    owner.structure.eachAtom(a => { atoms.push([a.x - lig[0], a.y - lig[1], a.z - lig[2]]); },
      new window.NGL.Selection("(" + receptorSelection() + ") and not hydrogen and not (" + ligandSele + ")"));
    let best = null;
    for (let i = 0; i < UPRIGHT_SIDES; i++) {
      const th = 2 * Math.PI * i / UPRIGHT_SIDES;
      const side = [0, 1, 2].map(k => Math.cos(th) * e1[k] + Math.sin(th) * e2[k]);
      let blocked = 0;
      for (const w of atoms) {
        const t = dot(w, side);
        if (t > 2 && t < UPRIGHT_DEPTH && dot(w, w) - t * t < UPRIGHT_CORRIDOR * UPRIGHT_CORRIDOR) blocked++;
      }
      // On a tie, the side the ligand already sits towards.
      const score = blocked - 0.01 * dot(outward, side);
      if (!best || score < best.score) best = { score, side };
    }
    /* NGL's camera sits on -z looking towards +z with +y up, so the rotation takes "up" (away from
       the transducer) to +y and the chosen side to -z. Matrix4.set is row-major. */
    const up = down.map(x => -x), back = best.side.map(x => -x), right = cross(up, back);
    const m = new window.NGL.Matrix4().set(right[0], right[1], right[2], 0, up[0], up[1], up[2], 0,
                                           back[0], back[1], back[2], 0, 0, 0, 0, 1);
    stage.animationControls.rotate(new window.NGL.Quaternion().setFromRotationMatrix(m), 400);
  } catch (e) { /* the framed view stands */ }
}

export function frame(selection) {
  if (!comp) return;
  try { comp.autoView(selection, 400); } catch (e) { comp.autoView(400); }
}
/* The pocket framed as a sphere around the ligand rather than as a box. NGL zooms to the longest side
   of the bounding box, so a pocket of thirty residues spread along the bundle (8FX5) left the camera
   far out while a compact one (7TRS) sat well. The radius is where 75% of the ligand and contacting
   atoms lie from the ligand's centre, so a few outlying side chains do not pull the camera back. */
const POCKET_QUANTILE = 0.75;
const POCKET_CLOSER = 0.85;              // a little nearer than NGL's own fit, which leaves a wide margin
/* One residue, close up: a sphere of RESIDUE_RADIUS around its atoms' centre, which keeps its
   neighbours and the nearby ligand in view. For a residue picked from the pocket table. */
const RESIDUE_RADIUS = 8;
export function frameResidue(chain, seq) {
  const stage = LC.getStage();
  if (!comp || !stage) return false;
  const s = residueKey(chain, seq);
  try {
    const centre = comp.getCenter(s);
    const side = 2 * RESIDUE_RADIUS;
    const cube = { getSize: v => { v.x = side; v.y = side; v.z = side; return v; } };
    stage.animationControls.zoomMove(centre, stage.getZoomForBox(cube), 400);
    return true;
  } catch (e) { frame(s); return true; }
}
function framePocket(ligandSele, pocketSele) {
  const stage = LC.getStage();
  if (!comp || !stage || !window.NGL) return frame(pocketSele);
  try {
    const centre = comp.getCenter(ligandSele);
    const d = [];
    comp.structure.eachAtom(a => { d.push(Math.hypot(a.x - centre.x, a.y - centre.y, a.z - centre.z)); },
                            new window.NGL.Selection("(" + pocketSele + ") and not hydrogen"));
    if (d.length < 4) return frame(pocketSele);
    d.sort((x, y) => x - y);
    const side = 2 * Math.max(6, d[Math.min(d.length - 1, Math.floor(POCKET_QUANTILE * d.length))]);
    // getZoomForBox reads only the box's size: a cube of the sphere's diameter.
    const cube = { getSize: v => { v.x = side; v.y = side; v.z = side; return v; } };
    stage.animationControls.zoomMove(centre, POCKET_CLOSER * stage.getZoomForBox(cube), 400);
  } catch (e) { frame(pocketSele); }
}

function residueKey(chain, seq) { return String(seq) + ":" + String(chain); }
function motifLabel(id) {
  const key = ({ tm5_polar:"v_motif_tm5_polar", aromatic_pocket:"v_motif_aromatic",
    PIF_connector:"v_motif_pif", CWxP_W6x48_switch:"v_motif_cwxp",
    DRY_region:"v_motif_dry", ionic_lock_pair:"v_motif_ionic_lock",
    sodium_pocket_network:"v_motif_sodium", NPxxY_region:"v_motif_npxxy",
    TM5_TM7_tyrosine_network:"v_motif_tyrosine_network" })[id];
  return key ? t(key) : id.replaceAll("_", " ");
}
export function genericShort(value) {
  const s = String(value || "");
  const m = s.match(/^(\d+)(?:\.\d+)?x(\d+)$/);
  return m ? m[1] + "x" + m[2] : s;
}
export function oneLetter(name) { return ({ ALA:"A",ARG:"R",ASN:"N",ASP:"D",CYS:"C",GLN:"Q",GLU:"E",
  GLY:"G",HIS:"H",ILE:"I",LEU:"L",LYS:"K",MET:"M",PHE:"F",PRO:"P",SER:"S",THR:"T",
  TRP:"W",TYR:"Y",VAL:"V" })[String(name || "").toUpperCase()] || "?"; }

/* A selected residue outside the ligand's contact shell has no entry in the observation, so the
   label map had nothing to say about it and it was drawn as an unnamed stick. The whole-receptor
   table covers exactly those, and the observation still wins where both describe a residue -
   it carries the distance and the contact type, which the table does not. */
function selectedDetails() {
  const o = obs();
  const out = [], seen = new Set();
  for (const r of (o && o.contact_receptor_details) || []) {
    const key = residueKey(r.auth_asym_id, r.auth_seq_id);
    if (selectedResidues.has(key)) { out.push(r); seen.add(key); }
  }
  for (const r of residueTable) {
    const key = residueKey(r.c, r.n);
    if (!selectedResidues.has(key) || seen.has(key)) continue;
    seen.add(key);
    out.push({ auth_asym_id:r.c, auth_seq_id:r.n, generic_position:r.p, one_letter:r.a });
  }
  return out;
}

function labelTextFor(details) {
  const wanted = new Map((details || []).filter(r => r.generic_position).map(r =>
    [residueKey(r.auth_asym_id, r.auth_seq_id),
     (r.one_letter || oneLetter(r.residue_name || r.residue_identity)) + genericShort(r.generic_position)]));
  const text = {};
  if (!comp || !wanted.size) return text;
  try {
    comp.structure.eachAtom(a => {
      const label = wanted.get(residueKey(a.chainname, a.resno));
      if (label) text[a.index] = label;
    }, new window.NGL.Selection(".CA"));
  } catch (e) {}
  return text;
}

/* The contact labels are the one layer that is on without anyone asking for it, so it is the one
   that has to give way. A residue that is both a ligand contact and a current selection was labelled
   twice - once here and once by the selection - and since the two ask for slightly different label
   offsets the name landed a few pixels from itself and read as a smeared double. Same text either
   way, so dropping this one where a selection already names the residue loses nothing. */
function addContactLabels(exclude) {
  dropRep("motif_labels");
  if (focusSelection) return;
  const o = obs();
  const details = (o && o.contact_receptor_details || []).filter(r =>
    !exclude || !exclude.has(residueKey(r.auth_asym_id, r.auth_seq_id)));
  if (!details.length) return;
  const s = details.map(r => residueKey(r.auth_asym_id, r.auth_seq_id)).join(" or ");
  addRep("motif_labels", "label", { sele:"(" + s + ") and .CA", labelType:"text",
    labelText:labelTextFor(details), color:labelColour("white"), backgroundColor:"#111111",
    backgroundOpacity:0.68, showBackground:true, fixedSize:false, labelSize:2.2, radius:0.8, zOffset:2 });
}

/* NGL colours a contact's distance label to match the interaction it belongs to, which is right
   on the white background - a navy figure beside a navy hydrogen bond, an amber one beside an
   amber stacking contact. On the black background the navy is all but invisible, so there the
   labels are forced white and the lines keep carrying the interaction type. */
function contactLabelColour() { return viewerBackground === "black" ? "white" : "#2b2f36"; }
/* Hydrogen bonds are drawn light green rather than NGL's blue.
 *
 * The colour cannot be asked for: NGL's contact representation has no colour parameter and assigns
 * one per interaction type from a hardcoded table. The vendored copy of the library could be
 * patched - the constant appears exactly once - but THIRD_PARTY_NOTICES.md states that file is
 * byte-identical to the published distribution and carries its SHA-256, and a colour is not worth
 * making that untrue.
 *
 * So the hydrogen bonds are drawn as a representation of their own, with every other interaction
 * type switched off, and its buffers are repainted after it is built. Everything else keeps NGL's
 * own colouring in a second representation. */
/* Interaction types the atlas recolours, and the rest.
 *
 * NGL assigns a colour per interaction type from a table compiled into the library - there is no
 * parameter for it, and the vendored copy is declared byte-identical to the published distribution
 * with its SHA-256, which a colour is not worth making untrue. So each recoloured type is drawn as
 * a representation of its own with every other type switched off, and its buffers are repainted
 * once built. Everything left over goes in a final representation keeping NGL's own colours. */
const ALL_CONTACT_TYPES = ["hydrogenBond", "waterHydrogenBond", "backboneHydrogenBond",
  "weakHydrogenBond", "hydrophobic", "halogenBond", "ionicInteraction", "metalCoordination",
  "cationPi", "piStacking"];
const RECOLOURED_CONTACTS = [
  { key:"hbond", types:["hydrogenBond", "waterHydrogenBond", "backboneHydrogenBond"],
    rgb:[0x7f / 255, 0xe0 / 255, 0xa0 / 255], label:"#7fe0a0" },
  { key:"phobic", types:["hydrophobic"],
    rgb:[0xd8 / 255, 0xa5 / 255, 0x31 / 255], label:"#d8a531" },
  // NGL draws metal coordination in a dark violet that disappears on black (4BVN's sodium); a light
  // lavender on black, a deep violet on white.
  { key:"metal", types:["metalCoordination"],
    rgb:[0xc8 / 255, 0xa2 / 255, 0xff / 255], label:"#c8a2ff" }
];
const RECOLOURED_CONTACTS_LIGHT = [
  { key:"hbond", types:["hydrogenBond", "waterHydrogenBond", "backboneHydrogenBond"],
    rgb:[0x1e / 255, 0x9e / 255, 0x57 / 255], label:"#17804a" },
  { key:"phobic", types:["hydrophobic"],
    rgb:[0xb0 / 255, 0x7d / 255, 0x0c / 255], label:"#8f6508" },
  { key:"metal", types:["metalCoordination"],
    rgb:[0x6a / 255, 0x2f / 255, 0xb0 / 255], label:"#5a2796" }
];
function recolouredContacts() { return onWhite() ? RECOLOURED_CONTACTS_LIGHT : RECOLOURED_CONTACTS; }
/* Which types NGL computes unless told otherwise. Backbone and weak hydrogen bonds and water-
   mediated ones are off in NGL and stay off here except where a caller asks - the helical layers
   do, because backbone hydrogen bonds are most of what holds a helix together. */
const DEFAULT_CONTACT_TYPES = { hydrogenBond:true, waterHydrogenBond:false,
  backboneHydrogenBond:false, weakHydrogenBond:false, hydrophobic:true, halogenBond:true,
  ionicInteraction:true, metalCoordination:true, cationPi:true, piStacking:true };

/* One contact layer, split into one representation per recoloured type plus one for the rest.
   `wanted` says which types this layer asks for at all; a type switched off there is off in every
   representation, so a caller cannot enable something through the back door of a colour group. */
function buildSplitContacts(add, params, wanted) {
  const enabled = Object.assign({}, DEFAULT_CONTACT_TYPES, wanted || {});
  const off = {};
  for (const t of ALL_CONTACT_TYPES) off[t] = false;
  const claimed = new Set();
  for (const group of recolouredContacts()) {
    const mine = group.types.filter(t => enabled[t]);
    for (const t of group.types) claimed.add(t);
    if (!mine.length) continue;
    const types = Object.assign({}, off);
    for (const t of mine) types[t] = true;
    repaintBuffers(add("_" + group.key,
      Object.assign({}, params, types, { labelColor:group.label })), group.rgb);
  }
  const rest = Object.assign({}, off);
  let any = false;
  for (const t of ALL_CONTACT_TYPES)
    if (enabled[t] && !claimed.has(t)) { rest[t] = true; any = true; }
  if (any) add("", Object.assign({}, params, rest));
}

function addSplitContacts(key, params, wanted) {
  buildSplitContacts((suffix, p) => addRep(key + suffix, "contact", p), params, wanted);
}

/* Same split on a component this module did not load - a superposed structure. Exported rather than
   duplicated in the align module so one description of "what colour is an interaction" serves every
   structure in the scene. */
export function addSplitContactsTo(component, params, wanted) {
  if (!component) return;
  buildSplitContacts((suffix, p) => {
    try { return component.addRepresentation("contact", p); } catch (e) { return null; }
  }, params, wanted);
}

function repaintBuffers(element, rgb) {
  const buffers = element && element.repr && element.repr.bufferList;
  if (!buffers || !buffers.length) return false;
  let painted = false;
  for (const buffer of buffers) {
    const attributes = buffer && buffer.geometry && buffer.geometry.attributes;
    if (!attributes) continue;
    for (const name of ["color", "color2"]) {
      const attribute = attributes[name];
      if (!attribute || !attribute.array) continue;
      for (let i = 0; i + 2 < attribute.array.length; i += 3) {
        attribute.array[i] = rgb[0];
        attribute.array[i + 1] = rgb[1];
        attribute.array[i + 2] = rgb[2];
      }
      attribute.needsUpdate = true;
      painted = true;
    }
  }
  return painted;
}

/* Which interaction layers are on. The viewer drew one kind - ligand to receptor - and called it
   "interactions", which is the only kind a binding-site view needs and not the only kind there is.
   The helical ones answer a different question: what holds the bundle together, and which helices
   touch each other. They are off by default because a receptor's intra-helical hydrogen bonds are
   every backbone i,i+4 pair in every helix, which is the shape of an alpha helix and about two
   hundred and fifty lines. */
/* Off by default, every one: a pocket opened with its interaction lines already drawn was mostly
   lines. The reader turns on the kind they came to look at (the layer menu). */
const interactionLayers = { ligand:false, inter:false, intra:false, waterIon:false };
/* Whether the ligand itself is on screen. The protein-ligand lines run to it, so they go when it
   goes - but the helical layers describe the receptor and have no reason to. Tracked rather than
   folded into the layer flag, so re-showing the ligand brings its lines back without the reader
   having to switch them on again. */
let ligandShown = true;
/* Pocket waters (meta.water_residues): on whenever the bundle has any, like the ligand. */
let watersOn = true;
/* The distance text for the case on screen now: a single structure, or a superposition. */
export function distancesShown() { return uniformColour ? distancesOn.superposed : distancesOn.single; }
export function setDistances(on) {
  distancesOn[uniformColour ? "superposed" : "single"] = !!on;
  redrawInteractions();
}
export function cartoonShown() { return cartoonOn; }
export function ligandModeNow() { return ligandMode; }
export function interactionLayerState() { return Object.assign({}, interactionLayers); }
/* Read back by the panel when it is rebuilt, so a ligand the reader hid is not offered as visible. */
export function ligandIsShown() { return ligandShown; }
export function setInteractionLayer(name, on) {
  if (!(name in interactionLayers)) return false;
  interactionLayers[name] = !!on;
  redrawInteractions();
  return true;
}
export function anyInteractionLayer() {
  return Object.values(interactionLayers).some(Boolean);
}
/* The helical layers are the only part of the viewer that needs to know which helix a residue is
   in, so they are the only part that needs the numbering table. Reported so the panel can load it
   before switching one on rather than drawing nothing and saying nothing. */
export function helicalLayersNeedTable() {
  return (interactionLayers.inter || interactionLayers.intra) && !residueTable.length;
}

function helixGroups() {
  const chain = activeReceptorChain();
  const out = new Map();
  for (const r of residueTable) {
    if (chain && r.c !== chain) continue;
    if (HELICES.indexOf(r.s) < 0) continue;
    if (!out.has(r.s)) out.set(r.s, []);
    out.get(r.s).push(r.n + ":" + r.c);
  }
  return out;
}

/* One group of contacts, drawn as the same two representations everything else uses: the hydrogen
   bonds on their own so they can be repainted green, and every other type in NGL's own colours.
   `filterSele` as a pair of selections is what makes inter-helical expressible - NGL keeps only
   contacts with one atom in the first selection and the other in the second. */
function addContactGroup(key, sele, filterPair, extra) {
  const base = Object.assign({ sele, maxHbondDist:3.6, maxHydrophobicDist:4.2,
    maxPiStackingDist:5.5, labelVisible:false }, extra || {});
  if (filterPair) base.filterSele = filterPair;
  addSplitContacts(key, base,
    { weakHydrogenBond:true, backboneHydrogenBond:!!(extra || {}).backboneHydrogenBond });
  /* Inter-helical contacts run through the interior of the bundle, which is where the cartoon
     ribbon is, and NGL's semi-transparent cartoon writes depth - it does not blend with what is
     behind it, it removes it. Measured on one selected residue: with the ribbon on the layer put
     nothing on screen at all, with it off, 444 pixels. Four ways of drawing through it were tried
     and every one is worse than the problem: a thicker line does not reach past the ribbon,
     thinning the ribbon to 0.22 leaves the receptor invisible and the lines still lost, taking the
     lines out of the depth test changes nothing, and stopping the ribbon writing depth breaks the
     ribbon into fragments. So the ribbon wins, and a reader who wants these contacts turns it
     off - one click, and they show cleanly. */
}

/* The residues actually on screen as atoms: the ligand's contact shell while that layer is on, plus
   anything the reader picked or arrived marking. Used to scope the intra-helical layer, which over
   whole helices is every backbone i,i+4 pair of all seven - several hundred lines that light the
   entire bundle and bury whatever the reader was looking at. */
function displayedResidueKeys() {
  const out = new Set(claimedResidues());
  if (contactsOn && !focusSelection) {
    const o = obs();
    for (const r of (o && o.contact_receptor_details) || [])
      out.add(residueKey(r.auth_asym_id, r.auth_seq_id));
    for (const [c, seq] of (o && o.contact_receptor_residues) || []) out.add(residueKey(c, seq));
  }
  return out;
}

function addHelicalInteractions() {
  if (!interactionLayers.inter && !interactionLayers.intra) return;
  const groups = helixGroups();
  const names = HELICES.filter(h => (groups.get(h) || []).length > 1);
  const seleOf = h => groups.get(h).join(" or ");
  /* Both helical layers are scoped to what is on screen, but they need different scopes.
     Intra-helical: an alpha helix hydrogen-bonds i to i+4, and the residues a pocket puts on one
     helix are scattered along it - taken as the displayed residues alone the layer drew nothing at
     all. So the scope is each displayed residue plus four either side: exactly the span that can
     bond to it, the helix's own number rather than one chosen to make the picture look right.
     Inter-helical: no span, because a side chain reaches across to another helix directly. The
     scope is the displayed residues themselves, and every contact they make with any other helix.
     Left unscoped this poured the whole bundle onto the screen while the reader was looking at one
     residue - the layer answered "which helices touch each other" when they had asked "what does
     this one touch". */
  const shown = displayedResidueKeys();
  const HELIX_BOND_SPAN = 4;
  const intraOf = h => {
    // Ordered along the chain so "four either side" means four turns of sequence, not of payload.
    const ordered = groups.get(h).slice().sort((a, b) => parseInt(a, 10) - parseInt(b, 10));
    const keep = new Set();
    ordered.forEach((key, i) => {
      if (!shown.has(key)) return;
      for (let j = Math.max(0, i - HELIX_BOND_SPAN);
           j <= Math.min(ordered.length - 1, i + HELIX_BOND_SPAN); j++) keep.add(ordered[j]);
    });
    return ordered.filter(k => keep.has(k));
  };
  // Backbone hydrogen bonds are off by default in NGL and are most of what holds a helix together,
  // so the helical layers ask for them explicitly.
  const extra = { backboneHydrogenBond:true };
  if (interactionLayers.intra)
    for (const h of names) {
      const here = intraOf(h);
      if (here.length > 1) addContactGroup("lines_intra_" + h, here.join(" or "), null, extra);
    }
  if (interactionLayers.inter)
    names.forEach(h => {
      /* One side of the pair is the displayed residues of this helix, the other is every other
         helix - so what is drawn is what those residues reach across to, whichever helix answers.
         A contact displayed at both ends is drawn twice over the same line, which costs nothing. */
      const mine = groups.get(h).filter(k => shown.has(k));
      if (!mine.length) return;
      const others = names.filter(x => x !== h).map(seleOf).join(" or ");
      if (!others) return;
      const here = mine.join(" or ");
      addContactGroup("lines_inter_" + h, "(" + seleOf(h) + ") or (" + others + ")",
        [here, others], extra);
    });
}

const CARTOON_OPACITY = 0.68;

function redrawInteractions() {
  dropByPrefix("lines");
  /* Showing the selection alone keeps the ligand's lines to the selected residues: those are on
     screen, so the lines end on atoms. (They used to go altogether, so focusing on 6x51 and 6x52 with
     protein-ligand interactions on showed neither residue's contacts - the one thing asked for.) The
     helical layers are drawn over the selection itself. */
  // The layer is on exactly when some interaction type is chosen for this structure (scene.js).
  interactionLayers.ligand = SCENE.hasContactTypes(meta && meta.pdb_id);
  if (interactionLayers.ligand && ligandShown) {
    const only = focusSelection ? [...claimedResidues()] : null;
    if (!only || only.length)
      ligandsOnScreen().forEach((o, i) => addInteractionLines(o, i ? "lines_extra_" + i : "lines", only));
  }
  addHelicalInteractions();
  addWaterIonInteractions();
}

/* Waters and ions: the pocket waters and every metal or halide ion in the bundle, with their hydrogen
   bonds and metal coordination to the receptor and the ligands. The protein-ligand layer cannot show
   these - it is computed between the active observation's ligand and its contact shell, and a water
   or an ion is neither (4BVN's sodium, 8H8J's calcium under the lodoxamide observation). */
const ION_COMPONENTS = new Set(["NA", "K", "LI", "RB", "CS", "MG", "CA", "SR", "BA", "ZN", "MN", "FE",
  "FE2", "CU", "CU1", "NI", "CO", "CD", "HG", "CL", "BR", "IOD"]);
function ionSelection() {
  if (!comp || !comp.structure) return "";
  const keys = [];
  comp.structure.eachResidue(r => { if (ION_COMPONENTS.has(r.resname)) keys.push(r.resno + ":" + r.chainname); });
  return keys.length ? "(" + keys.join(" or ") + ")" : "";
}
export function hasWatersOrIons() { return !!(waterSelection() || ionSelection()); }
function addWaterIonInteractions() {
  if (!interactionLayers.waterIon) return;
  const wi = [waterSelection(), ionSelection()].filter(Boolean).map(s => "(" + s + ")").join(" or ");
  if (!wi) return;
  const ligands = ligandObservations().map(o => ligandSelection(o)).filter(s => s && s !== "none");
  const partner = [receptorSelection(), ...ligands].map(s => "(" + s + ")").join(" or ");
  const params = { sele:"(" + wi + ") or (" + partner + ")", filterSele:[wi, partner],
    maxHbondDist:3.6, labelVisible:distancesShown(), labelUnit:"angstrom", labelSize:0.72 };
  const colour = contactLabelColour();
  if (colour) params.labelColor = colour;
  addSplitContacts("lines_waterion", params, { hydrogenBond:true, waterHydrogenBond:true,
    metalCoordination:true, ionicInteraction:true, hydrophobic:false, halogenBond:false,
    cationPi:false, piStacking:false, weakHydrogenBond:false, backboneHydrogenBond:false });
}

function addInteractionLines(o=obs(), key="lines", only=null) {
  if (!o || !o.ligand_selection) return;
  // `only`: residue keys to draw lines from instead of the whole contact shell (focus mode).
  const receptor = only ? "(" + only.join(" or ") + ")" : sel(o.contact_receptor_residues);
  // Both sides bracketed, so the ligand's own "and hetero" cannot bind across the receptor side.
  const params = { sele:"(" + receptor + ") or (" + ligandSelection(o) + ")", maxHbondDist:3.6, maxHydrophobicDist:4.2,
    maxPiStackingDist:5.5, labelVisible:distancesShown(), labelUnit:"angstrom", labelSize:0.72 };
  const colour = contactLabelColour();
  if (colour) params.labelColor = colour;
  addSplitContacts(key, params, SCENE.contactWanted(meta && meta.pdb_id));
}

/* Kept as the name the rest of the module calls, but it no longer decides anything: the one place
   that knows which layers survive which state is redrawInteractions. It used to drop every line in
   focus mode and return, which is why moving that rule into redrawInteractions did nothing - this
   is the function focus mode actually calls, and it never got there. */
function addDisplayedInteractions() { redrawInteractions(); }

export function contactResidues() {
  const o = obs();
  if (!o) return [];
  if ((o.contact_receptor_details || []).length) return o.contact_receptor_details.map(r => ({
    chain: r.auth_asym_id, seq: String(r.auth_seq_id),
    motif: r.generic_position ? oneLetter(r.residue_name) + genericShort(r.generic_position) : r.residue_name + r.auth_seq_id,
    residue: residueNumberLabel(r.residue_name, r.auth_seq_id, r.uniprot_position),
    distance: Number(r.min_distance_angstrom).toFixed(1) + " Å"
  }));
  const motifByResidue = new Map((meta.motif_residues || []).map(r =>
    [residueKey(r.auth_asym_id, r.auth_seq_id), r]));
  return (o.contact_receptor_residues || []).map(([chain, seq]) => {
    const m = motifByResidue.get(residueKey(chain, seq));
    return { chain, seq: String(seq), label: m
      ? m.residue_identity + seq + " · " + m.generic_position
      : chain + ":" + seq };
  });
}

export function motifGroups() {
  const groups = new Map();
  const activeChain = activeReceptorChain();
  for (const r of (meta && meta.motif_residues || []).filter(r => !activeChain || r.auth_asym_id === activeChain))
    for (const id of (r.motif_memberships || [])) {
    if (id === "ligand_transmission_connector") continue;
    if (!groups.has(id)) groups.set(id, []);
    groups.get(id).push(r);
  }
  const details = (obs() && obs().contact_receptor_details) || [];
  const pseudo = { tm5_polar: new Set(["5x42","5x43","5x46","5x461"]),
    aromatic_pocket: new Set(["6x48","6x51","6x52","7x42"]) };
  for (const [id, positions] of Object.entries(pseudo)) {
    const residues = (meta.shortcut_residues || details)
      .filter(r => positions.has(r.generic_short || genericShort(r.generic_position)));
    if (residues.length) groups.set(id, residues);
  }
  const ligand = new Set(["tm5_polar","aromatic_pocket"]);
  const structural = new Set([]);
  return Array.from(groups, ([id, residues]) => {
    const spec = MOTIF_SPECS[id];
    const byPosition = new Map(residues.map(r =>
      [r.generic_short || genericShort(r.generic_position), oneLetter(r.residue_identity || r.residue_name)]));
    let differences = 0;
    if (spec) for (const position of spec.positions) {
      const actual = byPosition.get(position), expected = spec.expected[position];
      if (expected && (!actual || !expected.includes(actual))) differences++;
    }
    const motifPositions = spec ? spec.positions : MOTIF_POSITIONS[id] || Array.from(byPosition.keys());
    const positions = motifPositions.join(", ");
    const pattern = id === "NPxxY_region"
      ? [{ aa:byPosition.get("7x49") || "?", position:"7x49" },
         { aa:byPosition.get("7x50") || "?", position:"7x50" }, { wildcard:"xx" },
         { aa:byPosition.get("7x53") || "?", position:"7x53" }]
      : motifPositions.map(position => ({ aa:byPosition.get(position) || "?", position }));
    const differenceText = differences ? t(differences === 1
      ? "v_motif_difference_one" : "v_motif_difference_many", { count:differences }) : "";
    return { id, label:motifLabel(id) + (differences ? " *" : ""), differences,
      pattern, differenceText,
      tooltip:t("v_motif_positions", { positions }) + (differenceText ? " - " + differenceText : ""),
      group:structural.has(id) ? "structural" : ligand.has(id) ? "ligand" : "activation" };
  });
}

/* Which structure the motif shortcuts draw on. null - the default - means every structure in the
   scene, which is what the chips are usually pressed for. Set to a PDB id, they draw on that one
   alone, for the reader who has four receptors superposed and wants to see one of them answer. */
let motifScopePdb = null;
export function motifScope() { return motifScopePdb; }
export function setMotifScope(pdb) {
  motifScopePdb = pdb ? String(pdb).toUpperCase() : null;
  redrawSelections();
  repaintOverlays();
}
/* True when this structure is the one the shortcuts are limited to, or when they are not limited. */
export function motifScopeAllows(pdb) {
  return !motifScopePdb || motifScopePdb === String(pdb || "").toUpperCase();
}

function residuesForMotif(id) {
  if (!motifScopeAllows(meta && meta.pdb_id)) return [];
  if (id === "tm5_polar" || id === "aromatic_pocket") {
    const positions = id === "tm5_polar" ? new Set(["5x42","5x43","5x46","5x461"])
      : new Set(["6x48","6x51","6x52","7x42"]);
    const source = (meta && meta.shortcut_residues && meta.shortcut_residues.length)
      ? meta.shortcut_residues : ((obs() && obs().contact_receptor_details) || []);
    return source.filter(r => positions.has(r.generic_short || genericShort(r.generic_position)))
      .map(r => ({ auth_asym_id:r.auth_asym_id, auth_seq_id:r.auth_seq_id }));
  }
  const activeChain = activeReceptorChain();
  const positions = MOTIF_SPECS[id] && new Set(MOTIF_SPECS[id].positions);
  return (meta.motif_residues || []).filter(r => (!activeChain || r.auth_asym_id === activeChain) &&
    (r.motif_memberships || []).includes(id) &&
    (!positions || positions.has(r.generic_short || genericShort(r.generic_position))));
}

function selectionInView(selection, margin) {
  const stage = LC.getStage();
  if (!comp || !stage || !selection) return true;
  const viewer = stage.viewer, trans = viewer.translationGroup.position,
    rot = viewer.rotationGroup.matrix, cam = viewer.camera;
  let seen = 0, inside = true;
  try {
    comp.structure.eachAtom(a => {
      seen++;
      if (!inside) return;
      const p = new window.NGL.Vector3(a.x, a.y, a.z).add(trans).applyMatrix4(rot).project(cam);
      if (Math.abs(p.x) > margin || Math.abs(p.y) > margin || p.z < -1 || p.z > 1) inside = false;
    }, new window.NGL.Selection(selection));
  } catch (e) { return true; }
  return seen > 0 && inside;
}

/* Every label in the scene is sized in Angstroms and grows as the reader zooms in, the picked ones
   included. A fixed pixel size was tried for them, to keep a pick named at the whole-receptor
   framing where an Angstrom-sized label is a few pixels tall. It bought that at the cost of the
   case readers actually use: zooming onto a residue then left its name at the same few pixels
   while everything around it grew. The framing was the real fault there and is fixed at its own
   source - the fusion partner no longer drags the camera back - so these behave exactly like the
   contact labels beside them, which is also the behaviour a reader has already learned. */
/* Every residue any layer is going to name, whatever the reason. redrawSelections builds the same
   set as it goes, because it also needs the order; this is for callers that only need the answer. */
function claimedResidues() {
  const out = new Set(selectedResidues);
  for (const r of Array.from(selectedMotifs).flatMap(residuesForMotif))
    out.add(residueKey(r.auth_asym_id, r.auth_seq_id));
  for (const key of queryResidues) out.add(key);
  return out;
}

function redrawSelections() {
  dropRep("picked_residues"); dropRep("picked_labels"); dropRep("picked_motifs"); dropRep("picked_motif_labels");
  dropRep("query_residues"); dropRep("query_labels");
  /* A residue can be reached three ways - clicked in a list, carried in from a query, or part of a
     named motif - and the same residue is often reached twice: pick 7x50 in the whole-receptor
     columns and NPxxY among the motifs, and it is in both. Each source used to draw its own stick
     and its own label at the same alpha carbon, and because the two labels ask for slightly
     different offsets they landed a few pixels apart, so the name read as two overlapping copies of
     itself. Each residue is therefore claimed once, in order of how specific the act was: a residue
     clicked on its own, then a motif chosen by name, then whatever the query brought in. */
  const claimed = new Set();
  const take = keys => { const out = keys.filter(k => !claimed.has(k)); for (const k of out) claimed.add(k); return out; };

  const picked = take(Array.from(selectedResidues));
  if (picked.length) {
    const s = picked.join(" or ");
    const o = obs(), details = selectedDetails();
    const pickedSele = heavyAtomsWithContactHydrogens(s, ligandSelection(o));
    addRep("picked_residues", "ball+stick", { sele:pickedSele, colorScheme:"element",
      colorValue:0xef72aa, scale:1.15 });
    addRep("picked_labels", "label", { sele: "(" + s + ") and .CA", labelType: "text",
      labelText:labelTextFor(details), color: "white", backgroundColor: "#12151a",
      backgroundOpacity:0.75, showBackground:true, fixedSize:false, labelSize:2.2, radius:0.85, zOffset:2 });
  }

  if (selectedMotifs.size) {
    const residues = Array.from(selectedMotifs).flatMap(residuesForMotif);
    const byKey = new Map(residues.map(r => [residueKey(r.auth_asym_id, r.auth_seq_id), r]));
    const keys = take(Array.from(byKey.keys()));
    if (keys.length) {
      const s = keys.join(" or ");
      addRep("picked_motifs", "ball+stick", { sele:withoutHydrogen(s), colorScheme:"uniform",
        colorValue:0x32b56b, scale:1.18, aspectRatio:2.1 });
      /* Black behind the glyphs, identity in the glyphs. A green label on the green cartoon this
         structure wears while superposition is on could not be read; the align module settled the
         same question the same way, and a label means the same thing on either structure. */
      addRep("picked_motif_labels", "label", { sele: "(" + s + ") and .CA", labelType: "text",
        labelText:labelTextFor(keys.map(k => byKey.get(k))), color:uniformColour || "white",
        backgroundColor:LABEL_BACKGROUND,
        backgroundOpacity:0.8, showBackground:true, fixedSize:false, labelSize:2.2, radius:0.8, zOffset:2 });
    }
  }

  const query = take(Array.from(queryResidues));
  if (query.length) {
    const sq = query.join(" or ");
    const rows = residueTable.filter(r => query.indexOf(residueKey(r.c, r.n)) >= 0)
      .map(r => ({ auth_asym_id:r.c, auth_seq_id:r.n, generic_position:r.p, one_letter:r.a }));
    addRep("query_residues", "ball+stick", { sele:withoutHydrogen(sq), colorScheme:"uniform",
      colorValue:0x32b56b, scale:1.18, aspectRatio:2.1 });
    addRep("query_labels", "label", { sele:"(" + sq + ") and .CA", labelType:"text",
      labelText:labelTextFor(rows), color:uniformColour || "white",
      backgroundColor:LABEL_BACKGROUND,
      backgroundOpacity:0.8, showBackground:true, fixedSize:false, labelSize:2.2,
      radius:0.8, zOffset:2 });
  }

  // Rebuilt last, without whatever the layers above have just named.
  if (contactLabelsOn) addContactLabels(claimed);
  for (const kind of ["lipids", "transducer"]) if (partnerLabels[kind]) drawPartnerLabels(kind);
  /* The intra-helical layer is drawn over the residues on screen, and this is what changes which
     those are. Redrawn only when that layer is on, so an ordinary click pays nothing for it. */
  if (interactionLayers.intra) redrawInteractions();
}

export function toggleResidue(chain, seq) {
  const key = residueKey(chain, seq);
  const removing = selectedResidues.has(key);
  removing ? selectedResidues.delete(key) : selectedResidues.add(key);
  redrawSelections();
  releaseFocusIfEmpty();
  if (!removing) {
    const o = obs(), ligand = ligandSelection(o);
    const both = "(" + Array.from(selectedResidues).join(" or ") + ") or (" + ligand + ")";
    if (!selectionInView(both, 0.92)) frame(both);
  }
  return selectedResidues.has(key);
}

export function isResidueSelected(chain, seq) {
  return selectedResidues.has(residueKey(chain, seq));
}

/* A motif shortcut is one control over the whole scene, so a superposed structure has to answer it
   too: the question these chips are pressed for is "where is this motif in the other receptor", and
   until now they moved only the base structure, which made a chip look as though it had switched
   the motif off. The align module registers its repaint here rather than being imported, for the
   same reason the numbering tables are registered - importing it back would close a cycle. */
let overlayRepaint = null;
export function registerOverlayRepaint(fn) { overlayRepaint = typeof fn === "function" ? fn : null; }
function repaintOverlays() { if (overlayRepaint) { try { overlayRepaint(); } catch (e) {} } }

/* Which motifs are on, and which generic positions one covers, so an overlay resolves the same
   motif against its own numbering instead of borrowing this structure's residue numbers. A motif
   with no fixed position list answers null; the overlay then reads its own motif memberships. */
export function selectedMotifIds() { return [...selectedMotifs]; }
export function motifPositions(id) {
  if (MOTIF_SPECS[id]) return MOTIF_SPECS[id].positions.slice();
  return MOTIF_POSITIONS[id] ? MOTIF_POSITIONS[id].slice() : null;
}

export function toggleMotif(id) {
  selectedMotifs.has(id) ? selectedMotifs.delete(id) : selectedMotifs.add(id);
  redrawSelections();
  repaintOverlays();
  releaseFocusIfEmpty();
  const residues = residuesForMotif(id);
  if (selectedMotifs.has(id) && residues.length) {
    const o = obs(), motif = residues.map(r => residueKey(r.auth_asym_id, r.auth_seq_id)).join(" or ");
    const ligand = ligandSelection(o);
    const both = "(" + motif + ") or (" + ligand + ")";
    if (!selectionInView(both, 0.92)) frame(both);
  }
  return selectedMotifs.has(id);
}

export function clearSelections() {
  selectedResidues.clear(); selectedMotifs.clear(); redrawSelections();
  repaintOverlays();
  releaseFocusIfEmpty();
}

export async function snapshot() {
  const stage = LC.getStage();
  if (!stage || !meta) return;
  const blob = await stage.makeImage({ factor:3, antialias:true, trim:false, transparent:true });
  const url = URL.createObjectURL(blob), a = document.createElement("a");
  a.href = url; a.download = meta.pdb_id + "_binding_site.png"; a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function focusPocket() {
  const o = obs();
  if (o && o.ligand_selection)
    framePocket(ligandSelection(o), ligandSelection(o) + " or " + sel(o.contact_receptor_residues));
  else if (comp) comp.autoView(400);
}

export const toggles = {
  cartoon(on) { const rc = receptorSelection(); cartoonOn = on;
    if (!on) { dropRep("cartoon"); return; }
    addRep("cartoon", "cartoon", { sele:rc, color:cartoonColour(), opacity: cartoonOpacity(), side: W("double", "front") }); },
  allLigands(on) {
    if (!on) { dropRep("all_lig"); return; }
    const all = (meta.observations || []).filter(o => o.ligand_selection)
      .map(o => sel(o.ligand_selection.residues)).filter(s => s !== "none");
    if (all.length) addRep("all_lig", "ball+stick", { sele: all.join(" or "), color: "element" });
  },
  contacts(on) {
    dropByPrefix("contacts"); dropByPrefix("iface");
    contactsOn = on;
    if (on) addContactSideChains();
    // The contact shell is part of what the intra-helical layer is scoped to.
    if (interactionLayers.intra) redrawInteractions();
  },
  lines(on) {
    // The master switch drives every layer at once; the panel's three controls drive them singly.
    interactionLayers.ligand = on;
    if (!on) { interactionLayers.inter = false; interactionLayers.intra = false; }
    redrawInteractions();
  },
  ligand(on) {
    ligandShown = on;
    if (!on) {
      dropByPrefix("ligand"); dropRep("covalent_atoms"); dropRep("covalent_bond");
      // Only the ligand's own lines go; anything helical stays, because it was never about
      // the ligand.
      redrawInteractions();
      return;
    }
    addDisplayedLigands(); addDisplayedInteractions(); addCovalentHighlight(obs()); },
  ligandMode(mode) {
    ligandMode = mode === "licorice" ? "licorice" : "cartoon";
    dropByPrefix("ligand");
    if (ligandShown) addDisplayedLigands();
  },
  surface(on) { this.surfaceReceptor(on); this.surfaceLigand(on); },
  surfaceReceptor(on) { const o = obs(); if (!on || !o) { dropRep("surface_receptor"); return; }
    addRep("surface_receptor", "surface", { sele: "(" + sel(o.contact_receptor_residues) + ") and protein",
      opacity: 0.28, colorValue: "lightgrey" }); },
  surfaceLigand(on) { const o = obs(); if (!on || !o || !o.ligand_selection) { dropRep("surface_ligand"); return; }
    // The observation selector defines the active ligand.  Showing every ligand surface in a
    // multi-ligand structure obscures which orthosteric/allosteric partner is being inspected.
    addRep("surface_ligand", "surface", { sele:withoutHydrogen(ligandSelection(o)),
      opacity:0.34, colorValue:"#f3df78" }); },
  motifs(on) { if (!on) { dropRep("motifs"); return; }
    const activeChain = activeReceptorChain();
    const m = (meta.motif_residues || []).filter(r => !activeChain || r.auth_asym_id === activeChain)
      .map(r => r.auth_seq_id + ":" + r.auth_asym_id);
    if (m.length) addRep("motifs", "licorice", { sele: m.join(" or "), color: "green" }); },
  motifLabels(on) { contactLabelsOn = on;
    if (!on) { dropRep("motif_labels"); return; } addContactLabels(claimedResidues()); },
  covalent(on) {
    if (!on) { dropRep("covalent_atoms"); dropRep("covalent_bond"); return; }
    addCovalentHighlight(obs());
  },
  /* Membrane lipids and detergents in the bundle - cholesterol, monoolein, phospholipids, fatty
     acids, glucoside and maltoside detergents. They are part of the deposited model, not ligands,
     so they are off by default and never drawn as one: a component the record counts as this
     structure's ligand is left to the ligand layer, even where the same component is a bulk lipid
     elsewhere (oleic acid is a membrane lipid in most bundles and the agonist in 8ID6). */
  transducer(on) {
    partnerWanted.transducer = on;
    if (!on) {
      if (transducerOverlay) transducerOverlay.setVisibility(false);
      dropPartnerContacts("transducer"); return;
    }
    if (transducerEntry()) return showTransducerOverlay().then(() => {
      if (partnerWanted.transducer && transducerOverlay)
        return showPartnerContacts("transducer", [transducerOverlay.structure]);
    });
  },
  lipids(on) {
    partnerWanted.lipids = on;
    if (!on) {
      dropRep("lipids"); if (lipidOverlay) lipidOverlay.setVisibility(false);
      dropPartnerContacts("lipids"); return;
    }
    const s = lipidSelection();
    const ls = lipidStyle();
    if (s) addRep("lipids", ls.type, Object.assign({ sele: s }, ls.params));
    return (overlayHasLipids() ? showLipidOverlay() : Promise.resolve()).then(() => {
      if (!partnerWanted.lipids) return;
      const parts = [];
      if (s) parts.push(comp.structure.getView(new window.NGL.Selection(s)));
      if (lipidOverlay && overlayHasLipids()) parts.push(lipidOverlay.structure);
      if (parts.length) return showPartnerContacts("lipids", parts);
    });
  },
  waters(on) { watersOn = on; if (!on) { dropRep("waters"); return; } addWaters(); },
  ions(on) { if (!on) { dropRep("ions"); return; }
    const na = (meta.observed_sodium || []).map(r => r.auth_seq_id + ":" + r.auth_asym_id);
    // radiusScale, not scale: NGL ignores "scale" on spacefill, so the ion was drawn at its full van
    // der Waals radius (2.27 A for Na). 0.3 gives 0.68 A, below the 1.0 A ionic radius, so the
    // coordinating side chains stay visible.
    if (na.length) addRep("ions", "spacefill", { sele: na.join(" or "), color: "purple", radiusScale: 0.3 }); },
  dimer(on) {
    const chains = dimerChains();
    dropRep("dimer");
    if (on && chains.length)
      addRep("dimer", "cartoon", { sele: "(" + chains.map(c => ":" + c).join(" or ") + ") and protein",
        color: "#7fa7d4", opacity: 0.85, side: W("double", "front") });
    // The other copy's own ligands and their contact side chains come and go with it.
    if (reps.ligand) addDisplayedLigands();
    if (contactsOn) addContactSideChains();
    if (Object.keys(reps).some(k => k.startsWith("lines"))) addDisplayedInteractions();
  },
  aux(on) { if (!on || !meta.auxiliary_chains_included) { dropRep("aux"); return; }
    const a = (meta.auxiliary_chains || []).map(c => ":" + c).join(" or ");
    if (a) addRep("aux", "cartoon", { sele: a, color: "lightgrey", opacity: 0.5 }); },
  spin(on) { const s = LC.getStage(); if (s) { try { s.setSpin(!!on); } catch (e) {} } }
};

/* Chemical components that are membrane lipids or detergents: the component reference's
   membrane_lipid and detergent entries (config/component_reference.json) and the components found
   by name in the bundles (curation/lipid_review/lipid_components.csv). */
const LIPID_COMPONENTS = new Set([
  "CHD", "CLR", "D10", "DD9", "HEX", "MYR", "OLA", "OLB", "OLC", "P5S", "PC1", "PCW", "PEE", "PEV",
  "PGW", "PLM", "POV", "R16", "STE", "UND", "Y01",                     // membrane lipids, reference
  "2CV", "9YU", "BOG", "C8E", "HTG", "JZR", "LMT", "LMU", "SOG",       // detergents, reference
  "A1D5Q", "PEF", "KW0", "KW3", "VF0", "WJS",                          // phospho- and lysolipids, by name
  "BNG", "LDA"]);                                                      // detergents, by name
function lipidSelection() {
  if (!comp || !comp.structure) return null;
  const ligandKeys = new Set();
  for (const o of (meta && meta.observations) || [])
    for (const r of (o.ligand_selection && o.ligand_selection.residues) || [])
      ligandKeys.add(residueKey(r[0] ?? r.auth_asym_id, r[1] ?? r.auth_seq_id));
  // A bundle with several receptor copies carries each copy's lipids, but draws only the copies in
  // shownReceptorChains(); the others' lipids would float beside it (9UWI, 6IBB, the 9LQ* dimers).
  // Each lipid goes with its nearest receptor copy and is drawn when that copy is.
  const copies = ((meta && meta.receptor_chains) || []);
  const shown = new Set(shownReceptorChains());
  const atomsOf = {};
  if (copies.length > 1)
    comp.structure.eachAtom(a => {
      if (copies.includes(a.chainname) && !a.isHetero() && a.element !== "H")
        (atomsOf[a.chainname] = atomsOf[a.chainname] || []).push([a.x, a.y, a.z]);
    });
  const nearestCopy = r => {
    let best = null, bestD = Infinity;
    r.eachAtom(a => {
      for (const c of copies)
        for (const p of atomsOf[c] || []) {
          const d = (p[0] - a.x) ** 2 + (p[1] - a.y) ** 2 + (p[2] - a.z) ** 2;
          if (d < bestD) { bestD = d; best = c; }
        }
    });
    return best;
  };
  const keys = new Set();
  comp.structure.eachResidue(r => {
    if (!LIPID_COMPONENTS.has(r.resname)) return;
    const key = residueKey(r.chainname, r.resno);
    if (ligandKeys.has(key)) return;
    if (copies.length > 1 && !shown.has(nearestCopy(r))) return;
    keys.add(r.resno + ":" + r.chainname);
  });
  return keys.size ? [...keys].join(" or ") : null;
}
/* Lipids the bundle left out, from overlay/structures/<PDB>/lipids.cif: the same deposited frame
   as the bundle, so the file is added to the scene as it is. Loaded the first time it is asked
   for and kept for the rest of this structure's session. */
let lipidIndex, lipidOverlay = null;
const LIPID_STYLE = { colorScheme: "element", get colorValue() { return W(0xc9ced4, 0x8a929b); }, radiusScale: 0.55, opacity: 0.9 };
function lipidStyle() {
  return measureMode
    ? { type: "ball+stick", params: { colorScheme: "element", colorValue: LIPID_STYLE.colorValue,
                                      aspectRatio: 1.9, scale: 0.30 } }
    : { type: "licorice", params: LIPID_STYLE };
}
function overlayHasLipids() {
  return !!(meta && lipidIndex && lipidIndex.structures && lipidIndex.structures[meta.pdb_id]);
}
async function showLipidOverlay() {
  const stage = LC.getStage();
  if (!stage || !meta) return;
  if (!lipidOverlay) {
    const pdb = meta.pdb_id;
    try {
      const c = await stage.loadFile(base() + "overlay/structures/" + pdb + "/lipids.cif",
        { ext: "cif", name: pdb + " lipids" });
      if (!meta || meta.pdb_id !== pdb) { stage.removeComponent(c); return; }  // moved on meanwhile
      lipidOverlay = c;
    } catch (e) { return; }
  }
  lipidOverlay.removeAllRepresentations();
  const ls = lipidStyle();
  lipidOverlay.addRepresentation(ls.type, ls.params);
  lipidOverlay.setVisibility(true);
}
/* Deposited waters between the ligand and the receptor (within 5 Å of both; build_bundles.py). The
   bundle carries no other water, so these are the ones that can bridge the two. */
function waterSelection() {
  const w = (meta && meta.water_residues) || [];
  return w.length ? "water and (" + w.map(r => r.auth_seq_id + ":" + r.auth_asym_id).join(" or ") + ")" : "";
}
function addWaters() {
  const s = waterSelection();
  if (s) addRep("waters", "spacefill", { sele: s, color: "#e8483f", radiusScale: 0.25 });
}
export function hasWaters() { return !!waterSelection(); }
export function waterCount() { return ((meta && meta.water_residues) || []).length; }
export function watersShown() { return watersOn && hasWaters(); }
export function hasLipids() { return !!lipidSelection() || overlayHasLipids(); }

/* What the lipids and the transducer touch on the receptor, drawn when their layer is switched on
   and gone when it is switched off.

   NGL computes interactions within one structure, and the partners are not in the receptor's: the
   overlay lipids and the transducer are files of their own. So the receptor chain and the partner
   are copied into one structure (NGL.concatStructures - coordinates untouched, the same deposited
   frame) and added as a component of its own. On it: the interactions between partner and receptor
   only, typed and coloured exactly as the ligand's are (filterSele keeps a contact only with one
   atom on each side); the receptor residues with a heavy atom within 4 A of the partner, as side
   chains labelled by generic position; and for the transducer, its own contacting residues, which
   replace the 8 A interface shell the file carries. */
const PARTNER_CONTACT_DIST = 4.0;
const PARTNER_TINT = { get lipids() { return W(0xe3c77a, 0xb8902a); }, get transducer() { return W(0x7fd6d0, 0x2a9c95); } };
const partnerContacts = { lipids: null, transducer: null };
const partnerWanted = { lipids: false, transducer: false };
const partnerSummary = { lipids: null, transducer: null };
/* A transducer-contact residue that is also picked, or part of a chosen motif (R3x50 of DRY), was
   named by both layers, two or three labels a few pixels apart. The pick names it; this layer
   leaves it out, the way the ligand's contact labels do. */
const partnerLabels = { lipids: null, transducer: null };
function drawPartnerLabels(kind) {
  dropRep("partner_" + kind + "_labels");
  const d = partnerLabels[kind];
  if (!d) return;
  const claimed = claimedResidues();
  const keys = [...new Set(d.keys)].filter(k => !claimed.has(k));
  if (!keys.length) return;
  // The same label parameters as the ligand's contact labels, on the same component.
  addRep("partner_" + kind + "_labels", "label", { sele: "(" + keys.join(" or ") + ") and .CA",
    labelType: "text", labelText: d.text, color: labelColour("white"), backgroundColor: "#111111",
    backgroundOpacity: 0.68, showBackground: true, fixedSize: false, labelSize: 2.2, radius: 0.8,
    zOffset: 2 });
}
export function partnerContactSummary(kind) { return partnerSummary[kind]; }
function dropPartnerContacts(kind) {
  const stage = LC.getStage(), c = partnerContacts[kind];
  if (c && stage) { try { stage.removeComponent(c); } catch (e) {} }
  partnerContacts[kind] = null; partnerSummary[kind] = null; partnerLabels[kind] = null;
  dropRep("partner_" + kind + "_side"); dropRep("partner_" + kind + "_labels");
  if (kind === "transducer" && transducerOverlay) setTransducerShell(true);
}
async function showPartnerContacts(kind, partners) {
  const NGL = window.NGL, stage = LC.getStage();
  if (!NGL || !stage || !comp || !meta || !NGL.concatStructures) return;
  dropPartnerContacts(kind);
  const pdb = meta.pdb_id, chain = activeReceptorChain();
  if (!chain) return;
  const receptorSele = (chain ? ":" + chain + " and " : "") + "protein";
  await ensureBaseResidueRows();
  if (!meta || meta.pdb_id !== pdb || !partnerWanted[kind]) return;
  let combined;
  try {
    combined = NGL.concatStructures(pdb + " " + kind + " contacts",
      comp.structure.getView(new NGL.Selection(receptorSele)), ...partners);
  } catch (e) { return; }
  // Told apart by chain: the receptor part is its protein chain, and no partner carries protein
  // in that chain - lipids are not protein, and the transducer file never holds the receptor chain.
  const receptorPart = "(" + receptorSele + ")", partnerPart = "not " + receptorPart;
  const receptorSet = combined.getAtomSet(new NGL.Selection(receptorPart));
  const partnerSet = combined.getAtomSet(new NGL.Selection(partnerPart + " and not hydrogen"));
  const nearPartner = combined.getAtomSetWithinSelection(partnerSet, PARTNER_CONTACT_DIST);
  const nearReceptor = combined.getAtomSetWithinSelection(
    combined.getAtomSet(new NGL.Selection(receptorPart + " and not hydrogen")), PARTNER_CONTACT_DIST);
  const recResidues = new Map(), partnerResidues = new Map();
  // The receptor chain can carry a fusion partner (T4L, BRIL) in the same chain; where the
  // numbering table is loaded, only residues it numbers count as the receptor's.
  const numbered = residueTable.length ? new Set(residueTable.map(r => residueKey(r.c, r.n))) : null;
  combined.eachAtom(a => {
    if (a.element === "H") return;
    const inReceptor = receptorSet.isSet(a.index);
    if (inReceptor && nearPartner.isSet(a.index) &&
        (!numbered || numbered.has(residueKey(a.chainname, a.resno))))
      recResidues.set(residueKey(a.chainname, a.resno), { c: a.chainname, n: a.resno, name: a.resname });
    if (!inReceptor && nearReceptor.isSet(a.index))
      partnerResidues.set(a.chainname + ":" + a.resno, { c: a.chainname, n: a.resno, name: a.resname });
  });
  if (!recResidues.size) { partnerSummary[kind] = { receptor: 0, partner: 0 }; return; }
  const c = stage.addComponentFromObject(combined);
  if (!c) return;
  const recSele = "(" + [...recResidues.keys()].join(" or ") + ") and " + receptorPart;
  const partnerSele = "(" + [...partnerResidues.values()].map(r => r.n + ":" + r.c).join(" or ") +
    ") and " + partnerPart;
  // The receptor's side of it goes on the receptor's own component, drawn and labelled the way
  // the ligand's contacts are: an atom clicked there is the receptor's (so a measurement names it
  // by generic position), and the labels sort with the receptor's cartoon instead of being washed
  // out by it from half the angles.
  const recOnBase = "(" + [...recResidues.keys()].join(" or ") + ") and " + receptorSele;
  const side = partnerAtomStyle(PARTNER_TINT[kind], 0.8);
  addRep("partner_" + kind + "_side", side.type,
    Object.assign({ sele: "(" + recOnBase + ") and sidechainAttached and not hydrogen" }, side.params));
  if (kind === "transducer") {
    // The partner's own contacting side chains, in its subunit colours, replace the 8 A shell.
    setTransducerShell(false);
    const entry = transducerEntry() || { chains: {} };
    for (const [ch, info] of Object.entries(entry.chains)) {
      const mine = [...partnerResidues.values()].filter(r => r.c === ch);
      if (!mine.length) continue;
      const st = partnerAtomStyle(SUBUNIT_COLOURS[info.subunit] || 0xb0b4ba, 0.7);
      c.addRepresentation(st.type, Object.assign({
        sele: "(" + mine.map(r => r.n + ":" + ch).join(" or ") + ") and " + partnerPart +
          " and sidechainAttached and not hydrogen" }, st.params));
    }
  }
  // concatStructures makes each part a model of its own, and NGL drops every contact between two
  // models unless one of them is named the master: the receptor, which went in first, is model 0.
  const params = { sele: "(" + recSele + ") or (" + partnerSele + ")",
    filterSele: [partnerSele, recSele], masterModelIndex: 0, maxHbondDist: 3.6,
    maxHydrophobicDist: 4.2, maxPiStackingDist: 5.5, labelVisible: false };
  addSplitContactsTo(c, params, { weakHydrogenBond: true });
  // Receptor residues named by generic position where the numbering table has one.
  const generic = new Map(residueTable.map(r => [residueKey(r.c, r.n), r]));
  const text = {}, keys = [];
  comp.structure.eachAtom(a => {
    const k = residueKey(a.chainname, a.resno), r = recResidues.get(k);
    if (!r) return;
    const g = generic.get(k);
    text[a.index] = g && g.p ? (g.a || oneLetter(r.name)) + genericShort(g.p) : r.name + r.n;
    keys.push(k);
  }, new NGL.Selection("(" + recOnBase + ") and .CA"));
  partnerLabels[kind] = { text, keys };
  drawPartnerLabels(kind);
  partnerContacts[kind] = c;
  partnerSummary[kind] = { receptor: recResidues.size, partner: partnerResidues.size };
  // The contacts are what was asked for, so the camera goes to them - once, not on every redraw.
  if (partnerFrame) try { c.autoView("(" + recSele + ") or (" + partnerSele + ")", 800); } catch (e) {}
}
/* Atoms a reader may want to measure to: licorice to look at, ball-and-stick in measurement mode,
   exactly as the ligand's contacting side chains switch - licorice has no atom centres to click. */
function partnerAtomStyle(colour, radiusScale) {
  return measureMode
    ? { type: "ball+stick", params: { colorScheme: "element", colorValue: colour, aspectRatio: 1.9, scale: 0.30 } }
    : { type: "licorice", params: { colorScheme: "element", colorValue: colour, radiusScale } };
}
let partnerFrame = true;
/* Measurement mode changed: redraw what is on, in the other form, without moving the camera. */
async function restylePartners() {
  partnerFrame = false;
  try {
    if (partnerWanted.lipids) await toggles.lipids(true);
    if (partnerWanted.transducer) await toggles.transducer(true);
  } finally { partnerFrame = true; }
}
/* While the contacts are on, the transducer's own cartoon is thinned and stops hiding what is
   behind it - the interface is inside the G protein, and an opaque ribbon covered every line and
   label of it. The 8 A side-chain shell gives way to the contacting residues. */
function setTransducerShell(on) {
  if (!transducerOverlay) return;
  for (const r of transducerOverlay.reprList) {
    if (r.repr.type === "licorice") r.setVisibility(on);
    if (r.repr.type === "cartoon") r.setParameters(on ? { opacity: 0.9, depthWrite: true }
                                                        : { opacity: 0.45, depthWrite: false });
  }
}


/* G protein and arrestin chains, from overlay/structures/<PDB>/transducer.cif.gz: backbone
   throughout and whole residues at the receptor interface, in the bundle's deposited frame. Each
   subunit has its own colour, so Galpha, Gbeta and Ggamma read apart from one another and from
   the receptor; the interface side chains carry the same colour on their carbons. Nanobodies,
   scFv16, Fab fragments and fusion partners are not transducers and are not in the file. */
let transducerIndex, transducerOverlay = null;
const SUBUNIT_COLOURS = { "G alpha": 0xf0a04b, "G beta": 0x5cbf96, "G gamma": 0xb58ad6, "arrestin": 0xe0708f };
function transducerEntry() {
  return (meta && transducerIndex && transducerIndex.structures &&
          transducerIndex.structures[meta.pdb_id]) || null;
}
export function hasTransducer() { return !!transducerEntry(); }
/* "G alpha (A), G beta (B), G gamma (G)" - for the button's explanation. */
export function transducerSummary() {
  const e = transducerEntry();
  return e ? Object.entries(e.chains).map(([c, v]) => v.subunit + " (" + c + ")").join(", ") : "";
}
async function showTransducerOverlay() {
  const stage = LC.getStage(), entry = transducerEntry();
  if (!stage || !entry) return;
  if (!transducerOverlay) {
    const pdb = meta.pdb_id;
    try {
      const c = await stage.loadFile(base() + "overlay/structures/" + pdb + "/transducer.cif.gz",
        { ext: "cif", compressed: "gz", name: pdb + " transducer" });
      if (!meta || meta.pdb_id !== pdb) { stage.removeComponent(c); return; }  // moved on meanwhile
      // Interface residues are the ones the file carries whole, i.e. with more than the four
      // backbone atoms. Their side chains are drawn from CA, so they join the cartoon.
      const iface = {};
      c.structure.eachResidue(r => {
        if (r.atomCount > 4) {
          (iface[r.chainname] = iface[r.chainname] || []).push(r.resno + (r.inscode ? "^" + r.inscode : ""));
        }
      });
      for (const [chain, info] of Object.entries(entry.chains)) {
        const colour = SUBUNIT_COLOURS[info.subunit] || 0xb0b4ba;
        c.addRepresentation("cartoon", { sele: ":" + chain, color: colour, opacity: 0.9 });
        if (iface[chain] && iface[chain].length) {
          c.addRepresentation("licorice", {
            sele: "(" + iface[chain].join(" or ") + ") and :" + chain + " and sidechainAttached",
            colorScheme: "element", colorValue: colour, radiusScale: 0.7 });
        }
      }
      transducerOverlay = c;
    } catch (e) { return; }
  }
  transducerOverlay.setVisibility(true);
}

export function resetView() { if (comp) applyDefaults(); }
export function statusMessage() {
  if (!meta) return "";
  const o = obs();
  if (meta.apo_status === "confirmed_apo") return t("apo_confirmed");
  if (o && o.coordinate_status === "annotated_not_observed") return t("ano_msg");
  // A cofactor ion is never pooled, so "excluded from pooled summaries" tells the reader nothing.
  if (o && o.binding_site_class === "unresolved" && o.ligand_role !== "cofactor") return t("unresolved_site");
  // Some observations are recorded from the annotation but carry no atom selection, so nothing
  // can be drawn or highlighted for them. Silence there reads as a broken viewer.
  if (o && ligandSelection(o) === "none") return t("no_ligand_selection");
  const un = (meta.receptor_instances || []).some(r => r.generic_mapping === "unresolved");
  if (un) return t("generic_unresolved");
  return "";
}
export { LC as lifecycle };
