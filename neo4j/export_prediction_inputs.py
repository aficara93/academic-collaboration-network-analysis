"""Read-only export of aggregated/annual coauthorship data for prediction scripts.
The exports contain author identifiers and are confidential on a real database.
"""
from common import args_for,connect,query,write_csv


def run(session,out):
    out.mkdir(parents=True,exist_ok=True)
    write_csv(out/'lecturer_ids.csv',query(session,'MATCH (l:Lecturer) RETURN l.lecturerID AS lecturerID ORDER BY lecturerID'),['lecturerID'])
    write_csv(out/'coauthors_network.csv',query(session,'''MATCH (s:Lecturer)-[r:CO_AUTHORED]->(t:Lecturer)
        RETURN s.lecturerID AS source,t.lecturerID AS target,r.N_ITEM AS weight ORDER BY source,target'''),['source','target','weight'])
    write_csv(out/'author_first_year.csv',query(session,'''MATCH (l:Lecturer)-[:WROTE]->(a:Article)
        RETURN toInteger(toFloat(l.lecturerID)) AS lecturerID,min(toInteger(a.year)) AS firstPublicationYear ORDER BY lecturerID'''),['lecturerID','firstPublicationYear'])
    write_csv(out/'annual_coauthors.csv',query(session,'''MATCH (s:Lecturer)-[:WROTE]->(a:Article)<-[:WROTE]-(t:Lecturer)
        WHERE toInteger(toFloat(s.lecturerID)) < toInteger(toFloat(t.lecturerID))
        RETURN DISTINCT toInteger(a.year) AS year,toInteger(toFloat(s.lecturerID)) AS source,toInteger(toFloat(t.lecturerID)) AS target ORDER BY year,source,target'''),['year','source','target'])

if __name__=='__main__':
    args=args_for('Read-only prediction input export')
    with connect(args) as session:run(session,args.output)
