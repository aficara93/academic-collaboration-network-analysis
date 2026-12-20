from common import args_for, connect, projection, query, stream_property, write_csv, write_json


def run(session, out):
    print('\n=== CENTRALITA ===', flush=True)
    metadata = {}
    merged = {}
    with projection(session) as (name, projected):
        metadata['projection'] = projected
        specs = [
            ('degree', 'degree', {}),
            ('betweenness', 'betweenness', {}),
            ('pagerank_weighted', 'pageRank', {'relationshipWeightProperty':'N_ITEM','dampingFactor':0.85,'maxIterations':20,'tolerance':1e-7}),
            ('strength', 'degree', {'relationshipWeightProperty':'N_ITEM'}),
            ('pagerank_unweighted', 'pageRank', {'dampingFactor':0.85,'maxIterations':20,'tolerance':1e-7}),
            ('pagerank_weighted_200','pageRank',{'relationshipWeightProperty':'N_ITEM','dampingFactor':0.85,'maxIterations':200,'tolerance':1e-7}),
            ('pagerank_unweighted_200','pageRank',{'dampingFactor':0.85,'maxIterations':200,'tolerance':1e-7}),
        ]
        for label, algo, config in specs:
            print(f'Calcolo {label}...', flush=True)
            # Same original algorithm and weight configuration; mutate keeps
            # the result only in this temporary in-memory graph and returns
            # configuration, so scores and diagnostics come from one run.
            prop = 'rev_' + label
            stats = query(session, f'CALL gds.{algo}.mutate($name, $config)',
                          name=name, config={**config,'mutateProperty':prop})[0]
            metadata[label] = {'requested_config':config,'execution_result':stats}
            rows = stream_property(session,name,prop)
            if len(rows) != projected['nodeCount']:
                raise RuntimeError(f'{label}: got {len(rows)} nodes, expected {projected["nodeCount"]}')
            ranking = sorted(rows,key=lambda row:(-row['value'], row['nodeId']))
            records = [{'rank':i,'nodeId':row['nodeId'],'lecturerID':row['lecturerID'],
                        'score':row['value']} for i,row in enumerate(ranking,1)]
            write_csv(out/(label+'.csv'), records)
            for row in rows:
                current = merged.setdefault(row['nodeId'],{k:row[k] for k in ('nodeId','lecturerID')})
                current[label] = row['value']
            write_json(out/'centrality_config.json',metadata)
    write_csv(out/'centrality_all.csv',[merged[n] for n in sorted(merged)])
    print('Centralità completate.',flush=True)


if __name__ == '__main__':
    args = args_for('Centralita Neo4j GDS')
    with connect(args) as session:
        run(session,args.output/'centrality')
