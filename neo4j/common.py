import argparse
import csv
import getpass
import json
import os
import uuid
from contextlib import contextmanager
from pathlib import Path


DEFAULT_OUTPUT = Path('risultati_revisione')


def args_for(description, sensitivity=False):
    p = argparse.ArgumentParser(description=description)
    p.add_argument('--uri', default='bolt://localhost:7687')
    p.add_argument('--database', default='neo4j')
    p.add_argument('--user', default=None)
    p.add_argument('--output', type=Path, default=DEFAULT_OUTPUT)
    if sensitivity:
        p.add_argument('--skip-sensitivity', action='store_true')
    return p.parse_args()


@contextmanager
def connect(args):
    from neo4j import GraphDatabase
    user = args.user or os.environ.get('NEO4J_USER') or input('Utente Neo4j [neo4j]: ').strip() or 'neo4j'
    password = os.environ.get('NEO4J_PASSWORD') or getpass.getpass('Password Neo4j: ')
    args.output.mkdir(parents=True, exist_ok=True)
    with GraphDatabase.driver(args.uri, auth=(user, password)) as driver:
        driver.verify_connectivity()
        with driver.session(database=args.database) as session:
            version = query(session, 'RETURN gds.version() AS gdsVersion')[0]['gdsVersion']
            print('Connesso a Neo4j. GDS:', version, flush=True)
            if version != '2.5.2':
                print('ATTENZIONE: versione diversa dalla 2.5.2 originale.', flush=True)
            yield session


def query(session, cypher, **parameters):
    return session.run(cypher, **parameters).data()


def write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False, default=str) + '\n', encoding='utf-8')


def write_csv(path, rows, fields=None):
    rows = list(rows)
    if fields is None:
        fields = list(dict.fromkeys(key for row in rows for key in row))
    if not fields:
        raise ValueError(f'No column names for {path}')
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    print(f'  {path.name}: {len(rows)} righe', flush=True)


@contextmanager
def projection(session):
    name = 'revision_' + uuid.uuid4().hex[:12]
    result = query(session, '''CALL gds.graph.project($name, 'Lecturer',
        {CO_AUTHORED: {orientation:'UNDIRECTED', properties:'N_ITEM'}})''', name=name)[0]
    try:
        print(f"Proiezione: {result['nodeCount']} nodi, {result['relationshipCount']} archi in memoria", flush=True)
        if (result['nodeCount'], result['relationshipCount']) != (4146, 60354):
            print('ATTENZIONE: dimensioni diverse dal grafo del manoscritto.', flush=True)
        yield name, result
    finally:
        try:
            query(session, 'CALL gds.graph.drop($name)', name=name)
        except Exception as exc:
            print(f'Impossibile rimuovere la proiezione temporanea {name}: {exc}', flush=True)


def stream_property(session, name, prop, include_names=False):
    names = ', n.firstName AS firstName, n.lastName AS lastName' if include_names else ''
    return query(session, '''CALL gds.graph.nodeProperty.stream($name, $prop)
        YIELD nodeId, propertyValue
        WITH nodeId, propertyValue, gds.util.asNode(nodeId) AS n
        RETURN nodeId, n.lecturerID AS lecturerID, propertyValue AS value''' + names +
        ' ORDER BY nodeId', name=name, prop=prop)
