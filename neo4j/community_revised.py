from collections import Counter
from common import args_for, connect, projection, query, stream_property, write_csv, write_json


def run(session,out):
    print('\n=== COMUNITA LOUVAIN ===',flush=True)
    with projection(session) as (name, projected):
        # Original algorithm and weights; mutate produces both metrics and
        # node assignments for EXACTLY THE SAME partition, only in RAM.
        config = {'relationshipWeightProperty':'N_ITEM','mutateProperty':'rev_community','maxLevels':10,'maxIterations':10,'tolerance':0.0001,'concurrency':4}
        stats = query(session,'CALL gds.louvain.mutate($name, $config)',
                      name=name,config=config)[0]
        write_json(out/'louvain_execution.json',{'projection':projected,'requested_config':config,'execution_result':stats})
        rows = stream_property(session,name,'rev_community')
    assignments = [{'nodeId':r['nodeId'],'lecturerID':r['lecturerID'],'communityId':int(r['value'])} for r in rows]
    if len(assignments) != projected['nodeCount']:
        raise RuntimeError('Missing community assignments.')
    sizes = Counter(r['communityId'] for r in assignments)
    size_counts = Counter(sizes.values())
    if 'communityCount' in stats and stats['communityCount'] != len(sizes):
        raise RuntimeError('Louvain community count and assignments disagree.')
    write_csv(out/'community_assignments.csv',assignments)
    write_csv(out/'community_sizes.csv',[{'communityId':i,'size':s} for i,s in sorted(sizes.items(),key=lambda x:(-x[1],x[0]))])
    write_csv(out/'community_size_distribution.csv',[{'size':s,'communities':n,'percentage_of_communities':100*n/len(sizes),'lecturers_in_communities':s*n} for s,n in sorted(size_counts.items())])
    summary = {'node_count':len(assignments),'community_count':len(sizes),'largest_community':max(sizes.values()),
               'singleton_communities':size_counts[1],'singleton_percentage_of_communities':100*size_counts[1]/len(sizes),
               'singleton_percentage_of_nodes':100*size_counts[1]/len(assignments),'modularity':stats.get('modularity'),'ranLevels':stats.get('ranLevels')}
    write_json(out/'community_summary.json',summary)
    print(summary,flush=True)


if __name__ == '__main__':
    args = args_for('Louvain weighted')
    with connect(args) as session:
        run(session,args.output/'community')
