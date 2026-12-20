"""Common-split missing-link benchmark. No persistent database writes.
Requires Neo4j GDS 2.5.2, neo4j Python driver, numpy, pandas, networkx, scikit-learn.
All methods use the same feature graph and test pairs. Classifiers additionally
use a disjoint labelled training set. AUCPR is trapezoidal PR area, not AP.
"""
import argparse, getpass, json, time, uuid, platform, os
from pathlib import Path
import numpy as np
import pandas as pd
import networkx as nx
import sklearn
from sklearn.metrics import roc_auc_score, precision_recall_curve, auc, average_precision_score
from sklearn.linear_model import LogisticRegression
from sklearn.neural_network import MLPClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import GridSearchCV, StratifiedKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


def load_graph(edges_file, nodes_file, example=False):
    nodes = sorted(set(pd.read_csv(nodes_file).iloc[:, 0].astype(float).astype(int)))
    idx = {v:i for i,v in enumerate(nodes)}
    df = pd.read_csv(edges_file)
    edges = sorted({tuple(sorted((idx[int(float(u))], idx[int(float(v))]))) for u,v in df.iloc[:,:2].itertuples(index=False,name=None)})
    if any(u == v for u,v in edges): raise ValueError('Self-loop')
    if not example and (len(nodes),len(edges)) != (4146,30177): raise ValueError(f'Unexpected graph: {len(nodes)}, {len(edges)}')
    return nodes, np.asarray(edges,dtype=np.int64)


def split(edges,n,seed):
    rng=np.random.default_rng(seed)
    p=edges[rng.permutation(len(edges))]
    nt=int(.25*len(p)); nr=int(.60*(len(p)-nt))
    test,train,feature=p[:nt],p[nt:nt+nr],p[nt+nr:]
    forbidden={tuple(x) for x in edges}; neg=[]; seen=set()
    if n*(n-1)//2-len(forbidden)<nt+nr: raise ValueError('Not enough negative pairs in graph')
    while len(neg)<nt+nr:
        u,v=sorted(rng.integers(n,size=2))
        pair=(int(u),int(v))
        if u!=v and pair not in forbidden and pair not in seen:
            seen.add(pair);neg.append(pair)
    neg=np.asarray(neg,dtype=np.int64)
    sets=[{tuple(x) for x in a} for a in (test,train,feature,neg[:nt],neg[nt:])]
    assert all(not a&b for i,a in enumerate(sets) for b in sets[i+1:])
    return feature,train,test,neg[nt:],neg[:nt]


def embeddings(session,db_ids,feature):
    name='lp_comparative_'+uuid.uuid4().hex
    rels=[[int(db_ids[u]),int(db_ids[v])] for u,v in feature]
    rels += [[v,u] for u,v in rels]
    try:
        rec=session.run('''CALL gds.graph.project.cypher($name,
          'UNWIND $ids AS id RETURN id',
          'UNWIND $rels AS r RETURN r[0] AS source, r[1] AS target',
          {parameters:{ids:$ids,rels:$rels},validateRelationships:true})
          YIELD nodeCount,relationshipCount RETURN nodeCount,relationshipCount''',name=name,ids=db_ids,rels=rels).single()
        assert rec['nodeCount']==len(db_ids) and rec['relationshipCount']==2*len(feature)
        rows=session.run('''CALL gds.fastRP.stream($name,{embeddingDimension:256,randomSeed:42,concurrency:1})
          YIELD nodeId,embedding RETURN nodeId,embedding''',name=name)
        byid={r['nodeId']:r['embedding'] for r in rows}
        E=np.asarray([byid[i] for i in db_ids],dtype=np.float64)
        assert E.shape==(len(db_ids),256) and np.isfinite(E).all()
        return E
    finally:
        session.run('CALL gds.graph.drop($name,false) YIELD graphName RETURN graphName',name=name).consume()


def topo(G,pairs):
    # CN matches the revised topology benchmark (plain common-neighbor count).
    for name,fn in [('JC',nx.jaccard_coefficient),('AA',nx.adamic_adar_index),('PA',nx.preferential_attachment)]:
        yield name,np.asarray([s for _,_,s in fn(G,pairs)])
    yield 'CN',np.asarray([len(G[u].keys() & G[v].keys()) for u,v in pairs])


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--edges',default='coauthors_network.csv');p.add_argument('--nodes',default='lecturer_ids.csv')
    p.add_argument('--repeats',type=int,default=1);p.add_argument('--seed',type=int,default=42)
    p.add_argument('--uri',default='bolt://localhost:7687');p.add_argument('--user',default='neo4j');p.add_argument('--database',default='neo4j');p.add_argument('--output',default='lp_comparative_results');p.add_argument('--jobs',type=int,default=1)
    p.add_argument('--example',action='store_true',help='Allow the smaller synthetic dataset')
    a=p.parse_args(); assert a.repeats>0
    from neo4j import GraphDatabase
    nodes,edges=load_graph(a.edges,a.nodes,a.example);n=len(nodes)
    out=Path(a.output);out.mkdir(parents=True,exist_ok=True)
    if (out/'runs.csv').exists(): raise ValueError('Choose a new output directory to avoid overwriting results')
    rows=[];counts=[]
    with GraphDatabase.driver(a.uri,auth=(a.user,os.environ.get('NEO4J_PASSWORD') or getpass.getpass('Neo4j password: '))) as driver, driver.session(database=a.database) as session:
        version=session.run('RETURN gds.version() AS version').single()['version']
        if version!='2.5.2': raise ValueError(f'Expected GDS 2.5.2, got {version}')
        mapping={}
        for r in session.run('MATCH (l:Lecturer) RETURN l.lecturerID AS lid,id(l) AS nid'):
            lid = int(float(r['lid']))
            if lid in mapping: raise ValueError('Duplicate lecturerID')
            mapping[lid]=r['nid']
        if set(mapping)!=set(nodes): raise ValueError('Database and CSV lecturer populations differ')
        db_ids=[mapping[v] for v in nodes]
        (out/'config.json').write_text(json.dumps(dict(args=vars(a),gds=version,python=platform.python_version(),sklearn=sklearn.__version__,numpy=np.__version__,networkx=nx.__version__,embedding_dimension=256,embedding_seed=42,negative_ratio=1,pr_area='trapezoidal',feature_fraction_of_non_test=.4),indent=2))
        for seed in range(a.seed,a.seed+a.repeats):
            start=time.monotonic(); f,tr,te,ntr,nte=split(edges,n,seed)
            train=np.vstack([tr,ntr]);test=np.vstack([te,nte]);yt=np.r_[np.ones(len(tr)),np.zeros(len(ntr))];y=np.r_[np.ones(len(te)),np.zeros(len(nte))]
            G=nx.Graph();G.add_nodes_from(range(n));G.add_edges_from(f.tolist())
            counts.append(dict(seed=seed,feature_edges=len(f),train_positive=len(tr),train_negative=len(ntr),test_positive=len(te),test_negative=len(nte),feature_isolates=nx.number_of_isolates(G)))
            np.savez_compressed(out/f'split_{seed}.npz',nodes=nodes,feature=f,train=train,train_labels=yt,test=test,test_labels=y)
            print(f'Seed {seed}: {counts[-1]}',flush=True)
            scores=dict(topo(G,test.tolist()))
            E=embeddings(session,db_ids,f)
            X=E[train[:,0]]*E[train[:,1]];T=E[test[:,0]]*E[test[:,1]]
            cv=StratifiedKFold(3,shuffle=True,random_state=seed)
            models=[('LR',make_pipeline(StandardScaler(),LogisticRegression(max_iter=500,random_state=seed)),{'logisticregression__C':[.01,1,100]}),('MLP',make_pipeline(StandardScaler(),MLPClassifier(hidden_layer_sizes=(4,2),alpha=.5,max_iter=500,random_state=seed)),{}),('RF',RandomForestClassifier(n_estimators=100,random_state=seed,n_jobs=1),{'max_depth':[2,6,10]})]
            params={}
            for name,model,grid in models:
                print(f'  {name}',flush=True)
                if grid:
                    model=GridSearchCV(model,grid,scoring='average_precision',cv=cv,n_jobs=a.jobs,error_score='raise')
                model.fit(X,yt);scores[name]=model.predict_proba(T)[:,1]
                params[name]=model.best_params_ if grid else {'hidden_layer_sizes':[4,2],'alpha':.5,'max_iter':500}
            (out/f'models_{seed}.json').write_text(json.dumps(params,indent=2))
            for name,s in scores.items():
                precision,recall,_=precision_recall_curve(y,s)
                rows.append(dict(seed=seed,method=name,AUROC=roc_auc_score(y,s),AUCPR=auc(recall,precision),AP=average_precision_score(y,s)))
            pd.DataFrame(dict(source=np.asarray(nodes)[test[:,0]],target=np.asarray(nodes)[test[:,1]],label=y,**scores)).to_csv(out/f'scores_{seed}.csv',index=False)
            df=pd.DataFrame(rows);df.to_csv(out/'runs.csv',index=False);pd.DataFrame(counts).to_csv(out/'counts.csv',index=False)
            summary=df.groupby('method')[['AUROC','AUCPR','AP']].agg(['count','mean','std']);summary.columns=['_'.join(c) for c in summary.columns];summary=summary.reindex(['JC','AA','PA','CN','LR','MLP','RF']);summary.to_csv(out/'summary.csv')
            print(f'Completed in {time.monotonic()-start:.1f}s\n{summary}',flush=True)

if __name__=='__main__':main()
