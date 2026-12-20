"""Verify (and optionally complete) the Area classification layer in Neo4j.

Default: read-only verification.
To import: python3 area_check_restore.py --apply
Run on a backed-up database or a working copy.
"""
import argparse
import csv
import getpass
import json
from pathlib import Path


def source_data(area_path, relationships_path):
    with area_path.open(encoding="utf-8-sig", newline="") as f:
        areas = [
            {"id": r["AreaID"].strip(), "name": r["AreaName"].strip()}
            for r in csv.DictReader(f)
        ]
    by_name = {r["name"]: r["id"] for r in areas}
    if len(areas) != 15 or len(by_name) != 15 or len({r["id"] for r in areas}) != 15:
        raise ValueError("Expected 15 distinct source Area categories.")
    with relationships_path.open(encoding="utf-8-sig", newline="") as f:
        pairs = {
            (r["ARFName"].strip(), by_name[r["AreaName"].strip()])
            for r in csv.DictReader(f)
        }
    if len(pairs) != 174 or len({x[0] for x in pairs}) != 174:
        raise ValueError("Expected 174 distinct ARF-to-Area mappings.")
    return areas, [{"arf": a, "area": b} for a,b in sorted(pairs)]


def read(tx, cypher, **params):
    return tx.run(cypher, **params).data()


def snapshot(tx):
    node_counts = read(tx, "MATCH (n) RETURN labels(n) AS labels, count(*) AS count")
    if any(len(r["labels"]) != 1 for r in node_counts):
        raise ValueError("Unexpected multi-label nodes in graph.")
    rel_counts = read(tx, "MATCH ()-[r]->() RETURN type(r) AS type, count(*) AS count")
    return {
        "nodes": {r["labels"][0]:r["count"] for r in node_counts},
        "relationships": {r["type"]:r["count"] for r in rel_counts},
    }


def check_original_counts(s):
    nodes = {
        "Article":21225, "Lecturer":4146, "AD":251, "ARF":174, "Dept":12
    }
    rels = {
        "WROTE":52604, "IS_AFFERENT_TO":4415, "WORKS_IN":973,
        "IS_PART_OF":252, "CO_AUTHORED":30177
    }
    if {k:v for k,v in s["nodes"].items() if k != "Area"} != nodes:
        raise ValueError("Non-Area node counts differ from the verified database.")
    if {k:v for k,v in s["relationships"].items() if k != "BELONGS_TO"} != rels:
        raise ValueError("Non-BELONGS_TO relationship counts differ from the verified database.")


def check_layer(tx, areas, links):
    wanted_areas = {(r["id"],r["name"]) for r in areas}
    wanted_links = {(r["arf"],r["area"]) for r in links}
    arf_rows = read(tx, "MATCH (f:ARF) RETURN f.arfName AS arf")
    actual_arfs = [r["arf"] for r in arf_rows]
    if len(actual_arfs) != 174 or set(actual_arfs) != {r["arf"] for r in links}:
        raise ValueError("Existing ARF nodes do not match the source catalogue.")
    rows = read(tx, "MATCH (a:Area) RETURN a.areaID AS id,a.AreaName AS name")
    actual_areas = {(r["id"],r["name"]) for r in rows}
    if len(actual_areas) != len(rows) or not actual_areas <= wanted_areas:
        raise ValueError("Existing Area nodes are duplicated or inconsistent with the source.")
    rows = read(tx, """MATCH (f)-[:BELONGS_TO]->(a)
        RETURN labels(f) AS sourceLabels,labels(a) AS targetLabels,
        f.arfName AS arf,a.areaID AS area""")
    if any(r["sourceLabels"] != ["ARF"] or r["targetLabels"] != ["Area"] for r in rows):
        raise ValueError("Unexpected BELONGS_TO endpoint labels.")
    actual_links = {(r["arf"],r["area"]) for r in rows}
    if len(actual_links) != len(rows) or not actual_links <= wanted_links:
        raise ValueError("Existing BELONGS_TO relationships are duplicated or inconsistent.")
    return {
        "source_area_categories": len(areas),
        "source_arf_area_mappings": len(links),
        "database_area_nodes": len(actual_areas),
        "database_belongs_to_relationships": len(actual_links),
        "missing_area_nodes": len(wanted_areas - actual_areas),
        "missing_belongs_to_relationships": len(wanted_links - actual_links),
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--area", type=Path, default=Path("area.csv"))
    p.add_argument("--relationships", type=Path, default=Path("relationships.csv"))
    p.add_argument("--uri", default="bolt://localhost:7687")
    p.add_argument("--database", default="neo4j")
    p.add_argument("--user", default=None)
    p.add_argument("--apply", action="store_true", help="Explicitly enable import.")
    args = p.parse_args()
    areas, links = source_data(args.area, args.relationships)
    print("Source verified:",len(areas),"Area categories,",len(links),"ARF-to-Area mappings.")
    from neo4j import GraphDatabase
    user = args.user or input("Neo4j username [neo4j]: ").strip() or "neo4j"
    password = getpass.getpass("Neo4j password: ")
    with GraphDatabase.driver(args.uri, auth=(user,password)) as driver:
        driver.verify_connectivity()
        with driver.session(database=args.database) as session:
            with session.begin_transaction() as tx:
                before = snapshot(tx)
                check_original_counts(before)
                precheck = check_layer(tx,areas,links)
                print(json.dumps({"before":before,"area_precheck":precheck},indent=2))
                report = {"mode":"read-only","before":before,"area_precheck":precheck}
                if args.apply:
                    # Only these two Cypher statements modify graph data.
                    read(tx, """UNWIND $rows AS row
                        MERGE (a:Area {areaID:row.id})
                        ON CREATE SET a.AreaName = row.name""", rows=areas)
                    read(tx, """UNWIND $rows AS row
                        MATCH (f:ARF {arfName:row.arf})
                        MATCH (a:Area {areaID:row.area})
                        MERGE (f)-[:BELONGS_TO]->(a)""", rows=links)
                    after = snapshot(tx)
                    check_original_counts(after)
                    postcheck = check_layer(tx,areas,links)
                    if postcheck["missing_area_nodes"] or postcheck["missing_belongs_to_relationships"]:
                        raise RuntimeError("Import incomplete; transaction will roll back.")
                    if sum(after["nodes"].values()) != 25823 or sum(after["relationships"].values()) != 88595:
                        raise RuntimeError("Unexpected final totals; transaction will roll back.")
                    report.update(mode="applied",after=after,area_postcheck=postcheck)
                    tx.commit()
                else:
                    tx.rollback()
    Path("area_verification.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    print("Verification saved in area_verification.json")
    if not args.apply:
        print("Read-only verification complete. No database changes made.")
    else:
        print("Import committed. Non-Area node and relationship counts unchanged.")


if __name__ == "__main__":
    main()
