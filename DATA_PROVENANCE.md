# Data provenance

Every field in this atlas traces to the URL it came from, and every request made during the build
was recorded with provider, endpoint, timestamp, HTTP status, response SHA-256, cache path and
retry count.

## Retrieval

| Source | Endpoint family | Retrieved |
|---|---|---|
| GPCRdb | Class A tree, receptor records, structure list, residue tables | 2026-11-01 |
| GPCRdb | receptor catalogue for uploaded structures: human Class A protein list, residue tables of the 80 receptors without atlas structures (`fetch_receptor_catalogue.py`; the atlas's 247 are read from the 2026-11-01 tables unchanged) | 2026-11-05 |
| RCSB Data API | entry metadata, entity inventory, `struct_conn`, assemblies, removed entries | 2026-11-01 |
| RCSB files | mmCIF coordinate files | 2026-11-01 |
| RCSB, UniChem, ChEMBL, PubChem, GtoPdb | chemical component records and identifiers | 2026-08-08 and 2026-11-01 |
| BindingDB | curated-article subset (release 202608) | 2026-08-15 |

Each record carries the date its response was retrieved, not the date of the run that read it from
the cache; for the 0.2.0 release every GPCRdb and RCSB record was fetched again on 2026-11-01.

UniProt accessions are **relayed through RCSB polymer entity records**; UniProt is not called by
the pipeline (the curated transducer and polymer-role tables record accessions checked at UniProt
by hand). ChEMBL, PubChem, UniChem and Guide to Pharmacology are queried only to resolve chemical
identifiers for cross-reference links; no activity value is taken from them. Guide to Pharmacology
has required a registered API key since 2026, so components first seen in 0.2.0 carry no GtoPdb
link and say why.

Where GPCRdb and RCSB both give a value, the atlas shows the **deposited value from RCSB**: the
resolution is RCSB `rcsb_entry_info.resolution_combined`, the release date RCSB's initial release
date. GPCRdb's own value is kept unchanged in the universe record (`gpcrdb_structure_record`). In
0.2.0 the two resolutions differ for 72 structures; 65 of those are GPCRdb rounding to two decimals,
and the seven real differences are listed in `docs/RESOLUTION_SOURCE_DIFFERENCES.csv`.

## What was computed here

- **Contacts** — exact minimum heavy-atom distance between receptor and ligand residues, computed
  from deposited coordinates. Hydrogens excluded. Altloc policy: blank, else highest occupancy,
  else alphabetical. Thresholds of 4.0, 4.5 and 5.0 Å are derived from the exact distance;
  nothing is rounded at generation time.
- **Generic numbering** — `auth_seq_id` → `label_seq_id` → UniProt position → GPCRdb generic
  number, through three candidate routes scored against observed residue identity with an 0.80
  agreement floor. Instances whose route never validated are excluded from generic aggregation.
- **Aggregation units** — receptor accession × species × normalized ligand identity × ligand form
  × binding-site class × structural state.
- **Motifs** — 8 core Class A motifs over 21 generic positions; residue identity measured, not
  assumed.
- **Structural state** — taken from the source annotation only. A transducer-bound structure is
  **not** relabelled active on that basis.

## Coordinate files

The shipped `viewer.cif` files are the deposited RCSB mmCIF **filtered to the 18 categories the
viewer requires**. No coordinate value is altered. They remain CC0 1.0 material.

## Reproducibility

Each phase is frozen with two hashes: `content_sha256` over the science, computed after stripping
an explicit list of volatile keys (timestamps, cache paths, retry counts, HTTP status), and
`package_sha256` over everything. A re-run can therefore prove the science did not change even
though the run did.

`pipeline/run_pipeline.py` runs every phase in order, each ending with its test suite and its
freeze, and reads every source from the cache unless asked to refresh. Run offline on the 0.1.0
caches it reproduced each freeze of that release, differing only by curation decisions recorded
since and by three RCSB revisions; the 0.2.0 data come from the same run after a refresh.

## Nothing is excluded silently

Records that fail a check are **flagged and kept**. A PDB identifier GPCRdb lists but RCSB does
not serve stays in the universe, flagged (0.1.0 had two; both were withdrawn at RCSB, GPCRdb
dropped them, and they left with 0.2.0). Merging the sources would have produced a cleaner count
and hidden the disagreement.

## Review gating

Public-beta pooled summaries apply an issue-specific review gate over the frozen Phase 4
contributions. **Contacts are not recomputed**; an eligibility mask is applied and the affected
units are re-summarised. The original Phase 4 value is preserved in every beta record and is
reachable in the interface through a labelled panel.
