# Changelog

## Unreleased

### Release

- **0.2.0 is a full release.** It is no longer marked as a pre-release: the release metadata, the
  data sources page and the issue templates carry no open release steps, and the version in the
  data manifest and in exported files reads 0.2.0.

### Data

- **84 newer structures.** Structures released in the PDB that GPCRdb has not annotated yet are
  included when their receptor matches an atlas receptor by UniProt accession (2,173 structures in
  all). Their ligands are the ones the PDB entry names, shown with common names first and the
  chemical name in brackets; their binding-site classes follow their contacts. They carry no
  active/inactive state until GPCRdb assigns one. Two insect octopamine-receptor structures with no
  Class A counterpart in the atlas are not included.
- **Review queue closed.** Every review item - receptor identity, ligand identity, apo status,
  binding-site class, coordinate context - has been decided against the source records and the
  deposited coordinates; no observation is held out of pooled analyses for an open question.
- **7B6W** (alpha1B-adrenoceptor) now has its generic numbering, motifs and superposition: its
  receptor chain is deposited as "AAA", not the "A" the source names.
- The pocket-by-segment panel follows the ligands and apo calls shown on the structure page; it had
  read "ligand status unresolved" beside a drawn ligand in some structures.

### Viewer

- **The binding site opens upright.** The extracellular side is at the top and the transducer side
  at the bottom, and the ligand is seen from the side where the fewest receptor atoms are in the
  way. Reset returns to the same view.
- After a language change the ligand-class quick filter showed "All" while the list stayed
  filtered; it now shows the filter in use.

- **Tool rail.** Display, Contacts, Motifs, Measure, Surface, Superpose, Scene and Reset open one
  palette at a time, beside their button. The background (white by default) is set in Scene.
- **Waters and ions** in Contacts: hydrogen bonds, water bridges, metal coordination and ionic
  contacts of pocket waters and bundled ions.
- **Receptor dimer** in Display, where the biological assembly holds more than one copy of the
  receptor (92 structures with the second copy, plus those already carrying it). Display only:
  contacts and pooled analyses come from the copy the ligand is bound to.
- The ligand list names each ligand with its mode of action, and nothing where the source gives
  none. A structure opens on its ligand rather than on a lone ion listed beside it.
- Side chains, labels and cartoon keep the reader's choice when switching between ligands.
- A residue named by a picked position or a motif is no longer labelled again by the transducer or
  lipid layer. Measurements marked to keep stay when measuring is switched off.

- **Superpose your own structure.** The superposition panel takes a PDB or mmCIF file (gzip
  accepted; up to 25 MB, 250,000 atoms, 100 models) from the reader's computer - a model or a frame of a
  simulation - and fits it onto the structure on screen over the CA atoms of the generic positions the
  two share, as it does for atlas structures. All shared positions, or the 7TM helices only.
  - The file is read, parsed and kept only in the browser tab; nothing is sent, stored, or written to
    the address. Removing the overlay or closing the viewer releases it.
  - Its generic numbers come from a sequence alignment (BLOSUM62, affine gaps, free terminal overhangs)
    to the GPCRdb sequence of the receptor the reader names. A residue is numbered only where the
    alignment around it is evidently the receptor, so a fusion protein in ICL3 or at a terminus takes
    no generic number. On the 2,070 atlas structures the method agrees with the atlas's
    structure-based mapping at 99.89% of 527,026 positions; the differences sit at helix ends and
    engineered junctions. Identity over the TM helices gates the result: below 30% the chain is
    refused, below 90% the reader confirms it.
  - Force-field residue names (HSD, HIE, CYX, ...), segment IDs in place of chain IDs, insertion codes
    and multi-model files are read as such; each model is fitted on its own.
  - The panel reports the RMSD and the positions that carried it, the CA displacement left at each
    shared position (largest ten, per-segment means, optional colouring), and eight descriptive motif
    distances for both structures computed by the pipeline's own rules (checked against it on every
    atlas structure). No state label is derived. Hetero groups are listed unclassified; the reader
    picks any to show as ligand-like. Exports: the mapping and displacements (CSV) and the superposed
    model (PDB, written by the atlas so chain names over one character and insertion codes survive).
- Opening another structure while the viewer is open no longer leaves the previous structure's side
  panel usable during the load. A structure superposed from it in that window, or one still loading
  when the address changed, was dropped without a message; such an add is now refused or abandoned,
  and nothing from the previous scene reaches the new one.
- **A clearer superposition scene.** With anything superposed, every atom of a structure - carbon,
  nitrogen, oxygen, its ligand - is in that structure's colour, and sticks and cartoons are thinner
  than in the single-structure view, so two or three pockets on top of each other stay readable.
  Interaction lines keep their type colours throughout. While an upload is coloured by displacement,
  the reference is drawn light grey so the blue-to-red bands read against it.
- **One layer menu, over the canvas.** "Layers" lists the structures on screen; pointing at one (or
  clicking it) opens its layers beside it, as in a desktop molecular viewer - cartoon, side chains,
  labels, ligand and ligand style, protein-ligand / inter-helical / intra-helical interactions,
  distances, surfaces, and for the reference structure lipids and the transducer. A ticked layer
  changes on that structure at once, without making it the active one. "All structures" switches a
  layer on every structure that has it; "Show" hides a structure (the fit and every number
  unchanged); "Display" holds element colours (N, O, S). A layer a structure has nothing on is shown
  unavailable. The button is solid yellow and opens when pointed at. Keyboard: arrows, Enter/Space,
  Escape; on a narrow screen the layers replace the list. The side panel's layer buttons are gone;
  it keeps the actions.
- **No interactions until asked for.** A pocket opens without interaction lines; the reader turns on
  the kind they want. Distance text on the lines is a layer of its own (on for one structure, off in
  a superposition). Protein-ligand in the Layers menu is one control: pointed at, it opens the
  interaction types - hydrogen bond, ionic, hydrophobic, pi-stacking, cation-pi, halogen, metal and
  weak (C-H...O) hydrogen bond - and three presets (All, H-bond + ionic, None). A structure draws its
  protein-ligand lines exactly when a type is chosen for it, so nothing is ticked yet unseen; the row
  says off, All or how many types. Each structure has its own choice; under All structures it applies
  to all. NGL's contact types with the atlas's existing cut-offs (H-bond 3.6 A, hydrophobic 4.2 A,
  pi-stacking 5.5 A, the rest NGL's defaults).
- **Focus on.** A field in the side panel takes generic positions (6x51, or 6.51) and motif names
  (DRY, NPxxY, CWxP, PIF, ionic lock, sodium pocket, ...); confirmed, it marks them on every structure
  on screen - each at its own residues - hides the rest and moves the camera there. With
  protein-ligand interactions on, the focused residues' lines to the ligand stay (theirs only); they
  used to go with the rest.
- The view's own tools are on the canvas, bottom right: a sun / moon background switch, a snapshot and
  the 2D diagram. The "Active structure" strip is gone: the superposition list's rows make a structure
  active and carry its colour, with a caret so it reads as something to change.
- The binding-site list follows the active structure (an overlay's own residues and distances); a
  residue picked there is picked on that structure.
- The pocket is framed as a sphere around the shown ligand rather than a box around every ligand, so
  large pockets (8FX5, 30 contacts, two ligands) open close up; a residue clicked in the structure
  card's pocket opens the viewer on that residue.
- A single structure is drawn with lighter sticks (licorice x0.75, ball-and-stick x0.8), and
  measurement mode with thin ball-and-stick whose atoms stay a size that can be clicked.
- Smaller things: the structure card's evidence button reads "Sources"; the evidence table drops its
  "panel membership" column (the data keep it) and the "overlap with the panel's shared pocket" count; Tab fills the example in the motif query and in both
  PDB fields of the ligand search; the picked binding-site residue is readable in the dark theme; the
  superposition panel no longer says "No structure superposed yet".
- **An uploaded structure's receptor is identified, not assumed.** The reference used to default to the
  receptor on screen, so a beta2 file opened on GPR4 was refused and an M2 file on beta2 numbered
  poorly. It is now ranked against a local catalogue - every human Class A receptor GPCRdb lists
  (287; olfactory receptors are not included, orphans and receptors without atlas structures are)
  plus the atlas's receptors of every species (327 in all) - in a worker, so the page stays
  responsive, and nothing leaves the browser. The best match is chosen only when it clears the
  numbering's confidence gate (TM identity >= 90%, enough coverage, at least 12 generic positions
  reached) and stands at least two points clear of the next; for close paralogues or orthologues the first three are shown as cards (TM and
  whole identity, aligned pairs, helices, generic positions, whether the atlas has structures) and
  the reader chooses; with no confident match nothing is chosen. Any catalogue receptor can still be
  typed in, and a chain refused under it gets the better matches as one-click suggestions. Where a
  worker cannot run, the ranking runs on the page one alignment at a time. The CSV and the PDB header
  record how the reference was chosen (automatically, from the candidates, or typed).
- **An upload that is an atlas structure is recognised.** When the chain matches an atlas
  structure residue for residue (author number and residue at 1x50-7x50, then every numbered residue),
  that structure's structure-based numbering is offered beside the sequence-based one (which stays
  the default), with how many residues the two number differently; chosen, the fit is the same as
  superposing the structure by its PDB code. A renumbered model or MD frame is not taken for it.
- **Core motif positions as a fit set**, beside all shared positions and the 7TM helices: the atlas's
  21 core motif positions; fewer than 12 shared is refused, never replaced by another set. The
  positions used are written to the CSV and the PDB header.
- In an uploaded structure, pocket residues that take no generic number against the chosen reference
  are labelled with their own number and a star (A222*), and the details say how many there are -
  many usually means the reference receptor is not the uploaded one.
- GPCRdb reference sequences for the 247 receptors with residue tables are published
  (`global/receptor_reference/`), one small file per receptor, loaded only when a reader uploads.

### Fixes

- Residue selections with an insertion code were written in a form NGL does not read.
- The schema validator ignored `prefixItems` and `maxItems`; it now evaluates them.

- `d_3x50_6x34` was defined in the motif geometry configuration and published, but never computed:
  Phase 4 read atoms only at the 21 core motif positions, and 6x34 is not one, so it was null for all
  2,320 receptor instances. Phase 4 now reads the atoms of positions a geometry metric names without
  making them motif residues (motif residues are unchanged, byte for byte); the metric is computed for
  2,264 instances (678 on functional atoms, 1,586 on the heavy-atom fallback) and null for 56, where the
  receptor's mapping is unvalidated (24) or 6x34 is not mapped (32), as `d_3x50_6x30` is for the same 56.

## 0.2.0 — 2026-11-02

### Data

- **Universe refreshed from GPCRdb and the RCSB PDB (retrieved 2026-11-01).** 2,089 structures
  (733 added; 7XOX and 8ZFJ, withdrawn at RCSB, left), 12 major families, 2,128 ligand
  observations, 1,012 aggregation units. Every existing record was refreshed too, and the changes
  were reviewed field by field: preferred chain (58 structures), structural state (17), GPCRdb
  ligand function (124), ligand type (24), apo status (22), five viral receptor entry names.
- **GPCRdb renumbered its major families.** `ca-001-009` is Retinal receptors (formerly
  Sensory), `ca-001-010` Proton receptors (GPR4, GPR65, GPR68, GPR132), `ca-001-011` Orphan
  receptors and `ca-001-012` Other. The atlas follows the numbering, so an old link to
  `ca-001-010` now opens the Proton receptors.
- **Retinal isomers are measured.** GPCRdb now names every retinal all-trans; the isomer of each
  RET ligand is read from its own model (the dihedral about each polyene double bond).
- **Ions and cholesterol GPCRdb names as ligands are ligands.** Na+ (seven structures, the sodium
  site), Ca2+ (twelve), Mg2+ (one) and cholesterol (nine), each ion queued for review under
  OD-08; Ca2+ in the melanocortin receptors is recorded as the cofactor it is.
- **Curation carried and extended.** Site classes reviewed for the new structures (CCR4 and GPR61
  antagonists below the bundle, TG6-129 at EP4, the unpublished CysLT2 leukotriene models), CCR6
  and GPR4 antagonists recorded as allosteric, notes on inverse agonists bound to G-protein-coupled
  receptors. The label corrections made in 0.1.0-beta.2 now agree with GPCRdb's own labels.
- **Chemistry and affinity** cover 860 components; reported affinities for 26 of 857. Guide to
  Pharmacology now requires a registered API key, so the 280 components added in this release have
  no GtoPdb link yet; each says why.

### Fixes

- The review-gate overlay never reached the published site, so its review-gate view had nothing
  behind it. It is now built into the site; 353 open items, five observations excluded.
- A structure that left the universe stayed served from an earlier build.
- Following an old link to a retired family view (contacts, interfaces, motifs, compare) opened an
  empty page.
- The release metadata said the code licence was pending and that no DOI existed; it now carries
  the PolyForm Noncommercial licence and the concept DOI.
- GPCRdb's apo record was read as a ligand component: an unrelated chemical (APO) entered the
  chemistry, and 80 false "annotated component absent" source conflicts were recorded.
- Pre-release audit (2026-11-02), every GPCRdb row against the built site:
  - Structure-level curations were applied to every observation of a structure, so ligands GPCRdb
    added later took the curated label: cholesterol in 8IRU was shown as rotigotine and in 7XBX as
    the CX3CL1 fusion segment, the AT118-L nanobody in 8TH4 as losartan. Curations now name the
    observations they were made for, and a change in the source annotation stops the build.
    8QJ2 and 7UTZ no longer list one observation twice.
  - 8XXV and 9IYB were shown as apo with a note that no ligand was modelled; their coordinates hold
    indomethacin and PGD2. Both are listed now.
  - The motif search held the August universe (1,357 structures); it is built with the site now
    (2,088; 7B6W has no motif residues because its receptor chain carries no UniProt mapping).
  - Observations on a receptor whose generic-numbering route never validated (9JEA and seven
    others) were published as generic-eligible; they are excluded from aggregation and now say so.
  - Owner decisions: the chemokine–CCR5 fusions 7F1Q, 7F1R and 7F1T are tethered segments like
    7XBX and 8U1U (they were apo); structures whose title names a ligand that is not modelled stay
    apo with a note saying so; REGN7663 and pN162 follow GPCRdb's current function; the 8XXV
    phosphatidylinositol and the 7UTZ Z41 lipid follow GPCRdb as PAMs; CD4 in 6MEO and CD69 in
    8G94 are not ligands.
  - Resolution and release date are RCSB's deposited values (documented in DATA_PROVENANCE;
    seven real differences from GPCRdb in docs/RESOLUTION_SOURCE_DIFFERENCES.csv).

### Pipeline

- The repository rebuilds its own data again: code that produced the frozen data but was never
  tracked (curated author-number offsets, a shared helper, endpoint configuration, the Phase 1-4
  test suites) is restored, and `pipeline/run_pipeline.py` runs every phase in order offline.
- About sixty counts typed into checks (1358 structures, 727 units, ...) are read from the
  previous phase's freeze; provenance dates data by its retrieval, not by the run; the schema
  validator evaluates the keywords the schemas use; a fetch that fails for want of a network no
  longer passes as an empty answer.


### Viewer

- **Superposition.** A second structure — or a third — can be laid over the one on screen from
  the viewer's side panel. The fit is over the CA atoms of the generic-numbered positions the two
  structures share, so depositions of one receptor and structures of different receptors are the
  same operation; the panel reports the RMSD and how many positions carried it. Each structure in
  the scene takes one colour through its cartoon, side chains and ligand, with nitrogen, oxygen and
  sulfur keeping theirs, and residue labels carry the structure's colour in their text.
- **Active structure.** With something superposed, the panel's controls address whichever structure
  is selected in the strip at the top: its cartoon, side chains, ligand, contact labels, interaction
  lines, its pocket and ligand surfaces, and its own whole-receptor position list. Each structure's
  pocket surface takes that structure's colour, so two of them in one site can be told apart.
- **Measurement across structures.** Distances, angles and torsions can be taken between atoms of
  different superposed structures. Each atom is named by the generic position of the structure it
  belongs to, and the readout and the exported table name that structure.
- **Interaction types.** Interactions opens three layers that can be shown separately: the ligand's
  contacts with the receptor, the contacts between different transmembrane helices, and those within
  one helix. Hydrogen bonds are drawn in light green and hydrophobic contacts in mustard; the other
  types keep the viewer's existing colours. The helical layers are scoped to the residues on screen
  — the intra-helical one to each of them and four either side, the span an alpha helix bonds
  across — and include backbone hydrogen bonds, which are most of what holds a helix together. Both
  are off by default. Inter-helical contacts run through the interior of the bundle, where the
  cartoon ribbon hides them; turning the receptor cartoon off shows them.
- **2D interaction diagram.** The binding site can be downloaded as a flat figure. The ligand is
  drawn as a structure — rings as rings, at one bond length — surrounded by the residues it
  contacts, each labelled with its generic position above its deposited name and distance, filled by
  the segment it sits in, and sized by how close the contact is. Every contact line is drawn as what
  it is: salt bridge, hydrogen bond, weak hydrogen bond, π-stacking, cation-π, halogen bond, metal
  coordination, hydrophobic, or an untyped close approach, with a key naming the kinds that figure
  contains. PNG on click, SVG on shift-click.
- **One figure per superposition.** With structures superposed, each gets a panel of its own, laid
  out as a grid rather than a row so six of them stay legible. Every panel shares one scale and one
  orientation, and every residue leads with its generic position, so a position can be found in the
  same place with the same label in each panel whatever its deposited numbering. Each panel names
  its receptor, its ligand and whether that ligand is an agonist, an antagonist or an inverse
  agonist. A structure whose ligand is a peptide has no small molecule to draw and is left out.

### Browsing

- Arriving at a named structure — from the search box or a link out of another panel — leaves the
  filters describing it, so the receptor family and receptor it belongs to can be read beside the
  list rather than looked up.

## 0.1.0-beta.2 — 2026-08-12

### Browsing

- **Representative structures.** Repeat depositions of one receptor–ligand context can be
  reduced to a single entry: the β2-adrenoceptor with G1I in the active state is 81 separate
  PDB entries, A2A with ZMA is 31. The filter keeps the highest-resolution structure of each
  analysis unit, 725 across the atlas against 1,358 depositions.
- **Scaffolds.** Ligands can be filtered by Bemis–Murcko scaffold — the ring systems and the
  linkers between them, side chains removed. Computed, not named: no chemotype class is
  claimed. Of 389 distinct scaffolds, the 42 shared by two or more components are offered;
  347 components have a scaffold of their own and 82 have no ring.
- **Multi-ligand structures.** Where a structure holds several ligands, the one on display can
  be changed from the title, the side panel or the viewer itself, and each ligand copy now
  highlights separately.
- Filters are carried in the address bar, so a narrowed list can be sent to someone and
  survives a language change.

### Data corrections

- **8TF5.** The deposition holds twelve copies of oleic acid, all annotated as the canonical
  7TM pocket. Only chain A residue 1210 occupies the orthosteric position; the other eleven are
  structural lipids against the membrane face. The pocket for this structure changes from 86
  receptor residues to 22 (22 at 4.5 Å, 15 at 4.0 Å), and its contact count from 102 to 22.
  Any figure quoted from the previous release for 8TF5 should be re-taken.

### Attribution

- The chemical cross-reference sources are now stated correctly. GtoPdb, ChEMBL and PubChem
  **are** queried, and the release carries per component their identifier, link, retrieval date
  and, where one was found, the source's preferred compound name — 219 ChEMBL, 300 GtoPdb and
  484 PubChem names across 580 records. Whether carrying those names triggers the share-alike
  terms of ChEMBL (CC BY-SA 3.0) and GtoPdb contents (CC BY-SA 4.0) is an open question.
  Component name, formula and InChIKey come
  from the PDB Chemical Component Dictionary and are unaffected.

### Scientific position

- **Contact rule sensitivity is now measured.** Recomputing every observation at 4.0 Å and
  5.0 Å, the outer angstrom contributes 23–37% of the 5 Å residue set (median 29%) across the
  seventeen cells with at least eight observations, with the canonical pocket and the
  extracellular polymer interface within a few points of each other. The rule does not behave
  differently in kind between site classes; they differ in scale and ligand size. This is not a
  validation — there is no ground truth in the measurement. See
  `docs/CONTACT_RULE_SENSITIVITY.md`.
- The reference test against the primary literature is prepared and unfilled: 18 structures over
  6 cells in `curation/contact_rule_reference.csv`. Validation scope is otherwise unchanged from
  0.1.0-beta.1.
- Still **not curated**, and still no potency, affinity or functional pathway data.

## 0.1.0-beta.1 — 2026-08-05

First public pre-release.

### Contents

- 1,358 Class A GPCR structures across 11 GPCRdb major families
- 182,169 receptor–ligand contacts at 5 Å (4.0 and 4.5 Å also computed)
- 727 aggregation units with site-class-aware prevalence
- 8 core Class A motifs over 21 generic positions
- 3D viewing for every structure, Turkish and English, light and dark themes
- 11 self-contained offline family exports, published as release assets

### Scientific position

- **Not curated.** 189 review items await human decision; none is decided.
- **Review-gated pooled summaries.** Two observations are excluded because their unresolved
  review items can change site classification; 120 items were already excluded upstream, 34 have
  no effect, 33 are warnings. A blanket per-PDB rule would have removed 48 units instead of 2.
- **Validation scope is disclosed per family and site class.** Aminergic small-molecule pockets
  are reference-tested against nine structures; other families inherited the rule without a
  family-specific test; polymer interfaces use a descriptive shell.
- **No potency, affinity or functional pathway data.**

### Licensing

- Code: PolyForm Noncommercial 1.0.0
- Project-created data and content: CC BY-NC 4.0
- Coordinates: CC0 1.0 from RCSB PDB, ~92% of the distribution by size, unaffected by the above
- Both licence texts distributed unmodified; scope stated separately

### Known limitations

WebKit/Safari untested; no manual accessibility testing; 45 covalent-ligand entities produced no
review item at all; no DOI; single maintainer with no maintenance commitment beyond that.
