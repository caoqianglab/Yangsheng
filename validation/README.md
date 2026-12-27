# Reproducing the response analyses

[Software](../README.md) · [Design](design.md) · [Marker and endpoint definitions](plan.txt) · [Secondary screen coverage](coverage.md) · [Secondary analyses](extensions.md)

The code reads published, already quantified measurements. Original archives and individual research records are not distributed here. Review the provider terms before retrieving files. The scripts expect approximately 809 MB of source files and additional local space for derived tables. Use a private research directory outside the source tree.

## Sources

| Archive | Material used | Reference |
| --- | --- | --- |
| [MYELOMICS](https://myelomics.com/) | Supplementary tables 1, 3, 6 and 10. Specimen linkage, two protein views, pharmacoscopy responses and the study inclusion table | [Kropivsek et al., Nature Cancer, 2023](https://doi.org/10.1038/s43018-023-00544-9) |
| [Broad PRISM Repurposing](https://depmap.org/repurposing/) | Primary and secondary HTS log fold changes, compound metadata and identity checks | [Corsello et al., Nature Cancer, 2020](https://doi.org/10.1038/s43018-019-0018-6) |
| [CCLE proteomics](https://gygi.hms.harvard.edu/publications/ccle.html) | Reporter measurements, sample-to-channel map and normalized protein abundance | [Nusinow et al., Cell, 2020](https://doi.org/10.1016/j.cell.2019.12.023) |
| [GSE9782](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE9782) | GPL96 expression and response annotation, with the two study 39 arms kept separate | [Mulligan et al., Blood, 2007](https://pubmed.ncbi.nlm.nih.gov/17185464/) |
| [GSE68871](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE68871) | GPL570 expression and recorded response order in a separate combination cohort | [Primary study, Oncotarget, 2015](https://pubmed.ncbi.nlm.nih.gov/26575327/) |

The [source manifest](sources.csv) gives the exact locations, expected byte counts and SHA-256 fingerprints. If a provider updates an archive or annotation file, a mismatch stops retrieval. Review the revision before using a different file.

## Run in order

The examples use sibling directories named `raw`, `derived` and `analysis`. Execute from the repository root in a Python 3.11 environment. The reference build used NumPy 2.4.6, SciPy 1.17.1 and openpyxl 3.1.5. Set OpenBLAS to a single thread for identical local numerical behaviour.

```bash
python -m pip install ".[validation]"
python -m unittest discover -s tests -v
python validation/fetch.py ../raw
python validation/fetch.py ../raw --verify
python validation/prepare.py ../raw ../derived
python validation/audit.py ../raw ../derived ../check.json
python validation/benchmark.py ../derived ../analysis --workers 2
python validation/stress.py ../raw ../derived ../analysis
python validation/transport.py ../raw ../derived ../analysis
python validation/comparisons.py ../derived ../analysis
```

With an existing local archive, omit the first download command. Use `--quick` with the benchmark for a smoke run in a separate directory. The quick settings are unsuitable for reproducing the resampling results. A full run uses seed 1729, 1,999 uncertainty draws, 999 response-profile permutations and five cycles of five folds. Additional controls use the independent fixed seeds in the scripts.

## Read the output

- `derived/zurich.csv` uses a single-agent anchor. Study flags identify 101 specimens, 70 subjects and 74 specimens with a matched protein measurement. Use `zurich_markers.csv` to fit the adjusted protein view and assess the corresponding CD138 view. `external.csv` supplies the expression cohorts.
- `derived/prism.csv` uses a primary-screen anchor. Response direction is already negated so a larger number means stronger sensitivity. The two secondary readouts share cell lines with the primary screen. `ccle_markers.csv` contains published abundance and two disjoint reporter summaries.
- `analysis/analyses.csv` indexes the five fits. Their ZIP archives contain aggregate tables, a frozen score and a report. Full JSON files, source tables and derived matrices contain study identifiers. Keep them local.
- `robustness.csv`, `linkage.csv`, `tissue.csv` and `comparator_trios.csv` examine the effect of specimen matching, reference selection and cell-line composition. A simulated change in linkage preserves the three response distributions.
- `protein_blocks.csv`, `peptide_agreement.csv` and `protein_projection.csv` examine the measurement layer. Reporter counts refer to distinct peptide keys. Cohorts matched at different support thresholds can differ in composition.
- For protein transfer into cell lines, the coordinate differences are rounded to 12 decimals before comparing pairs, matching the fold validation. This retains mathematical ties under floating-point projection. Clinical outcomes use the original discrete labels.
- `transport_sensitivity.csv` and `transport_resampling.csv` evaluate fixed score transfer. Secondary files cover within-study pooling, paired AUC comparisons and exploratory score-by-arm terms. Distinguish conditional intervals from results that also resample the training subjects.
- `check.json` compares raw-file measurements with separate SciPy calculations, the augmented least-squares solution for ridge fitting and the Mann–Whitney identity for binary concordance. It also records the change caused by averaging visits too early.

## Reference counts

| Quantity | Count |
| --- | ---: |
| Patient response units | 70 |
| Patient units with matched protein profiles | 55 |
| Cell lines with all three primary readings | 525 |
| Lines with paired primary and matched secondary readings | 347 |
| Lines with both response and protein information | 261 |
| Quantitative reporter rows inspected | 4,836,292 |
| Distinct keys in the restricted measurement panel | 746 |
| Evaluable GSE9782 expression records on one platform | 239 |
| Ordered outcomes in GSE68871 | 118 |

The archive retains all registered components, comparator endpoints and cohort groups. The source study definitions remain the authority for the biological interpretation of each assay.
