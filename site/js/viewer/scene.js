/* How the viewer's scene is drawn: one colour mode and one stick weight for every structure on
 * screen, the base structure and each overlay alike.
 *
 * The colour mode applies only while something is superposed: viewer.js and align.js consult it where
 * they paint a structure in its own colour (the "uniform coat"), which is only ever true with an
 * overlay present. The stick weight applies to a single structure too, at a lighter factor, and to
 * measurement mode.
 *
 * Colour mode
 *   "structure" (default): every atom of a structure - carbon, nitrogen, oxygen, sulfur, its ligand -
 *   takes the structure's colour, so two pockets on top of each other read as two objects.
 *   "element": carbon keeps the structure's colour; nitrogen, oxygen and sulfur take their element
 *   colours, for reading what a contact is.
 *   Cartoons, surfaces and label text are in the structure's colour in both. Interaction lines keep
 *   their interaction-type colours in both (they are not atoms).
 *
 * Stick weight
 *   Thin by default, thinnest in a superposition, because two or three structures' side chains at full
 *   weight fill the pocket; a single structure is thinned less (THIN_SINGLE) and its cartoon is left
 *   as it is. The factors were checked against the NGL on the page: licorice radiusScale and
 *   ball+stick radiusScale scale the drawn radii (ball+stick's `scale` does nothing in this NGL);
 *   cartoon radiusScale changes the tube. (A "thick sticks" switch existed briefly and was removed at the
 *   reader's request: nobody wanted the heavy weights back.)
 *   Measurement mode draws ball+stick so atoms can be picked: thin bonds, with the atom spheres kept a
 *   clickable size relative to them (MEASURE; aspectRatio is the sphere-to-bond ratio).
 */
const state = { colourMode: "structure" };
const listeners = new Set();

export const THIN = Object.freeze({ licorice: 0.55, ballstick: 0.6, cartoonRadius: 0.6, cartoonOpacity: 0.6 });
export const THIN_SINGLE = Object.freeze({ licorice: 0.75, ballstick: 0.8 });
export const MEASURE = Object.freeze({ radiusScale: 0.5, aspectRatio: 2.6 });

export function colourMode() { return state.colourMode; }
export function setColourMode(mode) {
  const next = mode === "element" ? "element" : "structure";
  if (next === state.colourMode) return;
  state.colourMode = next; notify();
}
/* Protein-ligand interaction types, per structure on screen (keyed by its id: "2RH1", "LOCAL-1"). They
 * are the protein-ligand layer: a structure draws its protein-ligand lines exactly when at least one
 * type is chosen for it, so a type ticked is a type seen, and there is no separate on/off to disagree
 * with it. None are chosen when a scene opens. The names and criteria are NGL's own contact types,
 * drawn with the atlas's parameters (H-bond donor-acceptor 3.6 A, hydrophobic 4.2 A, pi-stacking
 * 5.5 A, the rest at NGL's defaults); nothing here claims equivalence with another tool's definitions.
 * A type left unticked is not drawn, and its distance text goes with it (each type is a
 * representation of its own). */
export const CONTACT_TYPES = Object.freeze([
  ["hbond", ["hydrogenBond"]], ["ionic", ["ionicInteraction"]], ["hydrophobic", ["hydrophobic"]],
  ["piStacking", ["piStacking"]], ["cationPi", ["cationPi"]], ["halogen", ["halogenBond"]],
  ["metal", ["metalCoordination"]], ["weakHbond", ["weakHydrogenBond"]]]);
export const CONTACT_PRESETS = Object.freeze({ hbond_ionic: ["hbond", "ionic"],
  all: CONTACT_TYPES.map(([k]) => k), none: [] });
const NO_TYPES = Object.freeze(new Set());
let contactTypes = new Map();           // structure id -> Set of type keys
const idKey = id => String(id || "").toUpperCase();
export function contactTypesOf(id) { return contactTypes.get(idKey(id)) || NO_TYPES; }
export function contactTypeOn(id, key) { return contactTypesOf(id).has(key); }
export function hasContactTypes(id) { return contactTypesOf(id).size > 0; }
export function setContactType(id, key, on) {
  if (!CONTACT_TYPES.some(([k]) => k === key)) return;
  const next = new Set(contactTypesOf(id));
  if (on) next.add(key); else next.delete(key);
  contactTypes.set(idKey(id), next);
  notify();
}
export function applyContactPreset(id, name) {
  if (!CONTACT_PRESETS[name]) return;
  contactTypes.set(idKey(id), new Set(CONTACT_PRESETS[name]));
  notify();
}
/* The NGL contact-type switches for one structure's protein-ligand lines: every type set explicitly,
   so nothing falls back to a library default. Water-mediated and backbone hydrogen bonds stay off. */
export function contactWanted(id) {
  const chosen = contactTypesOf(id);
  const w = { waterHydrogenBond: false, backboneHydrogenBond: false };
  for (const [key, types] of CONTACT_TYPES) for (const t of types) w[t] = chosen.has(key);
  return w;
}

/* Back to the defaults for a new viewer scene, silently: nothing is on screen to repaint yet, and a
   choice made in one scene (element colours, interaction types) is not carried into the next. */
export function reset() { state.colourMode = "structure"; contactTypes = new Map(); }
export function onChange(fn) { listeners.add(fn); return () => listeners.delete(fn); }
function notify() { for (const fn of listeners) { try { fn(); } catch (e) {} } }

const ATOMISTIC = new Set(["licorice", "ball+stick", "spacefill", "hyperball", "line", "point"]);
export function isAtomistic(type) { return ATOMISTIC.has(type); }

/* Colour parameters for one representation of a structure painted `coat`. */
export function colourParams(type, coat) {
  if (!isAtomistic(type)) return { color: coat };
  return state.colourMode === "element" ? { colorScheme: "element", colorValue: coat }
                                        : { colorScheme: "uniform", colorValue: coat };
}

/* The same representation at the scene's stick weight; `superposed` picks the superposition factors
   over the single-structure ones. Returns a new object; never mutates. */
export function weighted(type, params, measuring, superposed = true) {
  const f = superposed ? THIN : THIN_SINGLE;
  const p = Object.assign({}, params);
  if (type === "licorice") p.radiusScale = (p.radiusScale ?? 1) * f.licorice;
  else if (type === "ball+stick") {
    if (measuring) {                          // thin bonds, atoms still big enough to aim at
      p.radiusScale = (p.radiusScale ?? 1) * MEASURE.radiusScale;
      p.aspectRatio = Math.max(p.aspectRatio ?? 2, MEASURE.aspectRatio);
      return p;
    }
    p.radiusScale = (p.radiusScale ?? 1) * f.ballstick;
  } else if (type === "cartoon") {
    if (!superposed) return params;          // one structure: nothing behind its cartoon to see through
    p.radiusScale = (p.radiusScale ?? 1) * THIN.cartoonRadius;
    p.opacity = Math.min(p.opacity ?? 1, THIN.cartoonOpacity);
  }
  return p;
}

/* For tests: the state as a plain object. */
export function snapshot() {
  const types = {};
  for (const [id, set] of contactTypes) if (set.size) types[id] = [...set].sort();
  return Object.assign({ contactTypes: types }, state);
}
