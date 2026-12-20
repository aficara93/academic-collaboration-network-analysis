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

## Still to verify before release

The original GDS-based experiments were carried out on the institutional environment during the manuscript revision. The consolidated import and fresh synthetic graph database workflow have **not** been executed end-to-end on a live Neo4j 5.12.0 / GDS 2.5.2 instance in this validation environment, including the GDS pipeline and FastRP section of the common-split experiment. The versions in requirements-neo4j.txt match the original computer. The proposed NumPy 1.x constraint is intended to keep compatibility with the historical PyArrow dependency; this environment was not used for the offline smoke tests. Run the database example before describing this package as fully validated. No claim is made that the fictional graph reproduces any real numerical result.
