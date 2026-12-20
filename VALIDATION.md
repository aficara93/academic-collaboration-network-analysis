# Validation status

This is a consolidated workflow prepared from original and revised analysis scripts.

## Verified locally

- The preprocessing script was run privately against the original institutional Excel exports. After excluding records without a valid lecturer endpoint and normalising integral author IDs, the sets of lecturer IDs, publication handles, authorship pairs, AD/ARF/Area names, department names, author-classification tuples and author-department pairs matched the corresponding archived final CSV tables (zero set differences). The author-less row in the old authorship table does not create a WROTE relationship. The rebuilt table includes 4,146 lecturers, 21,225 publications, 52,604 author-publication pairs, 251 AD, 174 ARF, 15 Area and 12 Dept nodes. There are 973 author-department relationships covering 971 authors. These are aggregate checks; no real records are included.
- The fictional example was generated from scratch, including prepared CSVs and offline prediction input files (160 authors and 1,226 unordered ties).
- The topological experiment completed for every removal fraction with seeds 42 and 43 (32 method/run rows). The ROC and precision–recall figures and summary files were generated.
- The temporal experiment completed for 2020 and 2021, seeds 42 and 43 (40 method/run rows, including exploratory branches). All reported metrics in these smoke tests were finite. MLP convergence warnings were observed.
- The common-split comparison's CSV input and disjoint split construction were checked on the synthetic data.
- Python source files were syntax-checked. The original computer was checked using pip show: Graph Data Science Python client 1.8 and Neo4j Python driver 5.14.0, installed under Python 3.10.

Offline test environment: Python 3.12; NetworkX 3.2.1; scikit-learn 1.7.0; numpy 2.3.5; pandas 2.2.3; scipy 1.17.0; matplotlib 3.10.8; openpyxl 3.1.5.

## Neo4j synthetic example validation

On 20 December 2026, the author executed the consolidated workflow against a separate, freshly created Neo4j 5.12.0 database with GDS 2.5.2, using the original Python 3.10 environment (Graph Data Science Python client 1.8, Neo4j Python driver 5.14.0, NetworkX 3.2.1).

- The graph construction completed and matched the synthetic input counts: 160 lecturers, 1,605 articles, 1,226 distinct CO_AUTHORED relationships, and 3,072 WROTE relationships. The heterogeneous institutional classification relationships were also imported.
- The database audit, centrality computation, Louvain community detection and weight sensitivity analysis all completed successfully (as recorded in run_status.json). The undirected projection contained 160 nodes and 2,452 relationship representations.
- The structural plots, community classification analysis and prediction input exports were generated. The community classification summary output was checked.
- The GDS link prediction pipeline completed two runs for each of Logistic Regression, Multilayer Perceptron and Random Forest. All training, validation and test AUCPR summary values were finite.
- The common-split comparison completed two runs for each of the seven prediction methods, using prediction inputs exported from the synthetic Neo4j graph. All AUROC, AUCPR and AP summary values were finite.

## Scope of verification

The principal offline and database-dependent analysis stages were tested on the synthetic data. These are execution checks, not a validation of predictive accuracy on the institutional dataset. The synthetic example is not intended to reproduce the numerical results of the manuscript. Full reproduction of those results requires authorised access to the original institutional data. The tests used existing working environments, not a fresh installation of every dependency on every platform; the version constraints in the requirements files document the intended environments.
