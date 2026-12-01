# Overlays: content the viewer bundles left out

A viewer bundle (`site/data/web/structures/<PDB>/viewer.cif`) carries the receptor and its ligands.
Auxiliary chains and the environment around them were kept only where the whole of them fitted the
450 kB budget in `pipeline/phase5/build_bundles.py`, so most cryo-EM complexes lost their G protein
and the lipids with it. The scripts here write that content as separate files beside the frozen
bundles, copied unchanged from the RCSB PDB entry (CC0) in the deposited frame the bundle uses, so
the viewer loads them without any transformation and only when a layer asks for them.

| script | writes | viewer layer |
|---|---|---|
| `build_lipid_overlay.py` | `overlay/structures/<PDB>/lipids.cif`, `overlay/lipids_index.json` | *Lipids* |
| `build_transducer_overlay.py` | `overlay/structures/<PDB>/transducer.cif.gz`, `overlay/transducer_index.json` | *Transducer* |
| `build_receptor_copies.py` | `overlay/receptor_copies.json` | structure page note, *Receptor oligomer* |

The first two download each entry once into `data/cache/coordinates/` (the cache `build_bundles.py` reads)
and record the source file's SHA-256 and the selection rule in their index.

All three read and write the published tree (`site/data/web`) by default. For a build, run them on
the build's own tree before the second Phase 5 pass places them in the site (`pipeline/run_pipeline.py`):

```bash
python3 pipeline/overlays/build_lipid_overlay.py --web data/web
python3 pipeline/overlays/build_transducer_overlay.py --web data/web
python3 pipeline/overlays/build_receptor_copies.py --web data/web
```

They query RCSB on every run, which is why they stay outside the offline pipeline sequence.

## Lipids

Membrane lipids and detergents (component reference classes `membrane_lipid`, `detergent`) with a
heavy atom within 6 Å of the receptor, never a component the structure counts as its ligand. This is
interim: `build_bundles.py` puts these lipids into the bundles from the next full build. Details and
the review that preceded it: `curation/lipid_review/README.md`.

## Transducers

G protein and arrestin chains: the polymer entities `config/polymer_role_reference.json` classes as
`transducer_component` (curated UniProt accession first, then description pattern), so Gα, Gβ, Gγ,
mini-G constructs and arrestins. Nanobodies, scFv16 and Fab fragments are excluded by the reference's
antibody patterns; fusion partners (BRIL, T4 lysozyme) and receptor copies are not transducers and
are never selected.

Each file holds the backbone (N, CA, C, O) of every transducer residue - what a cartoon is drawn from -
and the whole residue wherever a heavy atom is within 8 Å of a receptor heavy atom, so the interface
can be read and measured atom by atom. Files are gzip-compressed (NGL decompresses them on load);
the index gives, per structure, each chain's subunit (`G alpha`, `G beta`, `G gamma`, `arrestin`)
and description, the number of interface residues and the file size. Where the bundle holds more than
one receptor copy, `receptor_chain` names the copy the transducer is bound to; the viewer draws that
copy when no ligand chooses one (9VPM and 9VPN have their G protein on R, and Q was drawn).

Engineered and chimeric Gα chains often carry no transducer accession and a short name. The
reference's patterns include those found by the owner review of 2026-11-28 ("engineered G13",
"GNAS complex locus", "mini Gq", "Gaq", "Gq alpha", "Chimeric Gi protein": 8ZME, 9JCL, 9UK2, 9VUS,
9VV6, 9X3Z, 9X40), which the layer had shown as Gβγ alone.

The transducers stay out of the bundles by design: they would more than double most bundles, and
the file is fetched only when the layer is switched on.

## Receptor copies

The viewer draws one receptor chain. Where the PDB's first biological assembly holds two or more
copies of the receptor, the structure page says so and links to that assembly at RCSB. Receptor
chains are the bundle's receptor entities plus any entity carrying the receptor's UniProt accession
(taken from its entry name, so fusion partners on the receptor entity never count). Copies that are
only in the asymmetric unit are recorded under `asymmetric_unit_only` and not flagged.
