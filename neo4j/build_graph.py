"""Import the prepared CSV schema into a NEW, EMPTY Neo4j database.
This consolidated driver-based import is based on the original LOAD CSV queries.
It does not delete or overwrite a database, and refuses a non-empty database.
"""
import argparse,csv,getpass,json,os
from pathlib import Path

FILES = ('lecturers','publications','ad','arf','area','departments','relationships','rel_dep','is_author')


def load(folder):
    out={}
    for key in FILES:
        with (folder/f'{key}.csv').open(encoding='utf-8-sig',newline='') as f:
            out[key]=[{k:v if v!='' else None for k,v in r.items()} for r in csv.DictReader(f)]
    return out


def import_graph(tx,data):
    if tx.run('MATCH (n) RETURN count(n) AS n').single()['n']:
        raise ValueError('Refusing to import into a non-empty database. Use a separate empty DBMS/database.')
    queries=[
        ('lecturers', "UNWIND $rows AS row WITH row WHERE row.LecturerID IS NOT NULL MERGE (l:Lecturer {lecturerID:row.LecturerID}) SET l.firstName=row.FirstName,l.lastName=row.LastName,l.cf=row.CF"),
        ('publications', "UNWIND $rows AS row MERGE (p:Article {publicationID:row.PublicationHandle}) SET p.year=toInteger(row.PublicationYear),p.type=row.PublicationType,p.journal=row.PublicationJournal,p.doi=row.PublicationDOI"),
        ('ad', "UNWIND $rows AS row MERGE (a:AD {academicDisciplineID:row.AcademicDisciplineID}) SET a.AcademicDisciplineName=row.AcademicDisciplineName"),
        ('arf', "UNWIND $rows AS row MERGE (f:ARF {arfID:row.ARFID}) SET f.arfName=row.ARFName"),
        ('area', "UNWIND $rows AS row MERGE (a:Area {areaID:row.AreaID}) SET a.AreaName=row.AreaName"),
        ('departments', "UNWIND $rows AS row MERGE (d:Dept {depID:row.DepID}) SET d.DepName=row.DepName"),
        ('relationships', "UNWIND $rows AS row MATCH (l:Lecturer {lecturerID:row.LecturerID}),(a:AD {AcademicDisciplineName:row.AcademicDisciplineName}) MERGE (l)-[:IS_AFFERENT_TO]->(a)"),
        ('relationships', "UNWIND $rows AS row MATCH (a:AD {AcademicDisciplineName:row.AcademicDisciplineName}),(f:ARF {arfName:row.ARFName}) MERGE (a)-[:IS_PART_OF]->(f)"),
        ('relationships', "UNWIND $rows AS row MATCH (f:ARF {arfName:row.ARFName}),(a:Area {AreaName:row.AreaName}) MERGE (f)-[:BELONGS_TO]->(a)"),
        ('rel_dep', "UNWIND $rows AS row MATCH (l:Lecturer {lecturerID:row.LecturerID}),(d:Dept {DepName:row.DepName}) MERGE (l)-[:WORKS_IN]->(d)"),
        ('is_author', "UNWIND $rows AS row MATCH (l:Lecturer {lecturerID:row.LecturerID}),(a:Article {publicationID:row.PublicationHandle}) MERGE (l)-[:WROTE]->(a)"),
    ]
    for key,cypher in queries:
        rows=data[key]
        for start in range(0,len(rows),1000):
            tx.run(cypher,rows=rows[start:start+1000]).consume()
        print('Imported',key,flush=True)
    # Store a single relationship per unordered pair. Count distinct publications.
    tx.run('''MATCH (s:Lecturer)-[:WROTE]->(a:Article)<-[:WROTE]-(t:Lecturer)
        WHERE s.lecturerID < t.lecturerID
        WITH s,t,count(DISTINCT a) AS n
        MERGE (s)-[r:CO_AUTHORED]->(t) SET r.N_ITEM=n''').consume()
    return {'nodes':tx.run('MATCH (n) RETURN labels(n) AS label,count(*) AS count').data(),
            'relationships':tx.run('MATCH ()-[r]->() RETURN type(r) AS type,count(*) AS count').data()}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--csv-dir',type=Path,required=True);p.add_argument('--uri',default='bolt://localhost:7687');p.add_argument('--database',default='neo4j');p.add_argument('--user',default=os.getenv('NEO4J_USER','neo4j'));a=p.parse_args()
    from neo4j import GraphDatabase
    data=load(a.csv_dir)
    password=os.getenv('NEO4J_PASSWORD') or getpass.getpass('Neo4j password: ')
    with GraphDatabase.driver(a.uri,auth=(a.user,password)) as d,d.session(database=a.database) as s:
        with s.begin_transaction() as tx:
            result=import_graph(tx,data)
            tx.commit()
    print(json.dumps(result,indent=2))

if __name__=='__main__':main()
