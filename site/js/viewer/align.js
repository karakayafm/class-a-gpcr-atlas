/* Superposing a second structure onto the one on screen.
 *
 * The obvious way to do this is NGL's own `superpose(s1, s2, true)`, which runs a Smith-Waterman
 * alignment over the two sequences and fits the matched CA atoms. For two depositions of the same
 * receptor it works. Across receptors it is the wrong instrument: the sequences diverge, the
 * alignment starts making judgement calls in the loops, and the answer depends on where those calls
 * fell rather than on the helices anyone wants compared.
 *
 * The atlas already holds the correspondence that question needs. Structure-based generic numbering
 * says that 6x48 in one receptor is 6x48 in another, and it says so from the structures rather than
 * from the sequence. So the fit here is over the CA atoms of the generic positions the two
 * structures share, paired by position rather than by alignment. Two β2-adrenoceptor depositions
 * and a β2/M2 pair are then the same operation, and the readout can say honestly how many positions
 * carried it.
 *
 * What is deliberately not done: no attempt is made to fit on the pocket alone, or on one helix.
 * A whole-receptor fit is the only one whose RMSD means what a reader will assume it means.
 */
import { t } from "../core/i18n.js";
import { loadBundleMeta, bundleCifUrl, loadReceptorResidues, errorMessage } from "../data/loader.js";
import * as LC from "./lifecycle.js";
import * as V from "./viewer.js";
import * as LS from "./local_structure.js";
import * as SA from "./seqalign.js";
import * as GEO from "./geometry.js";
import * as PW from "./pdbwrite.js";
import * as SCENE from "./scene.js";

/* Distinct from each other, from the green the base structure takes while any of these are on
   screen, and from the orange the measurement layer uses. Reused in order; a fifth overlay wraps
   and is told apart by its label. */
const COLOURS = [0x4f9de0, 0xd95f9a, 0xc9a227, 0xa07ad6];
/* The base structure while superposition is on. Every structure in the scene then reads as one
   colour from its cartoon through its side chains to its ligand, which is the only way to see at a
   glance which of three overlapping ligands belongs to which receptor. */
const BASE_COLOUR = "#3fa96a";
const MIN_POSITIONS = 12;

const overlays = [];   // { pdb, comp, colour, rmsd, n, chain, name }

export function overlayList() {
  return overlays.map(o => ({ pdb: o.pdb, colour: o.colour, rmsd: o.rmsd, n: o.n, name: o.name }));
}
export function hasOverlays() { return overlays.length > 0; }
export function isOverlaid(pdb) {
  return overlays.some(o => o.pdb === String(pdb || "").toUpperCase());
}
export function overlayCount() { return overlays.length; }
/* The panel draws the legend, so it has to be told what the base structure was painted. */
export function baseColour() { return baseColourNow; }
let baseColourNow = BASE_COLOUR;
/* Colours the reader chooses. The whole structure takes the new colour - cartoon, side chains,
   selected residues, labels and ligand carbons - so a structure still reads as one object. */
export function setBaseColour(hex) {
  if (!overlays.length || !/^#[0-9a-f]{6}$/i.test(hex || "")) return false;
  baseColourNow = hex; syncBaseCoat(); return true;
}
/* While an upload is coloured by displacement, the reference is drawn a neutral light grey instead of
   its own colour: blue-to-red bands read against grey, and a green reference beside them was most of
   the clutter. Its own colour comes back when no structure is coloured by displacement. */
const BASE_NEUTRAL = "#c3c8cf";
function syncBaseCoat() {
  if (!overlays.length) return;
  V.setUniformColour(overlays.some(o => o.layers && o.layers.displacement) ? BASE_NEUTRAL : baseColourNow);
}
export function setOverlayColour(pdb, hex) {
  const o = overlays.find(x => x.pdb === String(pdb || "").toUpperCase());
  if (!o || !/^#[0-9a-f]{6}$/i.test(hex || "")) return false;
  o.colour = parseInt(hex.slice(1), 16);
  paintOverlay(o); return true;
}

/* The superposed structures, in the order they were added, for the interaction diagram. Each is a
   loaded component with its own metadata, so a panel can be drawn from it exactly as from the base
   structure - the diagram does not need to know which is which. */
export function diagramSpecs() {
  // An uploaded structure has no observation record for the diagram to draw from; it is left out
  // rather than drawn from something made up to look like one.
  return overlays.filter(o => !o.local)
    .map(o => ({ comp: o.comp, meta: o.meta, observation: null, name: o.name }));
}

/* Labels carry the structure's identity in their *text* colour, on the same black background every
   structure uses.
 *
 * Tinting the background instead was tried and is worse in both directions: dark enough for white
 * text to read against, it is indistinguishable from black, so two labels stacked on the same
 * position - V3x33 from one receptor, I3x33 from the other - say nothing about which is which;
 * light enough to be recognisable, the white text stops being legible. Colouring the glyphs keeps
 * the contrast of black behind them and puts the identity where the eye already is. */
function hex(colour) { return "#" + colour.toString(16).padStart(6, "0"); }
const LABEL_BACKGROUND = V.LABEL_BACKGROUND;   // one value, defined with the base structure's labels

/* generic position -> CA coordinate, for one chain of a loaded structure. Built by walking the
   structure once rather than by running a selection per position: a receptor has ~300 numbered
   positions and that would be 300 selection parses. */
function caByPosition(structure, rows, chain) {
  const want = new Map();                       // "chain:resno" -> generic position
  for (const r of rows) {
    if (chain && r.c !== chain) continue;
    want.set(r.c + ":" + r.n, r.p);
  }
  const out = new Map();
  structure.eachAtom(a => {
    if (a.atomname !== "CA") return;
    const p = want.get(a.chainname + ":" + a.resno);
    // A position resolved twice - altloc, or a chain repeated in the asymmetric unit - keeps its
    // first occurrence, so both structures resolve it the same deterministic way.
    if (p && !out.has(p)) out.set(p, [a.x, a.y, a.z]);
  });
  return out;
}

function dominantChain(rows) {
  const count = new Map();
  for (const r of rows) count.set(r.c, (count.get(r.c) || 0) + 1);
  let best = "", n = -1;
  for (const [c, v] of count) if (v > n) { best = c; n = v; }
  return best;
}

function rmsdOf(a, b) {
  let sum = 0;
  for (let i = 0; i < a.length; i += 3)
    sum += (a[i] - b[i]) ** 2 + (a[i+1] - b[i+1]) ** 2 + (a[i+2] - b[i+2]) ** 2;
  return Math.sqrt(sum / (a.length / 3));
}

/* The ligand of the overlaid structure, as an NGL selection. Its own metadata knows which residues
   those are; without this the overlay would show a bare receptor and the comparison a reader most
   often wants - two ligands in one pocket - would be the one thing missing. */
function ligandSelectionOf(meta) {
  const parts = [];
  for (const o of meta.observations || []) {
    const ls = o.ligand_selection;
    if (!ls || !(ls.residues || []).length) continue;
    if (ls.selection_kind === "polymer_segment") continue;   // whole chains would dwarf the scene
    parts.push(ls.residues.map(r => r[1] + ":" + r[0]).join(" or "));
  }
  return parts.length ? "(" + parts.join(" or ") + ") and hetero and not hydrogen" : null;
}

/* The side chains this structure's own ligand contacts. Without them an overlay is a ribbon and a
   ligand floating in it, and the question superposition is usually asked in order to answer - does
   the other receptor put the same residue against the same part of the ligand - has nothing on
   screen to answer it with. Its own contact list is used, not the base structure's: these are that
   receptor's contacts, and borrowing the base structure's residue numbers would draw the wrong ones. */
function contactSelectionOf(meta) {
  const residues = [];
  for (const o of meta.observations || [])
    for (const r of o.contact_receptor_residues || []) residues.push(r);
  if (!residues.length) return null;
  const seen = new Set(), parts = [];
  for (const [chain, seq] of residues) {
    const key = seq + ":" + chain;
    if (seen.has(key)) continue;
    seen.add(key); parts.push(key);
  }
  return "(" + parts.join(" or ") + ") and not hydrogen and sidechainAttached";
}

/* The contacting residues as a plain residue selection - no `sidechainAttached` - which is what the
   interaction representation needs on both sides of the line. */
function contactResiduesOf(meta) {
  const seen = new Set();
  for (const o of meta.observations || [])
    for (const [chain, seq] of o.contact_receptor_residues || []) seen.add(seq + ":" + chain);
  return seen.size ? [...seen].join(" or ") : null;
}

/* Labels for the contacting residues, in the generic numbering this structure was aligned on. The
   base structure builds these from its observation details; here the numbering table already holds
   the one-letter code and the position, so the same label falls out of the rows without needing the
   viewer's own naming path. */
function contactLabelText(entry) {
  const wanted = new Map();
  const named = namedResidueKeys(entry);
  const contacts = new Set();
  for (const o of entry.meta.observations || [])
    for (const [chain, seq] of o.contact_receptor_residues || []) contacts.add(seq + ":" + chain);
  for (const r of entry.rows) {
    if (!contacts.has(r.n + ":" + r.c)) continue;
    // Named by the selection's own label; a second one on the same CA was two tags stacked.
    if (named.has(residueKey(r.c, r.n))) continue;
    wanted.set(r.c + ":" + r.n, r.a + r.p);
  }
  const text = {}, keys = [];
  if (!wanted.size || !window.NGL) return { text, sele: null };
  try {
    entry.comp.structure.eachAtom(a => {
      const label = wanted.get(a.chainname + ":" + a.resno);
      if (label) { text[a.index] = label; keys.push(a.resno + ":" + a.chainname); }
    }, new window.NGL.Selection(".CA"));
  } catch (e) {}
  return { text, sele: keys.length ? keys.join(" or ") : null };
}

/* Draws one overlay from its layer state. Called on load and again whenever a layer is toggled or
   measurement mode changes the form the atoms are drawn in, so there is one description of what an
   overlay looks like rather than one per entry point. */
function paintOverlay(entry) {
  const { comp, colour } = entry;
  try { comp.removeAllRepresentations(); } catch (e) {}
  /* One colour for the whole structure so it reads as one object against the base structure's green
     and against the other overlays - but on the atomistic layers the colour is carried by carbon
     and the heteroatoms keep theirs, so nitrogen and oxygen stay identifiable in every ligand on
     screen. That is what the comparison is usually about. */
  const flat = { colorScheme: "uniform", colorValue: colour };
  /* Atoms in the scene's colour mode (scene.js): all in this structure's colour, or carbon in it with
     N, O and S in their element colours. Stick weights go through SCENE.weighted below. */
  const byElement = SCENE.colourParams("licorice", colour);
  const measuring = V.isMeasuring();
  const W = (type, params) => SCENE.weighted(type, params, measuring);
  /* The same reason the base structure switches: licorice draws bonds and no atom centres, so in
     measurement mode there is often nothing to aim at. An overlay left in licorice while the base
     structure gained spheres was the half of the scene that could not be measured. */
  const atomType = V.isMeasuring() ? "ball+stick" : "licorice";
  const atomExtra = V.isMeasuring() ? { aspectRatio: 1.9, scale: 0.30 } : { radiusScale: 0.9 };
  if (entry.layers.cartoon)
    comp.addRepresentation("cartoon", W("cartoon", Object.assign({
      sele: entry.chain ? ":" + entry.chain : "polymer", opacity: 0.85, side: "front" },
      entry.local && entry.layers.displacement ? displacementColouring(entry) : flat)));
  /* "Show only the selection" drops the base structure's contact side chains; an overlay that kept
     drawing its own left the reader with half a pocket hidden and half still there. */
  const focus = V.isFocusSelection();
  const contacts = entry.local ? localContactSelection(entry) : contactSelectionOf(entry.meta);
  if (entry.layers.sidechains && contacts && !focus)
    comp.addRepresentation(atomType, W(atomType, Object.assign({ sele: contacts, opacity: 0.95 },
      atomExtra, byElement)));
  const lig = entry.local ? localLigandSelection(entry) : ligandSelectionOf(entry.meta);
  if (entry.layers.ligand && lig)
    comp.addRepresentation("ball+stick", W("ball+stick", Object.assign({
      sele: lig, aspectRatio: 1.6, radiusScale: 1.1 }, byElement)));
  // In focus mode, only from this structure's focused residues (picked, motif or marked positions).
  const focusKeys = focus ? [...new Set([...entry.selected, ...motifResidueKeys(entry)])] : null;
  // On exactly when some interaction type is chosen for this structure (scene.js).
  entry.layers.interactions = SCENE.hasContactTypes(entry.pdb);
  if (entry.layers.interactions && (!focus || focusKeys.length)) {
    const cr = focus ? focusKeys.join(" or ")
      : entry.local ? localContactResidues(entry) : contactResiduesOf(entry.meta);
    /* Both sides parenthesised. Unbracketed, `a or b or (c) and hetero and not hydrogen` is at the
       mercy of the selection language's precedence, and the reading that binds `and` across the
       whole disjunction leaves only hetero atoms selected - no receptor side, so no contacts. */
    if (cr && lig) {
      const params = { sele: "(" + cr + ") or (" + lig + ")", maxHbondDist: 3.6,
        maxHydrophobicDist: 4.2, maxPiStackingDist: 5.5, labelVisible: !!entry.layers.distances,
        labelUnit: "angstrom", labelSize: 0.72 };
      // Split by interaction type exactly as the base structure is, so a hydrogen bond is the same
      // green and a hydrophobic contact the same mustard whichever structure it belongs to.
      V.addSplitContactsTo(comp, params, SCENE.contactWanted(entry.pdb));
    }
  }
  /* The two pocket surfaces, drawn with the base structure's own parameters so a surface means the
     same thing whichever structure carries it - except for the receptor surface, which takes this
     overlay's colour rather than grey. Two grey surfaces from two structures in one pocket cannot be
     told apart, and telling them apart is the whole reason both are on screen. */
  if (entry.layers.surfaceReceptor) {
    const cr = entry.local ? localContactResidues(entry) : contactResiduesOf(entry.meta);
    if (cr) comp.addRepresentation("surface", { sele: "(" + cr + ") and protein",
      opacity: 0.28, colorScheme: "uniform", colorValue: colour });
  }
  if (entry.layers.surfaceLigand && lig)
    comp.addRepresentation("surface", { sele: lig, opacity: 0.34,
      colorScheme: "uniform", colorValue: colour });
  if (entry.layers.labels) {
    const { text, sele } = entry.local ? localLabelText(entry) : contactLabelText(entry);
    /* Restricted to the atoms the text map actually covers, the way the base structure does it.
       Handing NGL every CA in the chain while the map holds twenty-three of them leaves the rest
       with no text, and the buffer it builds from that draws nothing at all. */
    if (sele) comp.addRepresentation("label", {
      sele: "(" + sele + ") and .CA", labelType: "text", labelText: text, color: hex(colour),
      backgroundColor: LABEL_BACKGROUND, backgroundOpacity: 0.8,
      showBackground: true, fixedSize: false, labelSize: 2.2, radius: 0.8, zOffset: 2 });
  }
  /* Residues picked from the whole-receptor list while this structure was the active one, plus the
     residues the motif shortcuts currently ask for, resolved against *this* structure's numbering.
     Drawn and labelled here rather than on the base component, which is the whole point: a position
     outside the pocket of the *other* receptor is what superposition was opened to look at. */
  const picked = namedResidueKeys(entry);
  if (picked.size) {
    const sele = [...picked].join(" or ");
    /* Drawn as the base structure draws the same thing - ball+stick over the whole residue, not
       licorice over `sidechainAttached` - so the two answer a motif chip identically. Restricted to
       the side chain, an overlay showed no backbone where the base structure showed one, and the
       pair read as two different measurements of the same position. */
    comp.addRepresentation("ball+stick", W("ball+stick", Object.assign({
      sele: "(" + sele + ") and not hydrogen",
      scale: 1.18, aspectRatio: 2.1, opacity: 1 }, byElement)));
    /* Named by generic position, as the base structure names its selection - "S2x63", not
       "SER101", which meant something only in this one deposition. A residue with no generic
       position falls back to its deposited name. */
    const byKey = new Map(entry.rows.map(r => [residueKey(r.c, r.n), r.a + r.p]));
    const labelText = {};
    try {
      comp.structure.eachAtom(a => {
        labelText[a.index] = byKey.get(residueKey(a.chainname, a.resno)) || (a.resname + a.resno);
      }, new window.NGL.Selection("(" + sele + ") and .CA"));
    } catch (e) {}
    comp.addRepresentation("label", {
      sele: "(" + sele + ") and .CA", labelType: "text", labelText,
      color: hex(colour), fixedSize: false, labelSize: 2.2, radius: 0.8, zOffset: 2,
      showBackground: true, backgroundColor: LABEL_BACKGROUND, backgroundOpacity: 0.8 });
  }
}

/* The motif shortcuts are one control over the whole scene. A motif is a set of generic positions,
   and this structure's own numbering table says which of its residues carry them - so the chip that
   draws 5x58 and 7x53 on the base receptor draws that receptor's 5x58 and 7x53 here, which is the
   comparison superposition was opened for. Resolved per structure rather than by borrowing the base
   structure's residue numbers, which belong to a different receptor. */
function motifResidueKeys(entry) {
  // The shortcuts can be limited to one structure, for a scene with several superposed.
  if (!V.motifScopeAllows(entry.pdb)) return [];
  const want = new Set();
  for (const id of V.selectedMotifIds()) {
    // A motif with no fixed position list cannot be resolved against a foreign numbering table.
    for (const p of V.motifPositions(id) || []) want.add(p);
  }
  // Positions marked on the base structure (the side panel's Focus field, or a motif query that
  // opened the viewer) are marked here too, on this structure's own residues at those positions.
  for (const p of V.queryPositionList()) want.add(p);
  if (!want.size) return [];
  return (entry.rows || [])
    .filter(r => (!entry.chain || r.c === entry.chain) && want.has(r.p))
    .map(r => residueKey(r.c, r.n));
}

/* Every residue the selection layer draws and names: picked one by one, part of a chosen motif, or at
   a marked position. The contact labels leave all of them out, as the base structure's do. */
function namedResidueKeys(entry) {
  return new Set([...entry.selected, ...motifResidueKeys(entry)]);
}

/* Residue picking on an overlay, keyed the way NGL selections are written so the set can be joined
   into one straight away. A residue number carrying an insertion code ("101A", as the residue tables
   write it) becomes NGL's "101^A"; written as "101A" it is not a residue selection at all. A blank
   chain name - an uploaded file with no chain identifiers - has nothing to select on, so the chain
   part is left out (such a file has one protein chain, or it is refused). */
function residueKey(chain, seq) {
  const m = /^(-?\d+)([A-Za-z])$/.exec(String(seq));
  const num = m ? m[1] + "^" + m[2] : String(seq);
  return String(chain) === "" ? num : num + ":" + String(chain);
}
export function toggleOverlayResidue(pdb, chain, seq) {
  const o = overlays.find(x => x.pdb === String(pdb || "").toUpperCase());
  if (!o) return false;
  const key = residueKey(chain, seq);
  if (o.selected.has(key)) o.selected.delete(key); else o.selected.add(key);
  paintOverlay(o);
  return o.selected.has(key);
}
/* The binding-site list for an overlay, so the side panel lists the active structure's own pocket
   rather than the base structure's: an atlas structure's contacts with their distances from its own
   observations (the closest when several list a residue), an upload's 5 Å contacts with its own
   numbering (starred where the mapping left a residue unnumbered, as on the labels). */
export function contactList(pdb) {
  const o = overlays.find(x => x.pdb === String(pdb || "").toUpperCase());
  if (!o) return [];
  const pos = new Map((o.rows || []).map(r => [r.c + ":" + r.n, r]));
  if (o.local) {
    const names = new Map();
    try {
      o.comp.structure.eachAtom(a => names.set((a.chainname || "") + ":" + a.resno + (a.inscode || ""), a.resname),
                                new window.NGL.Selection(".CA"));
    } catch (e) {}
    return o.local.contacts.map(([c, n]) => {
      const r = pos.get(c + ":" + n), name = names.get(c + ":" + n) || "";
      return { chain: c, seq: String(n), residue: name + n, distance: "",
               motif: r ? r.a + r.p : SA.oneLetter(name) + n + "*" };
    });
  }
  const best = new Map();
  for (const ob of (o.meta && o.meta.observations) || [])
    for (const d of ob.contact_receptor_details || []) {
      const k = d.auth_asym_id + ":" + d.auth_seq_id, dist = Number(d.min_distance_angstrom);
      if (!best.has(k) || dist < best.get(k).dist) best.set(k, { d, dist });
    }
  return [...best.values()].map(({ d, dist }) => ({
    chain: d.auth_asym_id, seq: String(d.auth_seq_id), residue: d.residue_name + d.auth_seq_id,
    distance: Number.isFinite(dist) ? dist.toFixed(1) + " Å" : "",
    motif: d.generic_position ? V.oneLetter(d.residue_name) + V.genericShort(d.generic_position)
                              : d.residue_name + d.auth_seq_id }));
}
export function isOverlayResidueSelected(pdb, chain, seq) {
  const o = overlays.find(x => x.pdb === String(pdb || "").toUpperCase());
  return !!(o && o.selected.has(residueKey(chain, seq)));
}
export function overlaySelectionSize(pdb) {
  const o = overlays.find(x => x.pdb === String(pdb || "").toUpperCase());
  return o ? o.selected.size : 0;
}
export function clearOverlaySelection(pdb) {
  const o = overlays.find(x => x.pdb === String(pdb || "").toUpperCase());
  if (!o || !o.selected.size) return false;
  o.selected.clear(); paintOverlay(o); return true;
}
/* The overlay's whole-receptor list, grouped into helices exactly as the base structure's is. */
export function segmentsOf(pdb) {
  const o = overlays.find(x => x.pdb === String(pdb || "").toUpperCase());
  if (!o) return [];
  const contacts = new Set();
  if (o.local) for (const [c, n] of o.local.contacts) contacts.add(String(n) + ":" + c);
  else for (const ob of o.meta.observations || [])
    for (const [c, seq] of ob.contact_receptor_residues || []) contacts.add(String(seq) + ":" + c);
  return V.segmentRows(o.rows, o.chain, contacts);
}

/* Frames the camera on one overlay, which is how the switcher answers "where is this structure". */
export function frameOverlay(pdb) {
  const o = overlays.find(x => x.pdb === String(pdb || "").toUpperCase());
  if (!o) return false;
  try { o.comp.autoView(o.chain ? ":" + o.chain : "polymer", 400); return true; }
  catch (e) { return false; }
}

/* Which layers an overlay is showing, and the switch for one of them. The panel drives these for
   whichever structure is active, so the toggles mean the same thing whatever is selected. */
export function layerState(pdb) {
  const o = overlays.find(x => x.pdb === String(pdb || "").toUpperCase());
  return o ? Object.assign({}, o.layers) : null;
}
export function setLayer(pdb, name, on) {
  const o = overlays.find(x => x.pdb === String(pdb || "").toUpperCase());
  if (!o || !(name in o.layers)) return false;
  o.layers[name] = !!on;
  paintOverlay(o);
  if (name === "displacement") syncBaseCoat();
  return true;
}
/* Redraws every overlay in the form the current measurement mode calls for. */
export function refreshStyle() { for (const o of overlays) paintOverlay(o); }

/* Overlay visibility, for the scene menu's row switch: the component only. Its fit, RMSD,
   displacement and exports do not change, and its layer switches keep their state. */
export function setVisible(pdb, on) {
  const o = overlays.find(x => x.pdb === String(pdb || "").toUpperCase());
  if (!o) return false;
  try { o.comp.setVisibility(!!on); } catch (e) { return false; }
  return true;
}
/* Whether an overlay has anything to draw on a layer - the one source the scene menu reads, so a cell
   is never offered on for a layer that draws nothing. An atlas overlay has a ligand if its metadata
   names one, and contact residues if its observations list them; an upload has a ligand only if the
   reader chose hetero groups, and side chains if it has contacts or the reference pocket. */
export function layerAvailable(pdb, layer) {
  const o = overlays.find(x => x.pdb === String(pdb || "").toUpperCase());
  if (!o) return false;
  if (layer === "cartoon") return true;
  let lig, contacts;
  if (o.local) { lig = o.local.heteroAtoms.length > 0; contacts = o.local.contacts.length > 0; }
  else { lig = !!ligandSelectionOf(o.meta); contacts = !!contactResiduesOf(o.meta); }
  if (layer === "ligand") return lig;
  if (layer === "interactions" || layer === "distances") return lig && contacts;
  if (layer === "surfaceLigand") return lig;
  return contacts;                         // side chains, labels
}
export function componentOf(pdb) {
  const o = overlays.find(x => x.pdb === String(pdb || "").toUpperCase());
  return o ? o.comp : null;
}
export function isVisible(pdb) {
  const o = overlays.find(x => x.pdb === String(pdb || "").toUpperCase());
  return o ? o.comp.visible !== false : false;
}
/* A change of colour mode or stick weight redraws the whole scene. Registered once, at load. */
SCENE.onChange(() => V.repaintScene());
/* Pressing a motif shortcut has to reach the overlays, and the viewer module cannot import this one
   without closing a cycle, so the repaint is handed to it instead. Registered once, at load. */
V.registerOverlayRepaint(refreshStyle);

/* The numbering table an overlay was aligned on, so the panel can offer its positions the way it
   offers the base structure's. */
export function residueRowsOf(pdb) {
  const o = overlays.find(x => x.pdb === String(pdb || "").toUpperCase());
  return o ? o.rows : null;
}
export function chainOf(pdb) {
  const o = overlays.find(x => x.pdb === String(pdb || "").toUpperCase());
  return o ? o.chain : "";
}

export async function addOverlay(pdb, onStatus) {
  const NGL = window.NGL;
  const stage = LC.getStage();
  const base = V.baseComponent();
  const id = String(pdb || "").toUpperCase();
  const say = onStatus || (() => {});
  if (!NGL || !stage || !base) return { error: t("align_err_no_structure") };
  if (isOverlaid(id)) return { error: t("align_err_already", { pdb: id }) };
  if (id === V.basePdb()) return { error: t("align_err_self") };
  const scene = generation;

  say(t("align_loading", { pdb: id }));
  let baseRows, rows, meta;
  try {
    [baseRows, rows, meta] = await Promise.all([
      V.ensureBaseResidueRows(), loadReceptorResidues(id), loadBundleMeta(id)]);
  } catch (e) { return { error: errorMessage(e) }; }
  if (scene !== generation) return { stale: true };
  const mobileRows = (rows && rows.residues) || [];
  if (!baseRows.length) return { error: t("align_err_no_numbering", { pdb: V.basePdb() }) };
  if (!mobileRows.length) return { error: t("align_err_no_numbering", { pdb: id }) };

  let comp;
  try { comp = await stage.loadFile(bundleCifUrl(id), { ext: "cif" }); }
  catch (e) { return { error: t("err_bundle") }; }
  if (scene !== generation) { try { stage.removeComponent(comp); } catch (e) {} return { stale: true }; }

  const baseChain = V.receptorChain();
  const mobileChain = dominantChain(mobileRows);
  const refCA = caByPosition(base.structure, baseRows, baseChain);
  const mobCA = caByPosition(comp.structure, mobileRows, mobileChain);
  /* Sorted so the pairing is reproducible and independent of payload order - the two coordinate
     arrays have to be in corresponding order, and nothing downstream would notice if they were not. */
  const shared = [...refCA.keys()].filter(p => mobCA.has(p)).sort();
  if (shared.length < MIN_POSITIONS) {
    try { stage.removeComponent(comp); } catch (e) {}
    return { error: t("align_err_too_few", { n: shared.length, min: MIN_POSITIONS }) };
  }
  const ref = new Float32Array(shared.length * 3), mob = new Float32Array(shared.length * 3);
  shared.forEach((p, i) => {
    const a = refCA.get(p), b = mobCA.get(p);
    ref[i*3] = a[0]; ref[i*3+1] = a[1]; ref[i*3+2] = a[2];
    mob[i*3] = b[0]; mob[i*3+1] = b[1]; mob[i*3+2] = b[2];
  });
  try {
    new NGL.Superposition(mob, ref).transform(comp.structure);
    comp.structure.refreshPosition();
  } catch (e) {
    try { stage.removeComponent(comp); } catch (e2) {}
    return { error: t("align_err_failed") };
  }
  // Recomputed from the moved coordinates rather than taken from the fit, so the number reported
  // is a property of what is on screen.
  const moved = caByPosition(comp.structure, mobileRows, mobileChain);
  const after = new Float32Array(shared.length * 3);
  shared.forEach((p, i) => {
    const b = moved.get(p);
    after[i*3] = b[0]; after[i*3+1] = b[1]; after[i*3+2] = b[2];
  });
  const rmsd = rmsdOf(after, ref);

  const colour = COLOURS[overlays.length % COLOURS.length];
  try { comp.setName(id); comp.structure.name = id; } catch (e) {}
  comp.setVisibility(true);
  // The base structure goes uniform on the first overlay, not on every one.
  if (!overlays.length) V.setUniformColour(BASE_COLOUR);
  const entry = { pdb: id, comp, colour, rmsd, n: shared.length, chain: mobileChain,
    rows: mobileRows, meta,
    name: (meta.receptor_name || meta.receptor_entry_name || ""),
    // Same three layers the base structure's own toggles control, so the switcher can drive either.
    layers: { cartoon: true, sidechains: true, ligand: true,
              labels: true, interactions: false, distances: false,
              // Off until asked for, exactly as the base structure's are.
              surfaceReceptor: false, surfaceLigand: false },
    // Positions the reader has clicked in the whole-receptor list while this structure was active.
    selected: new Set() };
  overlays.push(entry);
  /* Handed to the viewer so an atom picked here is named by its generic position rather than by the
     deposited residue number of a receptor whose numbering means nothing to the rest of the atlas. */
  V.registerStructureTable(id, mobileRows);
  paintOverlay(entry);
  say("");
  return { pdb: id, colour, rmsd, n: shared.length,
           name: (meta.receptor_name || meta.receptor_entry_name || "") };
}

export function removeOverlay(pdb) {
  const id = String(pdb || "").toUpperCase();
  const i = overlays.findIndex(o => o.pdb === id);
  if (i < 0) return false;
  const stage = LC.getStage();
  try { if (stage) stage.removeComponent(overlays[i].comp); } catch (e) {}
  V.registerStructureTable(id, []);
  overlays.splice(i, 1);
  // Nothing left to tell apart, so the scene's ordinary colouring - element colours on the ligand,
  // the contact tint on the side chains - comes back.
  if (!overlays.length) { V.setUniformColour(null); baseColourNow = BASE_COLOUR; }
  else syncBaseCoat();                    // the structure removed may have been the one coloured by displacement
  return true;
}

export function clearOverlays() {
  const stage = LC.getStage();
  for (const o of overlays) { try { if (stage) stage.removeComponent(o.comp); } catch (e) {} }
  overlays.length = 0;
  V.forgetStructureTables();
  V.setUniformColour(null); baseColourNow = BASE_COLOUR;
}

/* Called when the base structure changes or the modal closes. The components belong to a stage that
   is about to be destroyed, so this only has to forget them. */
export function reset() { generation++; overlays.length = 0; }
/* Each scene has a number; reset() moves to the next. An add still waiting on the network when the
   viewer is reopened belongs to the scene being torn down: it checks the number after every wait and
   drops what it loaded rather than adding a component of a destroyed stage to the new scene. */
let generation = 0;

/* Frame everything on screen rather than the base structure alone, so adding an overlay that
   extends past the receptor does not leave it half out of view. */
export function frameAll() {
  const stage = LC.getStage();
  if (!stage) return false;
  try { stage.autoView(500); return true; } catch (e) { return false; }
}

/* ===================================================================== uploaded structures
 *
 * A structure from the reader's own computer - a model, a frame of a simulation - superposed the same
 * way: CA atoms of the generic positions the two share. Its generic numbers come from a sequence
 * alignment to the GPCRdb reference of the receptor the reader names (seqalign.js), not from a
 * structure-based mapping like the atlas's own, and every place that shows the result says which.
 *
 * The file never leaves this tab (local_structure.js). The overlay keeps the coordinates as loaded,
 * and every fit starts from them, so changing the fit set or the chain does not stack transforms.
 */
let localCounter = 0;

/* The pocket an apo upload is compared on: the generic positions the *base* structure's ligands
   contact, found on the upload by position. Named for what they are - the reference pocket - never as
   contacts of a ligand the upload does not have. */
function basePocketPositions() {
  const meta = V.meta_();
  const out = new Set();
  if (!meta) return out;
  const byKey = new Map((baseRowsCache || []).map(r => [r.c + ":" + r.n, r.p]));
  for (const o of meta.observations || [])
    for (const [c, n] of o.contact_receptor_residues || []) {
      const p = byKey.get(c + ":" + n);
      if (p) out.add(p);
    }
  return out;
}
let baseRowsCache = null;

/* The atoms of the hetero residues the reader chose, by residue identity (the residue index NGL gave
   them), never by residue name: a hetero group called ALA or MSE must not pull in the receptor's own
   residues of that name. */
function heteroAtomIndices(view, residueIndices) {
  const want = new Set(residueIndices), out = [];
  view.eachResidue(r => { if (want.has(r.index)) r.eachAtom(a => { out.push(a.index); }); });
  return out;
}

/* Receptor residues of the upload within 5 Å of the hetero groups the reader chose to show. */
function contactsOfHetero(view, chain, heteroAtoms) {
  if (!heteroAtoms.length) return [];
  const chosen = new Set(heteroAtoms), lig = [];
  view.eachAtom(a => {
    if (chosen.has(a.index) && String(a.element).toUpperCase() !== "H") lig.push([a.x, a.y, a.z]);
  });
  if (!lig.length) return [];
  const hits = new Map();
  view.eachResidue(r => {
    if ((r.chainname || "") !== chain) return;
    let near = false;
    r.eachAtom(a => {
      if (near || chosen.has(a.index) || String(a.element).toUpperCase() === "H") return;
      for (const [x, y, z] of lig)
        if ((a.x - x) ** 2 + (a.y - y) ** 2 + (a.z - z) ** 2 <= 25) { near = true; break; }
    });
    if (near) hits.set(r.chainname + ":" + r.resno + (r.inscode || ""),
                       [r.chainname || "", String(r.resno) + (r.inscode || "")]);
  });
  return [...hits.values()];
}

function localLigandSelection(entry) {
  const atoms = entry.local.heteroAtoms;
  return atoms.length ? "(@" + atoms.join(",") + ") and not hydrogen" : null;
}
function localContactResidues(entry) {
  const keys = entry.local.contacts.map(([c, n]) => residueKey(c, n));
  return keys.length ? keys.join(" or ") : null;
}
function localContactSelection(entry) {
  const r = localContactResidues(entry);
  return r ? "(" + r + ") and not hydrogen and sidechainAttached" : null;
}
/* A contacting residue the sequence mapping left without a generic number still has its side chain
   drawn, so it is labelled too - by its own residue and number, starred: "A222*". Unlabelled, a side
   chain in the pocket had no name at all, and the reader could not tell it from a labelling fault. */
function localLabelText(entry) {
  const wanted = new Map(), text = {}, keys = [];
  const named = namedResidueKeys(entry);
  const contacts = new Set(entry.local.contacts.map(([c, n]) => c + ":" + n));
  for (const r of entry.rows)
    if (contacts.has(r.c + ":" + r.n) && !named.has(residueKey(r.c, r.n)))
      wanted.set(r.c + ":" + r.n, r.a + r.p);
  if (!contacts.size || !window.NGL) return { text, sele: null };
  try {
    entry.comp.structure.eachAtom(a => {
      const n = String(a.resno) + (a.inscode || "");
      const k = (a.chainname || "") + ":" + n;
      let label = wanted.get(k);
      if (!label && contacts.has(k) && !named.has(residueKey(a.chainname || "", n)))
        label = SA.oneLetter(a.resname) + n + "*";
      if (label) { text[a.index] = label; keys.push(residueKey(a.chainname || "", n)); }
    }, new window.NGL.Selection(".CA"));
  } catch (e) {}
  return { text, sele: keys.length ? keys.join(" or ") : null };
}

/* CA displacement after the fit, in four bands. Blue for what stayed put, red for what moved; no green,
   because the reference structure is drawn green while overlays are on screen. Residues with no shared
   generic position are grey. The panel's legend lists the same bands with how many positions fall in
   each. */
export const DISPLACEMENT_BANDS = [
  { max: 1.5, colour: 0x2c7bb6 },        // < 1.5 Å
  { max: 3, colour: 0xabd9e9 },          // 1.5-3 Å
  { max: 6, colour: 0xfdae61 },          // 3-6 Å
  { max: Infinity, colour: 0xd7191c },   // >= 6 Å
];
export const DISPLACEMENT_UNSHARED = 0x8a8f98;
export function displacementBand(d) { return DISPLACEMENT_BANDS.findIndex(b => d < b.max); }
function displacementColouring(entry) {
  const byKey = new Map(entry.local.displacement.map(d => [d.chain + ":" + d.n, d.distance]));
  // One registered scheme per overlay, replaced on every repaint rather than accumulated.
  if (entry.local.schemeId) {
    try { window.NGL.ColormakerRegistry.removeScheme(entry.local.schemeId); } catch (e) {}
  }
  const scheme = entry.local.schemeId = window.NGL.ColormakerRegistry.addScheme(function () {
    this.atomColor = atom => {
      const d = byKey.get((atom.chainname || "") + ":" + atom.resno + (atom.inscode || ""));
      return d === undefined ? DISPLACEMENT_UNSHARED : DISPLACEMENT_BANDS[displacementBand(d)].colour;
    };
  });
  return { color: scheme };
}

/* generic position -> CA of an uploaded chain, keyed with the insertion code. */
function localCaByPosition(view, rows, chain) {
  const want = new Map(rows.filter(r => r.c === chain).map(r => [r.c + ":" + r.n, r.p]));
  const out = new Map();
  view.eachAtom(a => {
    if (a.atomname !== "CA") return;
    const p = want.get((a.chainname || "") + ":" + a.resno + (a.inscode || ""));
    if (p && !out.has(p)) out.set(p, [a.x, a.y, a.z]);
  });
  return out;
}

/* Reads and parses a file, and describes what it holds, without putting anything on screen. */
export async function prepareLocal(file) {
  const read = await LS.readFile(file);
  const { structure, models } = await LS.parse(read.text, read.format);
  return { fileName: read.name, format: read.format, compressed: read.compressed, structure, models };
}

/* The protein chains of one model, each mapped onto a reference, best first. */
/* The protein chains of one model, for identifying the receptor before any reference is chosen. */
export function localChains(prepared, modelIndex) {
  return LS.proteinChains(LS.modelView(prepared.structure, modelIndex), prepared.format);
}

/* Whether an uploaded chain is a structure the atlas already has (build_atlas_signatures.py). The
   signature - author number and residue at 1x50-7x50 - narrows the field to the structures of one
   receptor sharing a numbering. Numbered residues alone cannot tell those apart (8W1V numbers 257
   residues that are all in 2RH1, which numbers 256), so the decision rests on the fingerprint of every
   residue observed in the chain: a structure is proposed only when its fingerprint equals the upload
   chain's, every residue its table numbers is in the upload with the same number and residue, and all
   candidates passing both give the same numbering. Anything less is no proposal: a renumbered model,
   an MD frame with residues added or removed, or two different tables with one fingerprint. */
function expandNumbers(text) {
  const out = [];
  for (const part of String(text).split(",")) {
    const m = /^(-?\d+)-(-?\d+)$/.exec(part);
    if (m) { for (let v = Number(m[1]); v <= Number(m[2]); v++) out.push(String(v)); }
    else out.push(part);
  }
  return out;
}
function fnv1a(text) {
  let h = 0x811c9dc5;
  for (let i = 0; i < text.length; i++) { h ^= text.charCodeAt(i); h = Math.imul(h, 0x01000193) >>> 0; }
  return h.toString(16).padStart(8, "0");
}
function numberKey(n) {
  const m = /^(-?\d+)(.*)$/.exec(n);
  return m ? [Number(m[1]), m[2]] : [0, n];
}
/* The same fingerprint the build writes: count and FNV-1a of "number:one-letter", in number order. */
export function chainFingerprint(residues) {
  const items = residues.map(r => [String(r.resno) + (r.inscode || ""), SA.oneLetter(r.resname)]);
  items.sort((a, b) => { const x = numberKey(a[0]), y = numberKey(b[0]);
    return (x[0] - y[0]) || (x[1] < y[1] ? -1 : x[1] > y[1] ? 1 : 0); });
  return items.length + ":" + fnv1a(items.map(([n, a]) => n + ":" + a).join(","));
}
export function atlasMatch(prepared, modelIndex, chainName, mapping, signatures) {
  if (!signatures || !mapping || !mapping.rows) return null;
  const at = new Map(mapping.rows.map(r => [r.p, r]));
  const parts = [];
  let present = 0;
  for (const p of signatures.positions) {
    const r = at.get(p);
    if (r) { present++; parts.push(r.n + r.a); } else parts.push("-");
  }
  if (present < signatures.min_present) return null;
  const sig = parts.join("|");
  const chain = localChains(prepared, modelIndex).find(c => c.name === chainName);
  if (!chain) return null;
  const fp = chainFingerprint(chain.residues);
  const upload = new Map(chain.residues.map(r => [String(r.resno) + (r.inscode || ""), SA.oneLetter(r.resname)]));
  const fits = [];
  for (const [s, pdb, ch, entry, numbers, residues, observed] of signatures.chains) {
    if (s !== sig || entry !== mapping.reference || observed !== fp) continue;
    const ns = expandNumbers(numbers);
    if (ns.length !== residues.length) continue;
    if (ns.every((n, i) => upload.get(n) === residues[i]))
      fits.push({ pdb, chain: ch, count: ns.length, table: numbers + "/" + residues });
  }
  if (!fits.length) return null;
  // Two structures with one fingerprint but different tables would number the upload two ways.
  if (new Set(fits.map(f => f.table)).size > 1) return null;
  fits.sort((a, b) => a.pdb.localeCompare(b.pdb) || a.chain.localeCompare(b.chain));
  const { pdb, chain: ch, count } = fits[0];
  return { pdb, chain: ch, count, alternatives: fits.slice(1).map(f => f.pdb + ":" + f.chain) };
}

/* The upload numbered with an atlas structure's own (structure-based) residue table, instead of by
   sequence alignment: what superposing that structure by its PDB code uses. Offered only after
   atlasMatch; the per-residue mapping keeps the alignment's pairs and takes its positions from the
   table, so the export says, residue by residue, what changed. */
export function atlasMapping(mapping, table, atlas, uploadChain) {
  const mine = (table.residues || []).filter(r => r.c === atlas.chain);
  const byN = new Map(mine.map(r => [r.n, r]));
  const rows = mine.map(r => ({ c: uploadChain, n: r.n, p: r.p, a: r.a, s: r.s }));
  const entries = mapping.mapping.map(e => {
    const r = byN.get(String(e.residue.resno) + (e.residue.inscode || ""));
    const out = Object.assign({}, e, { position: r ? r.p : null, segment: r ? r.s : e.segment });
    delete out.dropped;
    if (!r) out.dropped = "not_numbered_in_atlas_structure";
    return out;
  });
  const tm = [...new Set(rows.map(r => r.s).filter(s => /^TM[1-7]$/.test(s || "")))].sort();
  return Object.assign({}, mapping, { rows, mapping: entries, mapped: rows.length, tm_helices: tm,
    numbering_method: "atlas_structure", atlas_structure: atlas.pdb + ":" + atlas.chain });
}
/* How an uploaded overlay was numbered, for its row and its exports. */
export function localNumbering(id) {
  const o = overlays.find(x => x.pdb === String(id || "").toUpperCase() && x.local);
  if (!o) return null;
  const m = o.local.mapping;
  return m.numbering_method === "atlas_structure"
    ? { method: "atlas_structure", structure: m.atlas_structure } : { method: "sequence", reference: o.local.reference };
}
function selectionText(L) {
  const s = L.identification || {};
  const pct = s.tm_identity != null ? ", TM identity " + (100 * s.tm_identity).toFixed(1) + "%" : "";
  const gen = s.mapped != null ? ", " + s.mapped + " generic positions" : "";
  return s.selection === "automatic" ? "identified automatically in the local catalogue" + pct + gen
    : s.selection === "chosen_from_candidates" ? "chosen by the reader from the local catalogue's candidates" + pct + gen
    : "typed by the reader";
}
function numberingText(L) {
  return L.mapping.numbering_method === "atlas_structure"
    ? "atlas structure-based mapping of " + L.mapping.atlas_structure + " (the upload matched it residue for residue)"
    : "sequence alignment to the GPCRdb reference (not the atlas structure-based mapping)";
}

const FIT_SETS = ["all", "tm", "motifs"];
export function localCandidates(prepared, modelIndex, reference) {
  const view = LS.modelView(prepared.structure, modelIndex);
  const chains = LS.proteinChains(view, prepared.format);
  const results = chains.filter(ch => ch.residues.length).map(ch => {
    let m;
    try { m = SA.mapChain(ch.residues, reference); }
    catch (e) { return { chain: ch.name, label: ch.label, error: e.code || "align_failed",
                         errorLength: e.length || ch.residues.length }; }
    return Object.assign(m, { chain: ch.name, label: ch.label, blank: ch.blank, segid: !!ch.segid,
      duplicates: ch.duplicates, assessment: SA.assess(m) });
  });
  const ok = results.filter(r => !r.error);
  const blankAmbiguous = chains.filter(c => c.blank).length > 0 && chains.length > 1;
  const protein = new Set();
  for (const ch of chains) for (const r of ch.residues) protein.add(r.index);
  return { view, chains: SA.rankChains(ok).concat(results.filter(r => r.error)), blankAmbiguous,
           hetero: LS.heteroGroups(view, protein) };
}

/* Fits the upload onto the base structure: restores the coordinates as loaded, pairs CA atoms by the
   generic positions both carry (all shared, or the 7TM helices only), and transforms the model's
   atoms. Returns the numbers the panel shows, or an error. */
function fitLocal(entry, baseRows, baseChain) {
  const base = V.baseComponent();
  LS.restoreCoordinates(entry.local.structure, entry.local.snapshot);
  const refCA = caByPosition(base.structure, baseRows, baseChain);
  const segOf = new Map(entry.rows.map(r => [r.p, r.s]));
  const allShared = [...refCA.keys()].filter(p => entry.local.mobCA0.has(p)).sort();
  /* Three fit sets: every shared position, the 7TM helices only, or the atlas's core motif positions
     (motif_catalogue.json all_positions). Too few shared positions is refused, never quietly replaced
     by another set. */
  const shared = entry.local.fitSet === "tm"
    ? allShared.filter(p => /^TM[1-7]$/.test(segOf.get(p) || ""))
    : entry.local.fitSet === "motifs"
      ? allShared.filter(p => (entry.local.motifPositions || []).includes(p)) : allShared;
  if (shared.length < MIN_POSITIONS)
    return { error: t(entry.local.fitSet === "motifs" ? "align_err_too_few_motifs" : "align_err_too_few",
                      { n: shared.length, min: MIN_POSITIONS }) };
  entry.local.fitPositions = shared;
  const ref = new Float32Array(shared.length * 3), mob = new Float32Array(shared.length * 3);
  shared.forEach((p, i) => {
    const a = refCA.get(p), b = entry.local.mobCA0.get(p);
    ref.set(a, i * 3); mob.set(b, i * 3);
  });
  try {
    new window.NGL.Superposition(mob, ref).transform(entry.local.view);
    entry.local.structure.refreshPosition();
  } catch (e) { return { error: t("align_err_failed") }; }
  const moved = localCaByPosition(entry.local.view, entry.rows, entry.chain);
  const after = new Float32Array(shared.length * 3);
  shared.forEach((p, i) => after.set(moved.get(p), i * 3));
  entry.rmsd = rmsdOf(after, ref);
  entry.n = shared.length;
  // Residual displacement at every shared position, whichever set carried the fit.
  const rowByP = new Map(entry.rows.filter(r => r.c === entry.chain).map(r => [r.p, r]));
  entry.local.displacement = allShared.map(p => {
    const a = refCA.get(p), b = moved.get(p), r = rowByP.get(p);
    return { position: p, segment: r.s, chain: r.c, n: r.n, aa: r.a,
             distance: Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]) };
  });
  entry.local.geometry = geometryFor(entry, baseRows, baseChain);
  return {};
}

/* The descriptive geometry metrics for the base structure and the upload, by the pipeline's rules. */
function geometryFor(entry, baseRows, baseChain) {
  const metrics = entry.local.metricDefs || [];
  if (!metrics.length) return null;
  const base = V.baseComponent();
  const baseByP = new Map(baseRows.filter(r => !baseChain || r.c === baseChain).map(r => [r.p, r]));
  const localByP = new Map(entry.rows.filter(r => r.c === entry.chain).map(r => [r.p, r]));
  const at = (structure, byP) => p => {
    const r = byP.get(p);
    if (!r) return null;
    const m = /^(-?\d+)([A-Za-z]?)$/.exec(String(r.n));
    return m ? LS.residueHeavyAtoms(structure, r.c, Number(m[1]), m[2]) : null;
  };
  return { base: GEO.distanceMetrics(metrics, at(base.structure, baseByP)),
           local: GEO.distanceMetrics(metrics, at(entry.local.view, localByP)) };
}

/* Puts a prepared upload on screen. choice: { modelIndex, chain, reference, mapping, fitSet,
   heteroNames: [resname...] (for display), heteroResidues: [NGL residue index...], metricDefs }. */
export async function addLocalOverlay(prepared, choice) {
  const stage = LC.getStage(), base = V.baseComponent();
  if (!window.NGL || !stage || !base) return { error: t("align_err_no_structure") };
  let baseRows;
  const scene = generation;
  try { baseRows = await V.ensureBaseResidueRows(); } catch (e) { return { error: errorMessage(e) }; }
  if (scene !== generation) return { stale: true };
  if (!baseRows.length) return { error: t("align_err_no_numbering", { pdb: V.basePdb() }) };
  baseRowsCache = baseRows;
  const view = LS.modelView(prepared.structure, choice.modelIndex);
  const rows = choice.mapping.rows;
  const id = "LOCAL-" + (++localCounter);
  const local = {
    source_kind: "local", fileName: prepared.fileName, format: prepared.format,
    structure: prepared.structure, view, modelIndex: choice.modelIndex, models: prepared.models,
    reference: choice.reference, mapping: choice.mapping,
    fitSet: FIT_SETS.includes(choice.fitSet) ? choice.fitSet : "all",
    motifPositions: (choice.motifPositions || []).slice(),
    identification: choice.identification || { selection: "typed" },
    hetero: new Set((choice.heteroNames || []).map(s => String(s).toUpperCase())),
    heteroAtoms: heteroAtomIndices(view, choice.heteroResidues || []),
    metricDefs: choice.metricDefs || [], snapshot: LS.snapshotCoordinates(prepared.structure),
    contacts: [], displacement: [], geometry: null, pocketFromBase: false,
  };
  local.mobCA0 = localCaByPosition(view, rows, choice.chain);
  const entry = { pdb: id, local, comp: null, colour: COLOURS[overlays.length % COLOURS.length],
    rmsd: NaN, n: 0, chain: choice.chain, rows, meta: { source_kind: "local", pdb_id: id },
    name: prepared.fileName,
    layers: { cartoon: true, sidechains: true, ligand: true, labels: true, interactions: false,
              distances: false, surfaceReceptor: false, surfaceLigand: false, displacement: false },
    selected: new Set() };
  const fit = fitLocal(entry, baseRows, V.receptorChain());
  if (fit.error) { LS.restoreCoordinates(prepared.structure, local.snapshot); return fit; }
  local.contacts = contactsOfHetero(view, choice.chain, local.heteroAtoms);
  if (!local.contacts.length) {
    // No ligand-like group chosen: the reference pocket, by generic position.
    const want = basePocketPositions();
    local.contacts = rows.filter(r => r.c === choice.chain && want.has(r.p)).map(r => [r.c, r.n]);
    local.pocketFromBase = local.contacts.length > 0;
  }
  let comp;
  try { comp = stage.addComponentFromObject(view); }
  catch (e) { LS.restoreCoordinates(prepared.structure, local.snapshot); return { error: t("align_err_failed") }; }
  entry.comp = comp;
  try { comp.setName(id); } catch (e) {}
  comp.setVisibility(true);
  if (!overlays.length) V.setUniformColour(BASE_COLOUR);
  overlays.push(entry);
  V.registerStructureTable(id, rows);
  paintOverlay(entry);
  return { pdb: id, colour: entry.colour, rmsd: entry.rmsd, n: entry.n, name: entry.name };
}

/* Re-fits an upload with another fit set, from the coordinates as loaded. */
export function setLocalFitSet(id, fitSet) {
  const o = overlays.find(x => x.pdb === String(id || "").toUpperCase() && x.local);
  if (!o || !baseRowsCache) return { error: t("align_err_failed") };
  const previous = o.local.fitSet;
  o.local.fitSet = FIT_SETS.includes(fitSet) ? fitSet : "all";
  const res = fitLocal(o, baseRowsCache, V.receptorChain());
  if (res.error) { o.local.fitSet = previous; fitLocal(o, baseRowsCache, V.receptorChain()); return res; }
  paintOverlay(o);
  return { rmsd: o.rmsd, n: o.n };
}

/* What the panel shows for an upload. */
export function localSummary(id) {
  const o = overlays.find(x => x.pdb === String(id || "").toUpperCase() && x.local);
  if (!o) return null;
  const L = o.local, m = L.mapping;
  const bySegment = new Map();
  for (const d of L.displacement) {
    const s = d.segment || "other";
    if (!bySegment.has(s)) bySegment.set(s, []);
    bySegment.get(s).push(d.distance);
  }
  return {
    id: o.pdb, fileName: L.fileName, model: L.modelIndex + 1, models: L.models, chain: o.chain,
    reference: L.reference, fitSet: L.fitSet, rmsd: o.rmsd, n: o.n,
    identity: m.identity, tmIdentity: m.tm_identity, compared: m.compared, tmCompared: m.tm_compared,
    aligned: m.aligned, mapped: m.mapped, helices: m.tm_helices,
    mutations: m.mutations, dropped: m.dropped_low_local_identity,
    status: SA.assess(m).status, pocketFromBase: L.pocketFromBase, hetero: [...L.hetero],
    top: L.displacement.slice().sort((a, b) => b.distance - a.distance).slice(0, 10),
    bands: DISPLACEMENT_BANDS.map((b, i) => ({ max: b.max, colour: b.colour,
      n: L.displacement.filter(d => displacementBand(d.distance) === i).length })),
    segments: [...bySegment].map(([s, v]) => ({ segment: s, mean: v.reduce((a, b) => a + b, 0) / v.length,
                                                n: v.length })),
    geometry: L.geometry,
    // Contacting residues with no generic number: drawn, and labelled with their own number and a star.
    unnumberedContacts: (() => {
      const numbered = new Set(o.rows.map(r => r.c + ":" + r.n));
      return L.contacts.filter(([c, n]) => !numbered.has(c + ":" + n)).map(([c, n]) => c + ":" + n);
    })(),
  };
}
export function isLocal(id) {
  return overlays.some(x => x.pdb === String(id || "").toUpperCase() && x.local);
}

/* CSV of the mapping and the displacements, built here and handed to the browser to save. Every
   field is quoted, so a file name or a residue name with a comma or a quote cannot break a row. */
export function localCsv(id) {
  const o = overlays.find(x => x.pdb === String(id || "").toUpperCase() && x.local);
  if (!o) return null;
  const L = o.local;
  const q = v => '"' + String(v ?? "").replace(/"/g, '""') + '"';
  const disp = new Map(L.displacement.map(d => [d.chain + ":" + d.n, d.distance]));
  const lines = [["local_id", "file", "model", "chain", "reference_receptor", "fit_set", "fit_rmsd_angstrom",
    "fit_positions", "residue", "residue_name", "reference_sequence_number", "reference_residue",
    "generic_position", "segment", "identical", "local_identity", "numbered", "reason_unnumbered",
    "ca_displacement_angstrom", "numbering_method", "tm_identity", "tm_pairs_compared",
    "whole_alignment_identity", "pairs_compared", "residues_unnumbered_low_local_identity",
    "fit_generic_positions", "reference_selection"].map(q).join(",")];
  for (const e of L.mapping.mapping) {
    const r = e.residue, key = r.chain + ":" + r.resno + (r.inscode || "");
    const numbered = !!e.position && e.aa !== "X" && !e.dropped;
    lines.push([o.pdb, L.fileName, L.modelIndex + 1, o.chain, L.reference, L.fitSet,
      o.rmsd.toFixed(3), o.n, String(r.resno) + (r.inscode || ""), r.resname, e.ref_sequence_number,
      e.ref_aa, numbered ? e.position : "", e.segment || "", e.identical ? "yes" : "no",
      e.local_identity.toFixed(2), numbered ? "yes" : "no",
      e.dropped || (!e.position ? "no_generic_number_at_reference_residue" : e.aa === "X" ? "unrecognised_residue" : ""),
      disp.has(key) ? disp.get(key).toFixed(3) : "",
      numberingText(L),
      L.mapping.tm_identity.toFixed(4), L.mapping.tm_compared, L.mapping.identity.toFixed(4),
      L.mapping.compared, L.mapping.dropped_low_local_identity,
      (L.fitPositions || []).join(" "), selectionText(L)].map(q).join(","));
  }
  return lines.join("\n") + "\n";
}

/* The superposed model as PDB text (pdbwrite.js; NGL's writer loses columns and insertion codes). */
export function localPdb(id) {
  const o = overlays.find(x => x.pdb === String(id || "").toUpperCase() && x.local);
  if (!o) return null;
  const atoms = [];
  o.local.view.eachAtom(a => {
    atoms.push({ hetero: !!a.hetero, name: a.atomname, element: a.element, altloc: a.altloc || "",
      resname: a.resname, chain: a.chainname || "", resno: a.resno, inscode: a.inscode || "",
      x: a.x, y: a.y, z: a.z, occupancy: a.occupancy, bfactor: a.bfactor });
  });
  return PW.writePdb(atoms, [
    "Superposed onto " + V.basePdb() + " in the Class A GPCR Atlas (in the browser; not uploaded).",
    "Source file " + o.local.fileName + ", model " + (o.local.modelIndex + 1) + ", receptor chain " + (o.chain || "(blank)") + ".",
    "Fit: CA atoms of " + o.n + " shared generic positions (" + (({ tm: "7TM helices only", motifs: "core motif positions" })[o.local.fitSet] || "all shared") + "), RMSD " + o.rmsd.toFixed(3) + " A.",
    // Ten positions a line: the writer keeps REMARK lines to 80 columns and would cut a long list.
    ...(o.local.fitSet === "motifs" ? (o.local.fitPositions || []).reduce((lines, p, i) => {
      if (i % 10 === 0) lines.push((i ? "  " : "Fit positions: ") + p); else lines[lines.length - 1] += " " + p;
      return lines; }, []) : []),
    o.local.mapping.numbering_method === "atlas_structure"
      ? "Generic numbers of this file: the atlas's structure-based mapping of " + o.local.mapping.atlas_structure +
        " (matched residue for residue); sequence identity to GPCRdb " + o.local.reference + " below."
      : "Generic numbers of this file: sequence alignment to GPCRdb " + o.local.reference + ".",
    // Short: the writer keeps REMARK lines to 80 columns.
    "Reference " + o.local.reference + ": " + (({ automatic: "identified automatically",
      chosen_from_candidates: "chosen from candidates" })[(o.local.identification || {}).selection] || "typed by the reader") +
      ((o.local.identification || {}).tm_identity != null
        ? " (TM " + (100 * o.local.identification.tm_identity).toFixed(1) + "%)" : "") + ".",
    "Identity " + (100 * o.local.mapping.tm_identity).toFixed(1) + "% over " + o.local.mapping.tm_compared +
      " TM pairs, " + (100 * o.local.mapping.identity).toFixed(1) + "% over " + o.local.mapping.compared +
      " aligned pairs; " + o.local.mapping.dropped_low_local_identity + " residues left unnumbered.",
  ]);
}

/* Read-only state for the browser tests (window.__atlas.overlays): what each overlay component holds,
   so a test can check that a multi-model upload put one model on screen and not three. */
export function overlayDiagnostics() {
  return overlays.map(o => {
    let models = 0, atoms = 0;
    let helix = 0;
    try { o.comp.structure.eachModel(() => { models++; }); atoms = o.comp.structure.atomCount;
          o.comp.structure.eachResidue(r => { if (r.sstruc === "h") helix++; }); } catch (e) {}
    return { id: o.pdb, local: !!o.local, atoms, models, helixResidues: helix, rmsd: o.rmsd, n: o.n, chain: o.chain,
             summary: o.local ? localSummary(o.pdb) : null,
             heteroAtoms: o.local ? o.local.heteroAtoms.length : null,
             contacts: o.local ? o.local.contacts.map(([c, n]) => c + ":" + n) : null };
  });
}
