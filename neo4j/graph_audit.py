from common import args_for, connect, query, write_csv, write_json


def run(session, out):
    print('\n=== AUDIT DEL DATABASE ===', flush=True)
    q = {
        'node_counts': ('MATCH (n) RETURN labels(n) AS labels, count(*) AS count ORDER BY count DESC', ['labels','count']),
        'relationship_counts': ('MATCH ()-[r]->() RETURN type(r) AS type, count(*) AS count ORDER BY count DESC', ['type','count']),
        'lecturers': ('''MATCH (l:Lecturer) RETURN id(l) AS nodeId, l.lecturerID AS lecturerID ORDER BY nodeId''', ['nodeId','lecturerID']),
        'collaboration_edges': ('''MATCH (s:Lecturer)-[r:CO_AUTHORED]->(t:Lecturer)
              RETURN id(s) AS source, id(t) AS target, r.N_ITEM AS weight ORDER BY source,target''', ['source','target','weight']),
        'lecturer_disciplines': ('''MATCH (l:Lecturer)-[:IS_AFFERENT_TO]->(d:AD)
              RETURN id(l) AS nodeId,l.lecturerID AS lecturerID,id(d) AS disciplineNodeId,
              d.academicDisciplineID AS disciplineID,d.AcademicDisciplineName AS disciplineName ORDER BY nodeId''', ['nodeId','lecturerID','disciplineNodeId','disciplineID','disciplineName']),
        'lecturer_departments': ('''MATCH (l:Lecturer)-[:WORKS_IN]->(d:Dept)
              RETURN id(l) AS nodeId,l.lecturerID AS lecturerID,id(d) AS departmentNodeId,
              d.depID AS departmentID,d.DepName AS departmentName ORDER BY nodeId''', ['nodeId','lecturerID','departmentNodeId','departmentID','departmentName']),
        'discipline_fields': ('''MATCH (d:AD)-[:IS_PART_OF]->(f:ARF)
              RETURN id(d) AS disciplineNodeId,d.academicDisciplineID AS disciplineID,d.AcademicDisciplineName AS disciplineName,
              id(f) AS fieldNodeId,f.arfID AS fieldID,f.arfName AS fieldName ORDER BY disciplineNodeId''', ['disciplineNodeId','disciplineID','disciplineName','fieldNodeId','fieldID','fieldName']),
        'field_areas': ('''MATCH (f:ARF)-[:BELONGS_TO]->(a:Area)
              RETURN id(f) AS fieldNodeId,f.arfID AS fieldID,f.arfName AS fieldName,
              id(a) AS areaNodeId,a.areaID AS areaID,a.AreaName AS areaName ORDER BY fieldNodeId''', ['fieldNodeId','fieldID','fieldName','areaNodeId','areaID','areaName']),
        'discipline_catalog': ('MATCH (d:AD) RETURN id(d) AS nodeId,d.academicDisciplineID AS disciplineID,d.AcademicDisciplineName AS disciplineName ORDER BY disciplineID', ['nodeId','disciplineID','disciplineName']),
        'field_catalog': ('MATCH (f:ARF) RETURN id(f) AS nodeId,f.arfID AS fieldID,f.arfName AS fieldName ORDER BY fieldID', ['nodeId','fieldID','fieldName']),
        'area_catalog': ('MATCH (a:Area) RETURN id(a) AS nodeId,a.areaID AS areaID,a.AreaName AS areaName ORDER BY areaID', ['nodeId','areaID','areaName']),
        'department_catalog': ('MATCH (d:Dept) RETURN id(d) AS nodeId,d.depID AS departmentID,d.DepName AS departmentName ORDER BY departmentID', ['nodeId','departmentID','departmentName']),
        'publication_year_counts': ('MATCH (a:Article) RETURN a.year AS year,count(*) AS publications ORDER BY year', ['year','publications']),
        'publication_author_counts': ('''MATCH (a:Article) OPTIONAL MATCH (l:Lecturer)-[:WROTE]->(a)
              WITH a,count(DISTINCT l) AS authors RETURN authors,count(*) AS publications ORDER BY authors''', ['authors','publications']),
        'lecturer_counts': ('''MATCH (l:Lecturer)
              RETURN id(l) AS nodeId,l.lecturerID AS lecturerID,
              size([(l)-[:CO_AUTHORED]-(m:Lecturer) | m]) AS collaborationDegree,
              size([(l)-[:IS_AFFERENT_TO]->(d:AD) | d]) AS disciplineRelationships,
              size([(l)-[:WORKS_IN]->(d:Dept) | d]) AS departmentRelationships,
              size([(l)-[:WROTE]->(a:Article) | a]) AS publicationRelationships ORDER BY nodeId''', ['nodeId','lecturerID','collaborationDegree','disciplineRelationships','departmentRelationships','publicationRelationships']),
        'procedure_signatures': ('''SHOW PROCEDURES YIELD name,signature WHERE name IN [
          'gds.graph.project','gds.graph.nodeProperty.stream','gds.degree.stream','gds.degree.mutate','gds.betweenness.stream','gds.betweenness.mutate','gds.pageRank.stream','gds.pageRank.mutate','gds.pageRank.stats','gds.louvain.mutate','gds.louvain.stats'] RETURN name,signature ORDER BY name''', ['name','signature']),
    }
    rows = {}
    for key, (cypher, fields) in q.items():
        rows[key] = query(session, cypher)
        write_csv(out / (key + '.csv'), rows[key], fields)
    from collections import Counter
    edges = rows['collaboration_edges']
    pairs = Counter(tuple(sorted((r['source'], r['target']))) for r in edges)
    lc = rows['lecturer_counts']
    summary = {
        'gds_version': query(session, 'RETURN gds.version() AS version')[0]['version'],
        'neo4j_version': query(session, 'CALL dbms.components() YIELD name,versions,edition RETURN name,versions,edition'),
        'lecturer_count': len(lc),
        'isolated_lecturers': sum(r['collaborationDegree']==0 for r in lc),
        'stored_collaboration_edges': len(edges),
        'distinct_unordered_pairs': len(pairs),
        'duplicate_pair_excess': sum(n-1 for n in pairs.values()),
        'self_loops': sum(r['source']==r['target'] for r in edges),
        'weight_missing': sum(r['weight'] is None for r in edges),
        'weight_nonpositive': sum(r['weight'] is not None and float(r['weight'])<=0 for r in edges),
        'lecturer_relationship_count_distributions': {k:dict(sorted(Counter(r[k] for r in lc).items())) for k in ('collaborationDegree','disciplineRelationships','departmentRelationships','publicationRelationships')},
    }
    write_json(out/'audit_summary.json', summary)
    # Compare persisted weights with the number of distinct joint publications.
    validation = query(session, '''MATCH (s:Lecturer)-[r:CO_AUTHORED]->(t:Lecturer)
        OPTIONAL MATCH (s)-[:WROTE]->(a:Article)<-[:WROTE]-(t)
        WITH s,t,r,count(DISTINCT a) AS jointPublications
        RETURN id(s) AS source,id(t) AS target,r.N_ITEM AS weight,jointPublications
        ORDER BY source,target''')
    write_csv(out/'weight_validation.csv',validation,['source','target','weight','jointPublications'])
    summary['edges_with_weight_mismatch'] = sum(r['weight'] is None or float(r['weight']) != r['jointPublications'] for r in validation)
    write_json(out/'audit_summary.json',summary)


if __name__ == '__main__':
    args = args_for('Audit del grafo')
    with connect(args) as session:
        run(session,args.output/'audit')
