# Class A GPCR Structure–Ligand Contact and Interface Atlas

**Class A GPCR Contact Atlas** — version `0.2.0`

Website: <https://karakayafm.github.io/class-a-gpcr-atlas/>

> **This atlas covers Class A GPCR structures, ligand–receptor contacts, polymer ligand interfaces and core structural motifs. It provides no functional pathway activity data and no potency data of its own; reported affinities are relayed for 26 of its 857 components, from the one BindingDB subset whose licence permits redistribution.**
>
> **Bu atlas, Class A GPCR yapılarını, ligand–reseptör temaslarını, polimer ligand arayüzlerini ve çekirdek yapısal motifleri kapsar. Kendine ait potens verisi ve fonksiyonel yolak aktivitesi verisi sunmaz; bildirilmiş afiniteler, lisansı yeniden dağıtıma izin veren tek BindingDB alt kümesinden, 857 bileşenin 26'sı için aktarılır.**

---

## What this atlas contains

An interactive atlas of **2,173** experimentally determined Class A (rhodopsin-like) GPCR
structures across **12** GPCRdb major families - the 2,089 GPCRdb lists and 84 released in the PDB that
GPCRdb has not annotated yet, matched to their receptor by UniProt accession - with:

- **55,887** receptor–ligand residue-pair contacts at 5 Å, computed as exact minimum heavy-atom
  distances from deposited coordinates (4.0 and 4.5 Å also available), summarised as **257,992**
  site-class-specific contact-prevalence records
- **1,013** aggregation units, each keyed by receptor accession × species × normalized ligand
  identity × ligand form × binding-site class × structural state
- Residue-level **GPCRdb generic numbering**, mapped through three candidate routes arbitrated
  against observed residue identity
- **8 core Class A motifs** defined by 21 generic positions, with residue identity measured
  rather than assumed
- 3D structure viewing for every entry - with waters and ions, membrane lipids, the transducer and,
  where the biological assembly holds one, the receptor dimer - Turkish and English interfaces, light
  and dark themes
- **Your own structure, superposed in the browser.** The viewer's superposition panel also takes a
  PDB or mmCIF file from your computer - a model (AlphaFold, Boltz, DynamicBind, ...) or a frame of a
  simulation - and fits it onto the atlas structure on screen by the generic positions the two share.
  The file is processed only in your browser tab and is not uploaded anywhere. Its generic numbers come
  from aligning its sequence to the GPCRdb sequence of the receptor you name, not from the
  structure-based mapping the atlas structures carry (on atlas structures the two agree at 99.9% of
  positions). The panel reports the fit, the CA displacement per position after it, and the descriptive
  motif geometry of both structures, and exports the mapping (CSV) and the superposed model (PDB).
- Per-family offline exports (published as release assets)

## What this atlas does NOT contain

This section is as important as the one above.

- **No potency data.** No IC50, EC50, Ki or any measured activity value of its own.
- **No affinity data of its own.** Reported affinities are relayed, with their source, for 26 of
  857 components from the BindingDB curated-article subset, the one whose licence permits
  redistribution.
- **No functional pathway activity.** `functional_pathway_evidence` is null on every structure
  record by design. ChEMBL, PubChem, UniChem and Guide to Pharmacology are queried only to
  resolve chemical identifiers for cross-reference links, never for an activity value.
- **Ligand role labels are not measured pharmacology.** Labels such as orthosteric, allosteric,
  positive or negative allosteric modulator are binding-mode classifications relayed from source
  annotations. They are not evidence of measured pharmacological activity.
- **No structure–activity relationships.**
- **Not a primary database.** It derives from GPCRdb and the RCSB PDB and replaces neither.

## How this was built

Developed by Fatih Karakaya, with AI assistance from OpenAI Codex and Anthropic's Claude Code.
Those tools wrote a substantial part of the pipeline code and the web interface, working to the
author's direction; commits carry a co-author trailer where that assistance was used.

The scientific requirements, the architectural decisions, the curation rules, the verification
of the data and the maintenance of the project are the author's own responsibility. No AI system
is an author of this work.

## Review status

Every review item the build raised - receptor identity, ligand identity, apo status, binding-site
class and coordinate context - has been decided by the author against the source records and the
deposited coordinates. No observation is held out of the pooled analyses for an open question.

## Scientific scope

| | |
|---|---:|
| Structures | 2,173 |
| Major families | 12 |
| Residue-pair contacts at 5 Å | 55,887 |
| Aggregation units | 1,013 |
| Core motifs | 8 |

### Major families

Aminergic, Peptide, Protein, Lipid, Melatonin, Nucleotide, Steroid, Alicarboxylic acid, Retinal,
Proton, Orphan, Other — read from the GPCRdb Class A tree at build time, never hard-coded. GPCRdb
renumbered its families in 2026: `ca-001-009` is now Retinal (formerly Sensory), `ca-001-010`
Proton receptors, `ca-001-011` Orphan and `ca-001-012` Other, and the atlas follows its numbering.

### Pocket versus polymer-interface distinction

A small-molecule 7TM pocket and a receptor–polymer interface are **different analysis objects and
never share a denominator**. This is the project's central methodological commitment. A 5 Å shell
around a 30-residue peptide is not the same object as a 5 Å shell around adrenaline, and the
atlas does not pool them.

### Review gating

Pooled summaries leave out any observation whose open review could change receptor identity, ligand
identity, site classification, coordinate context or aggregation eligibility; a question about
metadata alone removes nothing. With every item decided, nothing is currently left out.

### Validation-scope disclosure

**Contact-rule validation varies by family and site class.** The interface shows this on every
family card, in each family overview, and beside every contact number.

| Scope | Status |
|---|---|
| Aminergic small-molecule pocket | Reference-tested against **nine** aminergic small-molecule structures, and cross-checked against a frozen predecessor over 323 observations (2 discrepancies) |
| Other families, small-molecule pocket | **Transferred** from the aminergic workflow **without a family-specific reference test**. Independent human validation not completed. |
| Polymer interfaces | The 5 Å value is a **descriptive interface shell**, not a validated biological interface threshold. It is not pocket validation. |
| Covalent sites | The covalent bond is evidenced by deposited connectivity records; the surrounding 5 Å shell is **not** reference-tested. |

Details: `docs/CROSS_FAMILY_VALIDATION_DISCLOSURE.md`.

## Installation / local serving

No build step and no dependencies. The site is static files.

```bash
git clone https://github.com/karakayafm/class-a-gpcr-atlas.git
cd class-a-gpcr-atlas/site
python3 -m http.server 8801
# open http://localhost:8801/index.html
```

The pipeline is **Python ≥ 3.10, standard library only** — nothing to install.

## GitHub Pages website

<https://karakayafm.github.io/class-a-gpcr-atlas/>

## Offline family exports

Each of the 12 families is available as a self-contained export that runs with no network. They
are published as **release assets** rather than in the repository, because together they exceed
the size that belongs in a Git tree. Each carries its own licence and third-party notices.
Superposing your own structure needs the GPCRdb reference sequences, which the exports do not carry;
use the website or a local copy of the whole site for that.

## How to cite

Cite `10.5281/zenodo.21901790` together with the underlying data resources (RCSB PDB, GPCRdb,
UniProt). That DOI resolves to the most recent release; release 0.1.0-beta.2 is
`10.5281/zenodo.21901791` if you need to cite one exactly, and release 0.2.0 receives its own when
it is archived. `CITATION.cff` in the repository root
carries both.

## Licensing

- **Code** — PolyForm Noncommercial License 1.0.0 (`LICENSE`)
- **Project-created data and written content** — CC BY-NC 4.0 (`LICENSE-DATA`)
- **Scope, and what the project licences do *not* cover** — `LICENSE-NOTICE.md`,
  `LICENSE-SCOPE.json`
- **Third-party software** — `THIRD_PARTY_NOTICES.md`
- **Source data** — `SOURCE_DATA_LICENSES.md`

Both licence texts are distributed **unmodified**. Scope is stated separately, never inside them.

**Approximately 83% of this distribution by size is CC0 coordinate data from the RCSB PDB, which
the project licences do not cover.** GPCRdb-derived fields remain CC BY 4.0.

This is **source-available for noncommercial use**. It is **not** open source and not
OSI-approved. Commercial use requires separate written permission from the copyright holder.

## Data sources

| Source | Role | Licence as stated by the provider |
|---|---|---|
| [RCSB PDB](https://www.rcsb.org/) | coordinates, entry metadata, entity inventory | PDB archive files: CC0 1.0 |
| [GPCRdb](https://gpcrdb.org/) | taxonomy, receptor list, structure list, annotations | Data CC BY 4.0; code Apache 2.0 |
| [UniProt](https://www.uniprot.org/) | accessions relayed through RCSB records | CC BY 4.0 |
| [PDB Chemical Component Dictionary](https://www.wwpdb.org/data/ccd) | chemical components | part of the PDB archive |

GPCRdb and RCSB data retrieved 2026-11-01; structures GPCRdb has not annotated yet, 2026-11-30. See
`DATA_PROVENANCE.md`.

## Limitations

1. **Contact-rule validation is not uniform.** Eleven of twelve families inherited the 5 Å
   definition without a family-specific reference test.
2. **Polymer interfaces use a descriptive shell**, not a validated biological threshold.
3. **Structural state of the newest structures.** The 84 structures GPCRdb has not annotated yet
   carry no active/inactive state until it does.
4. **One GPU, two browsers.** Release 0.1.0-beta.2 was validated on NVIDIA hardware in Chromium
   and Firefox; for 0.2.0 the Chromium suite (41 checks) was repeated. WebKit/Safari is untested.
5. **No manual accessibility testing** with assistive technology has been performed. 67 automated
   checks passed for 0.1.0-beta.2; that is not a WCAG conformance claim.
6. **No maintenance commitment** beyond the single maintainer named below.

## Error reporting

- **Scientific data corrections and software bugs:** [GitHub Issues](https://github.com/karakayafm/class-a-gpcr-atlas/issues)
- **Security or data-integrity issues that should not be public:** edu.mfatih@gmail.com (see `SECURITY.md`)

Corrections are welcome and wanted. Every value links to its primary source so that any figure
can be checked against the deposition it came from.

## Maintainer

**Muhammed Fatih Karakaya** — Cancer Signaling Laboratory, Boğaziçi University
Contact: edu.mfatih@gmail.com

Copyright © 2026 Muhammed Fatih Karakaya.

## Acknowledgements

Developed as part of research conducted at the
[Cancer Signaling Laboratory](https://csl.bogazici.edu.tr/), Boğaziçi University.

Structural data from the RCSB PDB; receptor taxonomy and annotations from GPCRdb; 3D
visualisation by [NGL Viewer](https://github.com/nglviewer/ngl).
