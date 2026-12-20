# Structural and Predictive Analysis of Academic Collaboration Networks through Graph Data Science

Reproducibility repository accompanying the manuscript submitted to *Scientometrics* (currently under revision).

## Authors

- Annamaria Ficara
- Maria Fazio
- Giuseppe Bonanno
- Massimo Villari
- Antonio Celesti

University of Messina, Italy

## Overview

This repository provides source code, experimental configurations, and a synthetic dataset supporting the graph-based scientometric analysis of academic collaboration networks. Using the University of Messina as a case study, the workflow covers data preprocessing, knowledge graph construction, centrality analysis, community detection, and link prediction. It consolidates the original preprocessing and graph construction scripts with the experiments performed for the revised manuscript.

**Data access and scope.** No UniME source records, personal identifiers, institutional exports, real graph dump, credentials or real per-person scores are included. The example is wholly fictional, generated deterministically by the supplied script. It has the same input schema and exercises the main workflow, but cannot reproduce the numerical results reported for UniME. Reproduction of those values requires authorised access to the original institutional data. Do not publicly redistribute the outputs generated from real data without the relevant authorisation.

## 1. Software

- Python 3.10 or later (offline checks run with Python 3.12).
- NetworkX 3.2.1 and scikit-learn 1.7.0; remaining Python dependencies are listed in `requirements.txt`.
- For graph database tasks: Neo4j DBMS 5.12.0, Graph Data Science 2.5.2, Neo4j Python driver 5.14.0 and Graph Data Science Python client 1.8 (confirmed on the original Python 3.10 environment). The synthetic database workflow was successfully tested on the specified Neo4j/GDS environment; see VALIDATION.md.
- Use a new virtual environment if convenient. Install with `python -m pip install -r requirements.txt`; for Neo4j tasks, use `python -m pip install -r requirements-neo4j.txt`. Do not replace the GDS 2.5.2 plugin with a newer version when reproducing the manuscript.

All commands below are run from the root of this package. The default database name is `neo4j`. Database scripts accept `--uri`, `--user` and `--database` where applicable. Passwords are prompted, or can be supplied through the local NEO4J_PASSWORD environment variable; do not commit a password or shell history. Use a separate, empty DBMS for the demo, not the original institutional database.

## 2. Data preparation and graph construction

The original source exports were provided locally by the institution (IRIS publication/author records for 2016–2021 and the U-Gov CSA personnel roster). No public API access is assumed. The source schema is documented by the column lists in `preprocessing/prepare_data.py`. Lecturer IDs and publication handles identify the respective entities. The code creates distinct authorship pairs and uses the author-level IRIS classification fields, extracting their codes and retaining N.D. where supplied. Departmental affiliations are joined by exact lowercased surname/given name matching, with non-breaking spaces replaced in the roster. There is no fuzzy name matching. Multiple distinct classifications or departmental relationships are retained rather than arbitrarily selecting one. Missing author IDs cannot form lecturer endpoints.

The included example comprises 160 fictional authors, including six collaboration isolates, repeated and first-observed co-authorships, multi-author publications, missing classifications and partially matched departmental affiliations. To regenerate all of the example files:

```bash
python example/generate_example.py
```

With authorised real source files, generate equivalent input tables locally:

```bash
python preprocessing/prepare_data.py --iris PATH_TO_IRIS.xlsx --roster PATH_TO_ROSTER.xlsx --output private_csv
```

The nine prepared CSVs are:
- Six node tables: lecturers, publications, ad, arf, area, departments.
- Three relationship tables: is_author (WROTE), relationships (IS_AFFERENT_TO, IS_PART_OF, BELONGS_TO), rel_dep (WORKS_IN).

To reconstruct the KG, create a **separate, empty** Neo4j 5.12.0 DBMS with GDS 2.5.2 enabled. Start it, check `RETURN gds.version()` in Neo4j Browser, then run:

```bash
python neo4j/build_graph.py --csv-dir example/csv --user neo4j
```

The import refuses a non-empty database. It creates the heterogeneous entities and relationships, and one CO_AUTHORED relationship for each distinct unordered lecturer pair. Its weight N_ITEM is the number of distinct joint publications. All Lecturer nodes are projected in both directions in GDS (orientation UNDIRECTED); this doubles stored collaboration relationships in the in-memory representation but does not duplicate conceptual edges. Rebuilt internal Neo4j node IDs need not match those of the original database. The optional area_check_restore.py utility records the corrective Area import used during the revision; it is **not** necessary for a fresh reconstruction.

## 3. Structural and community analysis (Neo4j / NetworkX)

```bash
python neo4j/run_all.py --user neo4j --output demo_structural
python neo4j/plot_structural.py --input demo_structural --output demo_structural/plots
python neo4j/community_classification.py --input demo_structural --output demo_alignment
```

The first command exports a graph audit, all centrality scores, Louvain assignments and modularity, weight sensitivity and ranking comparisons. It uses temporary in-memory projections; it does not persist centrality or community properties to the source graph. Check `demo_structural/run_status.json` before using its results; all four phases must be completed. The warning about dimensions differing from the UniME graph is expected for the synthetic example. For a graph with 4,146 lecturers, exact weighted betweenness may be time-consuming.

The original measures are unweighted degree and betweenness, and weighted PageRank. Strength, weighted/unweighted PageRank and reciprocal-weight shortest-path distances (1/N_ITEM) are also evaluated, as are PageRank convergence and ranking agreement. The structural plots use lecturer identifiers rather than personal names. The community/classification script calculates the pairwise sharing percentages using the partition assignments and the available institutional labels. N.D. is treated as missing classification, not a substantive category.

For a visual inspection of Louvain communities in Neo4j Browser, use the exported assignments to identify the relevant nodes; the exported assignments and sizes are the quantitative record of the specific partition. The original interactive Neo4j Browser network layout is not reproduced pixel for pixel.

## 4. Prediction inputs

On a reconstructed or authorised original Neo4j database, export the network without changing it:

```bash
python neo4j/export_prediction_inputs.py --user neo4j --output demo_export
```

The example already contains equivalent exports under example/prediction_inputs, generated directly from fictional authorships to support offline execution.

- lecturer_ids.csv — all author IDs, including isolates.
- coauthors_network.csv — edges and weights of the aggregated co-authorship network.
- annual_coauthors.csv — distinct unordered collaborating pairs by calendar year.
- author_first_year.csv — earliest observed publication year per author.

## 5. Missing-link reconstruction: topological predictors (offline)

```bash
python prediction/tlp_figures.py example/prediction_inputs/coauthors_network.csv --nodes example/prediction_inputs/lecturer_ids.csv --repeats 2 --output demo_topological
python prediction/tlp_plot_original.py demo_topological
```

Common Neighbours, Jaccard Coefficient, Adamic–Adar and Preferential Attachment are computed after the removal of test edges. Candidate pairs comprise all unordered pairs not connected in the retained graph. The four edge-removal fractions are 0.20, 0.50, 0.70 and 0.90. No negative subsampling is performed. Outputs include per-run AUROC and PR metrics, sample counts, means and standard deviations, curves and figures. For the manuscript use the authorised exports and `--repeats 30 --seed 42` (seeds 42–71); enumerating all candidate pairs on the full graph requires substantially more time and memory.

## 6. GDS link prediction pipeline (Neo4j)

```bash
python prediction/lp_gds.py --user neo4j --repeats 2 --output demo_pipeline
```

The pipeline uses FastRP (256 dimensions, embedding seed 42), Hadamard link features, test fraction 0.25, training fraction 0.60, negative sampling ratio 1.0, three-fold cross-validation and Logistic Regression, Multilayer Perceptron or Random Forest model candidates. The original configuration and model selection settings are in the script. It exports the training/validation/test AUCPR values and the actual pipeline reports. For the paper settings, use `--repeats 30 --start-seed 42`.

## 7. Common-split comparison (Neo4j and Python)

```bash
python prediction/lp_comparative.py --edges example/prediction_inputs/coauthors_network.csv --nodes example/prediction_inputs/lecturer_ids.csv --example --user neo4j --repeats 2 --output demo_comparative
```

The running Neo4j database must contain exactly the same lecturer IDs as the CSVs. The script constructs a disjoint feature graph, labelled training set and shared test set and draws balanced, disjoint negative samples. FastRP is computed on the feature-only graph. Topological predictors and the three classifiers are evaluated on the same test pairs; AUROC, trapezoidal AUCPR and AP are exported. For the institutional experiment use the authorised graph/exports, remove `--example` and set `--repeats 30 --seed 42`. The trapezoidal AUCPR is not assumed to be numerically identical to Neo4j GDS's internal AUCPR.

## 8. Temporal validation (offline)

```bash
python prediction/lp_temporal.py --edges example/prediction_inputs/annual_coauthors.csv --nodes example/prediction_inputs/author_first_year.csv --example --repeats 2 --output demo_temporal
```

The temporal task evaluates first-observed links between previously observed authors with a one-year horizon. Training uses the preceding snapshot and test labels use the held-out year; repeated collaborations and endpoints not yet observed are identified separately. The test years are 2020 and 2021. The manuscript's temporal tables use JC, AA, PA, CN, LR_topo, MLP_topo and RF_topo; the script also retains an exploratory embedding-based branch for completeness, which is not the Neo4j FastRP pipeline. For the institutional experiment remove `--example` and set `--repeats 30 --seed 42`.

Use `--check-only` to validate the input snapshots without training models. Classifier convergence warnings may arise, especially on the small synthetic data; these are not treated as evidence of predictive quality.

## 9. Interpretation and reproducibility

Two repetitions are suggested for a quick example; they are not the protocol reported in the manuscript. For actual reproduction use the complete authorised dataset, the documented software/configurations and 30 runs, where applicable. Mean and sample standard deviation summaries are computed from the per-run results. Louvain and multithreaded GDS operations may not reproduce the identical community IDs or tied rank order on a rebuilt graph. A relationship-level split can retain links originating from the same publication, so missing-link reconstruction is distinguished from temporal validation.

The scripts are a consolidated research workflow, not a replacement for authorised institutional data access. The principal analysis stages were tested on the included synthetic example, including the Neo4j-dependent stages. See VALIDATION.md for the completed checks, test environments and limitations.
