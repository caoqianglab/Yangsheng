# Yangsheng

**Peptide response analysis from matched assays to independent cohorts**

[**Download for Windows x64**](https://github.com/caoqianglab/Yangsheng/releases/latest/download/Yangsheng-Windows-x64.zip) &nbsp; · &nbsp; [Source](https://github.com/caoqianglab/Yangsheng/releases/latest/download/Yangsheng-Source.zip) &nbsp; · &nbsp; [User guide](docs/guide.md) &nbsp; · &nbsp; [Reproduce the analyses](validation/README.md) &nbsp; · &nbsp; [MIT license](LICENSE)

Drug screens often suggest that several compounds in a family track together. For biomarker research, the consequential question is whether the same specimens retain their order when the assay changes. Yangsheng separates the response shared by three peptide drugs from the two independent contrasts between them. It follows each coordinate through paired assays, protein measurements and clinical cohorts.

![Yangsheng home screen](docs/studio.png)

## Start a study

1. Download the [Windows ZIP](https://github.com/caoqianglab/Yangsheng/releases/latest/download/Yangsheng-Windows-x64.zip) and extract the entire folder. Keep `_internal` next to `Yangsheng.exe`.
2. Double-click **Yangsheng.exe**. The interface opens in the default browser and runs on this computer. Select **Explore example** for a generated teaching study. No account or API key is required.
3. Choose **Run analysis**. In **Response**, switch between two contrasts and a rotating three-dimensional view. Select a point to read the underlying measurements.
4. In **Persistence**, compare backgrounds for the same units. Inspect the profile overlap, the rank correlations and their paired intervals together.
5. In **Markers**, compare held-out predictions with a single-marker model. Assess a second measurement view with the weights fixed. **Transfer** reports external concordance and the measured share of the coefficient weight.
6. In **Results**, save the HTML summary, a ZIP of result tables, a frozen score or the complete project. To close the service, select the power icon and **End session**.

For a new analysis, start with a deidentified response table. Molecular and external tables are optional. The [file guide](docs/guide.md) describes both protein and peptide inputs.

## Why measure three coordinates?

![Matching, decomposition, paired response assessment and molecular transfer](docs/design.svg)

A and B define the first pair. C provides the third measurement. Yangsheng matches the original specimens before averaging repeated visits within each subject. It then projects the standardized measurements onto three orthogonal directions.

| Coordinate | Meaning | Evidence to inspect |
| --- | --- | --- |
| Shared response | Sensitivity across all three agents | Fraction of variation and its change after removing a reference median |
| Pair versus third | Relative response of A and B compared with C | Rank persistence on the same specimens and performance of a frozen marker score |
| Within pair | Difference between A and B | Sign, uncertainty and sensitivity to the chosen reference pair |

Rotating the reference pair redistributes the two contrast shares while the shared fraction stays fixed. A separate two-agent analysis preserves partial panels on their own matched samples.

![Interactive response map and variance partition for a synthetic teaching example](docs/response.png)

## Observed behaviour

In a reanalysis of the [MYELOMICS](https://myelomics.com/) response tables, the shared coordinate captured 72.7% of standardized variation among 70 people with plasma cell disorders. In [PRISM](https://depmap.org/repurposing/), the corresponding proportion was 70.0% across 525 cell lines. The example used bortezomib, ixazomib and carfilzomib in that order.

| Paired assessment | Matched units | Profile overlap | Shared rank correlation |
| --- | ---: | ---: | ---: |
| Single agents and the cyclophosphamide–dexamethasone background | 70 | 89.8% | 0.779 |
| Single agents and the dexamethasone–lenalidomide background | 70 | 89.9% | 0.796 |
| PRISM primary screen and five-position secondary summary | 347 | 90.2% | 0.214 |

The three comparisons have almost identical aggregate overlap. The correspondence between individual units differs sharply. Viewing both quantities distinguishes a stable population pattern from a stable ordering of the people or lines within it. The experiments concern different assays and populations. Full coverage rules, including the absent secondary measurement, are in the [validation guide](validation/README.md).

## Molecular prediction and cross-cohort analysis

- **Measurement checks.** Use wide abundance tables or normalized peptide measurements with opaque identifiers. Reproducible, disjoint peptide sets provide two views of protein abundance. Support thresholds are explicit.
- **Machine learning for drug discovery.** A ridge model learns three molecular projections. Every training fold learns its own feature eligibility, empirical scales, weights and single-feature comparator. Permutations move intact three-drug profiles between units.
- **Frozen scores.** The scoring file contains feature names and weights. New cohorts supply their own unlabelled marker ranks. Yangsheng reports the exact mapping, missing features, retained coefficient weight and outcome concordance. A transport analysis tests an association with a recorded endpoint. It does not assign a treatment.
- **Export.** A compact archive contains summary tables and a print-ready report. Selecting individual output adds per-unit coordinates and out-of-fold predictions. The complete project includes the original inputs.

## Optional model review

**API key** opens settings for DeepSeek, OpenAI, Ollama or LM Studio. For remote providers, paste a key and enter a model identifier. For local software, select an installed model on the displayed loopback port. The setting lasts for the current tab. A change of provider requires its own credentials.

**Results → Preview message** displays the exact question and statistical summaries. The request omits user-supplied names, feature labels and individual records. It is sent after separate approval. A model can suggest statistical checks linked to existing evidence identifiers. Its text cannot alter the calculations. Provider charges may apply.

## Run the source

Use Python 3.11 or later. The core depends on NumPy. From a terminal in the extracted source folder, run the following commands.

```bash
python -m pip install .
python -m yangsheng
```

For an offline teaching analysis in a new ZIP file, use the command below. The packaged Windows command line accepts the same options through `Yangsheng-CLI.exe`.

```bash
python -m yangsheng --demo --out example.zip
python -m unittest discover -s tests -v
```

See the [guide](docs/guide.md) for command-line analysis, frozen scores, interpretation, privacy and building the Windows distribution.

## Research use and attribution

Yangsheng supports retrospective quantitative research. Study data, treatment decisions and eligibility for secondary use remain with the investigator. The software and documentation are distributed under the [MIT license](LICENSE). Citation is welcome. The [citation file](CITATION.cff) identifies this software release. Use the original data providers’ terms and citations for the studies you analyse.
