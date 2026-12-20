"""Measure the correspondence between Louvain communities and institutional classifications.

Usage:
    python3 community_classification.py --input risultati_revisione.zip

The input can also be the extracted risultati_revisione directory.
No database connection is required. Matplotlib is required only for the figure.
"""
import argparse
import csv
import io
import itertools
import json
import math
import zipfile
from collections import Counter, defaultdict
from pathlib import Path


def load_csvs(source):
    files = [
        "community/community_assignments.csv",
        "audit/lecturer_disciplines.csv",
        "audit/discipline_fields.csv",
        "audit/lecturer_departments.csv",
    ]
    if source.is_dir():
        return {
            name: list(csv.DictReader((source / name).read_text(
                encoding="utf-8-sig").splitlines()))
            for name in files
        }
    with zipfile.ZipFile(source) as archive:
        return {
            name: list(csv.DictReader(io.StringIO(
                archive.read(name).decode("utf-8-sig"))))
            for name in files
        }


def valid_label(value):
    # N.D. is an unavailable classification, not a substantive category.
    return value is not None and value.strip().upper() not in {
        "", "N.D.", "N.D", "ND", "N/A"
    }


def pairs_sharing_label(records):
    """Count distinct unordered pairs sharing at least one label.

    Inclusion-exclusion prevents double counting when nodes have multiple
    valid labels.
    """
    counts = Counter()
    for labels in records:
        for length in range(1, len(labels) + 1):
            counts.update(itertools.combinations(sorted(labels), length))
    return sum(
        (-1)**(len(subset) + 1) * math.comb(n, 2)
        for subset, n in counts.items()
    )


def compare(assignments, non_singletons, labels):
    eligible = {n for n in non_singletons if labels.get(n)}
    groups = defaultdict(list)
    for n in sorted(eligible):
        groups[assignments[n]].append(labels[n])

    within_pairs = sum(math.comb(len(group), 2) for group in groups.values())
    within_shared = sum(pairs_sharing_label(group) for group in groups.values())
    total_pairs = math.comb(len(eligible), 2)
    total_shared = pairs_sharing_label([labels[n] for n in eligible])
    across_pairs = total_pairs - within_pairs
    across_shared = total_shared - within_shared

    if within_pairs == 0 or across_pairs == 0:
        raise ValueError("Both within-community and between-community pairs are required.")
    assert 0 <= within_shared <= within_pairs
    assert 0 <= across_shared <= across_pairs
    p_within = within_shared / within_pairs
    p_across = across_shared / across_pairs

    return {
        "lecturers_with_valid_classification": sum(
            bool(labels.get(n)) for n in assignments
        ),
        "eligible_lecturers": len(eligible),
        "eligible_lecturers_with_multiple_labels": sum(
            len(labels[n]) > 1 for n in eligible
        ),
        "within_community_pairs": within_pairs,
        "within_community_shared_label_pairs": within_shared,
        "within_community_percentage": 100 * p_within,
        "between_community_pairs": across_pairs,
        "between_community_shared_label_pairs": across_shared,
        "between_community_percentage": 100 * p_across,
        "within_to_between_ratio": p_within / p_across if p_across else None,
    }


def plot_results(results, outfile):
    import matplotlib.pyplot as plt
    from matplotlib.ticker import PercentFormatter

    x = list(range(len(results)))
    width = 0.34
    within = [r["within_community_percentage"] / 100 for r in results]
    across = [r["between_community_percentage"] / 100 for r in results]

    fig, ax = plt.subplots(figsize=(6.4, 4.8))
    bars1 = ax.bar([i - width/2 for i in x], within, width,
                   label="Within communities")
    bars2 = ax.bar([i + width/2 for i in x], across, width,
                   label="Between communities")
    ax.set_xticks(x, ["AD", "ARF", "Dept"])
    ax.set_xlabel("Institutional Classification")
    ax.set_ylabel("Pairs Sharing a Classification")
    ax.yaxis.set_major_formatter(PercentFormatter(1))
    ax.set_ylim(0, max(within + across) * 1.30)
    ax.legend(loc="upper left")
    for bars in (bars1, bars2):
        for bar in bars:
            height = bar.get_height()
            ax.annotate(f"{height:.2%}",
                        (bar.get_x() + bar.get_width()/2, height),
                        xytext=(0, 3), textcoords="offset points",
                        ha="center", va="bottom", fontsize=9)
    fig.savefig(outfile, dpi=300, bbox_inches="tight")
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path,
                        default=Path("risultati_revisione.zip"))
    parser.add_argument("--output", type=Path,
                        default=Path("community_classification_results"))
    parser.add_argument("--no-plot", action="store_true")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    data = load_csvs(args.input)

    assignment_rows = data["community/community_assignments.csv"]
    assignments = {int(r["nodeId"]): r["communityId"] for r in assignment_rows}
    if len(assignments) != len(assignment_rows):
        raise ValueError("Duplicate node IDs in Louvain assignments.")
    sizes = Counter(assignments.values())
    non_singletons = {n for n, c in assignments.items() if sizes[c] > 1}

    ad = defaultdict(set)
    ad_to_arf = defaultdict(set)
    dept = defaultdict(set)
    nd_nodes = set()
    for r in data["audit/lecturer_disciplines.csv"]:
        node = int(r["nodeId"])
        if valid_label(r["disciplineName"]) and valid_label(r["disciplineID"]):
            ad[node].add(r["disciplineID"])
        else:
            nd_nodes.add(node)
    for r in data["audit/discipline_fields.csv"]:
        if all(valid_label(r[k]) for k in (
                "disciplineName", "disciplineID", "fieldName", "fieldID")):
            ad_to_arf[r["disciplineID"]].add(r["fieldID"])
    arf = {
        n: set().union(*(ad_to_arf[d] for d in disciplines))
        for n, disciplines in ad.items()
    }
    for r in data["audit/lecturer_departments.csv"]:
        if valid_label(r["departmentID"]):
            dept[int(r["nodeId"])].add(r["departmentID"])

    results = [
        {"classification": name, **compare(assignments, non_singletons, labels)}
        for name, labels in (("AD", ad), ("ARF", arf), ("Dept", dept))
    ]
    with (args.output / "community_classification_summary.csv").open(
            "w", encoding="utf-8", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(results)
    metadata = {
        "total_lecturers": len(assignments),
        "total_communities": len(sizes),
        "singleton_communities": sizes and sum(s == 1 for s in sizes.values()),
        "lecturers_in_non_singleton_communities": len(non_singletons),
        "lecturers_with_unavailable_discipline": len(nd_nodes & assignments.keys()),
        "lecturers_with_both_unavailable_and_valid_discipline": len(nd_nodes & ad.keys() & assignments.keys()),
        "pair_definition": "Distinct unordered pairs with a valid classification for both lecturers; only lecturers in non-singleton communities; at least one shared label.",
        "interpretation": "Descriptive comparison only; pairs are not independent.",
    }
    (args.output / "community_classification_metadata.json").write_text(
        json.dumps(metadata, indent=2) + "\n", encoding="utf-8")

    for r in results:
        print(f'{r["classification"]}: {r["eligible_lecturers"]} lecturers; '
              f'within={r["within_community_percentage"]:.2f}%; '
              f'between={r["between_community_percentage"]:.2f}%')
    if not args.no_plot:
        plot_results(results, args.output / "community_classification.png")
    print("Results:", args.output.resolve())


if __name__ == "__main__":
    main()
