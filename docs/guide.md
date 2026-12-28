# Yangsheng user guide

[Home](../README.md) · [Reproducibility](../validation/README.md) · [Releases](https://github.com/caoqianglab/Yangsheng/releases)

## A first study

Open the application and select **Explore example**. All names and numbers in this teaching project are synthetic. Select **Run analysis**. The reference set contains 108 specimens from 90 units. The first two backgrounds support the complete trio. The partial background has enough information for a two-agent contrast. Try changing the reference pair and compare the shared proportion before and after the change.

**New study** opens an empty analysis. Drop one table onto its matching input or use **Choose table**. The width, headers, keys and numeric entries are checked before a table is accepted. Use **Format** to download a header-only template. The response design table identifies missing combinations before modelling. The three agents must be distinct and have measurements on the same units.

### Response table

The response table has five columns. Order can vary. Identifiers retain leading zeros. Each record is one specimen measured under one background for one agent. The following rows illustrate the structure.

```csv
subject,specimen,background,agent,response
U01,S01,Reference,A,0.61
U01,S01,Reference,B,0.53
U01,S01,Reference,C,0.48
U01,S01,Background I,A,0.69
U01,S01,Background I,B,0.54
U01,S01,Background I,C,0.56
```

A subject may be an independent person, cell line or other sampling unit. A specimen must map to one subject. Combine technical repeat readings according to your assay protocol before importing. A blank number is missing. An explicit zero is an observed value.

Use the same endpoint and direction across the panel. Select **A lower value** if lower readings mean greater response. Choose a meaningful reference pair. For a peptide family, the first two members might share a chemical class while the third provides a contrast. Differences between compounds have several potential causes.

- **Midranks** assign the average position to tied observations. They preserve order across monotone changes in scale.
- **Continuous z scores** preserve standardized distances and allow an assessment of sensitivity to outlying values.
- **First complete specimen** uses lexical order of the specimen identifiers. Encode time in sortable identifiers before using it as a temporal summary.
- **Reference median** subtracts one specimen-level median measured in the reference background. All chosen reference agents must be observed on the specimen. The same offset is applied in the comparison background.

### Protein layers

Supply one row per specimen and measurement layer. Each remaining column is a molecular feature. A value may include a positive support count after a vertical bar.

```csv
specimen,layer,Protein_A,Protein_B
S01,View 1,0.46|3,-0.82|2
S01,View 2,0.59|2,-0.91|3
```

Use minimum support zero when counts are unavailable. At a positive threshold, a value without a count is excluded. A second test view uses exactly matched specimens and the training view’s empirical scale. Choose measurements on compatible scales. Keep clinical outcomes, treatment assignments and identity fields outside the feature matrix.

### Long peptide table

An alternative to wide layers is a four-column table of normalized quantitative peptide measurements. Each peptide identifier must refer to the same protein throughout the table. Use stable opaque keys, after resolving shared peptides and repeated forms in the source data. Use externally normalized values on a comparable scale across peptides.

```csv
specimen,protein,peptide,value
S01,Protein_A,P001,0.68
S01,Protein_A,P002,0.53
S01,Protein_B,P003,-0.21
```

The program groups keys by protein, sorts them by the SHA-256 digest of the key and alternates assignments. This keeps each observed key in the same half across specimens. Each view reports a median and a count. A protein measured by one peptide has no second view. Supply both halves through a wide matrix instead if a laboratory already has a fixed split.

### External cohort

Use one row per independent unit within a cohort. A binary or ordered numeric outcome is required for concordance. Higher values should indicate a stronger response in the intended direction. Leave unevaluable outcomes blank. Feature names must match exactly, including case.

```csv
subject,cohort,outcome,Protein_A,Protein_B
V01,Panel 1,1,0.21,-0.17
V02,Panel 1,0,-0.37,0.69
```

Select **New study → Frozen score** to use an existing `frozen.json` with no source records. Training and validation must involve distinct biological units for independent validation. Repeated observations under different assays are paired measurements. Label them accordingly.

## Analytic interpretation

**Response** provides the two-dimensional contrasts, alternate projections and a rotating three-dimensional view. The origin represents the center of the standardized reference panel. Positive scores are relative to the selected order. The three directions are orthogonal, although the empirical scores need not be statistically independent. The exact formulae appear in the in-app guide. The rotation table shows how contrast shares depend on reference choice. Replacement comparisons rematch the panel for each incoming agent.

**Persistence** computes the shared fraction plus both contrasts on each exact reference–comparison intersection. Overlap is the sum of the smaller fractions across corresponding axes. It lies between zero and one. Reordering the subjects in one background leaves this statistic unchanged. Rank correlations track those subjects explicitly. Each paired interval resamples complete independent units and refits the coordinate system. Tests shuffle intact comparison profiles. The separate pair analysis admits specimens that lack the third agent.

**Markers** fits ridge regression with the penalty equal to the multiplier times the number of training units. In each training set, features must be variable and meet the chosen coverage. Observed values are converted to standardized midranks. Missing values take the training mean. Test values enter through the training empirical distribution, including half-steps outside the observed support. The single-marker comparator selects the strongest absolute association within the training fold. Fitted weights describe a joint model. A large weight can differ from the corresponding marginal association.

The concordance statistic compares test observations within the same fold. Tied outcomes are excluded and tied predictions contribute half. Repetition increases comparison events, not the number of participants. Randomization reassigns intact three-drug profiles and refits weights and marker choices. Each null interval describes the simulated reference distribution. A dash indicates that the quantity is undefined or too few valid resamples are available.

**Transfer** applies frozen weights to standardized, unlabelled marker ranks within the new cohort. The weight fraction is the squared coefficient norm of mapped markers divided by the original squared norm. A unit needs at least half of the mapped squared weight to contribute. With two outcome levels, order concordance equals the area under the receiver operating characteristic curve. For ordered outcomes it compares all pairs with distinct outcome levels. Intervals condition on the fitted score and cohort transformation. Consider source resampling in a full validation study.

## File size and sample coverage

UTF-8 CSV and tab-delimited text are accepted. Use a decimal point. Preserve explicit column headers and avoid embedded control characters.

| Item | Operational bounds |
| --- | --- |
| Complete response panel | 8 to 5,000 independent units |
| Response table | Up to 12,000 specimens, 128 agents and 70 backgrounds |
| Molecular model | 15 to 1,500 paired units, up to 1,500 features |
| Table | Up to 2,500,000 cells and 40 million text characters |
| Desktop request | Up to 64 MiB including the enclosing JSON |
| External concordance | At least 5 scored units and 2 distinct outcome levels |
| Optional model review | Aggregate summaries with at least 8 units |

The desktop limits costly combinations of sample size and resampling counts. The command line is suitable for longer runs. A small number of observations makes estimates sensitive to individual units. Inspect the matched counts and intervals throughout.

## Privacy and model settings

Statistical analysis runs on a loopback service. It uses an ephemeral port and a launch-specific session. No study files are sent to remote software for calculation. When you authorize a model review, Yangsheng sends the displayed messages to your chosen service. Each message contains anonymous aggregate statistics and system instructions. The API key travels to the selected remote provider as a request credential. It is held in tab memory, separate from the project. Do not enter study information in the model identifier.

| Provider | Interface |
| --- | --- |
| [DeepSeek](https://api-docs.deepseek.com/) | HTTPS chat completions |
| [OpenAI](https://developers.openai.com/api/reference/resources/chat) | HTTPS chat completions |
| [Ollama](https://docs.ollama.com/openai) | Loopback port 11434 |
| [LM Studio](https://lmstudio.ai/docs/developer/openai-compat) | Loopback port 1234 |

Use a model that returns structured chat completions. Check the selected service’s terms before approving a message. Small counts, unit identifiers and source labels are excluded from the preview. The program accepts comments that refer to existing evidence identifiers. Read them as optional suggestions for further checks.

**Save project** contains the input files and settings. **Download ZIP** omits individual scores by default. Check labels in an archive before sharing it. **Save SVG** produces a vector figure. **HTML report** is a standalone printable document. Reloading the tab discards unsaved work. Save before closing. When no tab has contacted the service for ten minutes, it shuts down automatically.

## Command line

From the source directory with the project installed, run the following. In a Windows bundle replace `python -m yangsheng` with `.\Yangsheng-CLI.exe`. The destination must be a new file.

```bash
python -m yangsheng --response response.csv --out response.zip
python -m yangsheng --response response.csv --markers markers.csv --external external.csv --settings settings.json --out analysis.zip
python -m yangsheng --model frozen.json --external external.csv --out external.zip
python -m yangsheng --project Yangsheng-project.json --out replay.zip
```

The `--project` option reads the JSON from **Save project**, including the original table text, scoring direction and validation settings. It also accepts a flat batch job. An explicit table, score or settings file replaces that input for one run. A frozen-score project can be replayed without training records. Within a release, the same project has one run identifier across the browser and the command line. Numeric settings and score coefficients are normalized to their declared types before computing the identifier. The table fingerprints preserve the exact input text, including row order and line endings. The release number is part of the identifier. Add `--private` to include individual results. To start the browser service manually, run `python -m yangsheng --no-open` and open the private address printed in that terminal. Keep the address local.

Example settings for the illustrative input labels are shown below. Optional values follow the desktop defaults.

```json
{
  "agents": ["A", "B", "C"],
  "anchor": "Reference",
  "sign": 1,
  "mode": "rank",
  "layer": "View 1",
  "alternate": "View 2",
  "minimum": 1,
  "coverage": 0.7,
  "penalty": 1.0,
  "seed": 1729,
  "cycles": 5,
  "repeats": 1999,
  "permutations": 999
}
```

## Build the Windows bundle

Use a clean 64-bit Python environment on Windows. The graphical executable and its command-line companion share the same application code and packaged libraries.

```powershell
python -m pip install ".[windows]"
python -m PyInstaller packaging/windows.spec
```

Keep both executables, the complete `_internal` directory, the MIT license and third-party notices together if you redistribute a build.
