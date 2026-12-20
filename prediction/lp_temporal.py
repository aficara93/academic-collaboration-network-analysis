"""Chronological first-observed coauthorship benchmark; no database required.
Shared random projection with degree-normalized neighborhood propagation (not GDS FastRP).
"""
import argparse,json,platform
from pathlib import Path
import numpy as np
import pandas as pd
import networkx as nx
import scipy.sparse as sp
import sklearn
from sklearn.base import clone
from sklearn.metrics import roc_auc_score,precision_recall_curve,auc,average_precision_score
from sklearn.linear_model import LogisticRegression
from sklearn.neural_network import MLPClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import GridSearchCV,StratifiedKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

def load(a):
    d=pd.read_csv(a.edges); n=pd.read_csv(a.nodes)
    ids=n.lecturerID.astype(int); assert ids.is_unique
    first=dict(zip(ids,n.firstPublicationYear.astype(int)))
    annual={}
    for y,g in d.groupby('year'):
        pairs=[tuple(sorted((int(u),int(v)))) for u,v in zip(g.source,g.target)]
        assert len(set(pairs))==len(pairs) and all(u!=v and first[u]<=y and first[v]<=y for u,v in pairs)
        annual[int(y)]=set(pairs)
    if not a.example: assert len(first)==4146 and len(set.union(*annual.values()))==30177
    return first,annual

def snapshot(first,annual,y):
    nodes=sorted(u for u,t in first.items() if t<y)
    hist=set.union(*(e for t,e in annual.items() if t<y))
    eligible=set(nodes); new=annual[y]-hist
    pos=sorted((u,v) for u,v in new if u in eligible and v in eligible)
    G=nx.Graph();G.add_nodes_from(nodes);G.add_edges_from(hist)
    assert set(G)==eligible
    return G,pos,annual[y],dict(year=y,nodes=len(nodes),historical_edges=len(hist),new_total=len(new),repeated=len(annual[y]&hist),eligible_new=len(pos),excluded_new=len(new)-len(pos))

def negatives(G,annual,k,rng):
    nodes=np.array(sorted(G)); seen=set()
    blocked={tuple(sorted(e)) for e in G.edges()} | {tuple(sorted(e)) for e in annual if e[0] in G and e[1] in G}
    if len(nodes)*(len(nodes)-1)//2-len(blocked)<k: raise ValueError('Not enough eligible negatives')
    while len(seen)<k:
        u,v=sorted(map(int,rng.choice(nodes,2,replace=False)))
        if not G.has_edge(u,v) and (u,v) not in annual: seen.add((u,v))
    return sorted(seen)

def embed(G,basis):
    nodes=sorted(G); R=np.stack([basis[u] for u in nodes]); A=nx.to_scipy_sparse_array(G,nodelist=nodes,dtype=float,format='csr')
    deg=np.asarray(A.sum(axis=1)).ravel(); P=sp.diags(1/np.maximum(deg,1))@A
    H=R.copy(); E=R.copy()
    for _ in range(3):
        H=P@H; E+=H
    E/=np.maximum(np.linalg.norm(E,axis=1,keepdims=True),1e-12)
    return E,{u:i for i,u in enumerate(nodes)}

def features(E,idx,pairs):
    p=np.array([(idx[u],idx[v]) for u,v in pairs]);return E[p[:,0]]*E[p[:,1]]

def topo(G,pairs):
    scores={name:np.array([s for _,_,s in fn(G,pairs)]) for name,fn in [('JC',nx.jaccard_coefficient),('AA',nx.adamic_adar_index),('PA',nx.preferential_attachment)]}
    scores['CN']=np.array([len(G[u].keys() & G[v].keys()) for u,v in pairs]);return scores

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--edges',default='exportpy2.csv');p.add_argument('--nodes',default='exportpy3.csv');p.add_argument('--repeats',type=int,default=1);p.add_argument('--seed',type=int,default=42);p.add_argument('--output',default='temporal_preliminary');p.add_argument('--jobs',type=int,default=1);p.add_argument('--check-only',action='store_true');p.add_argument('--example',action='store_true');a=p.parse_args();assert a.repeats>0
    first,annual=load(a); snaps={y:snapshot(first,annual,y) for y in (2019,2020,2021)}
    for s in snaps.values():print(s[3],flush=True)
    if a.check_only:return
    out=Path(a.output);out.mkdir(parents=True,exist_ok=True)
    if any(out.iterdir()):raise ValueError('Choose an empty output directory')
    # Independent random vectors assigned to IDs, shared across all snapshots.
    # No graph information from future years enters the basis.
    basis={u:np.random.default_rng(np.random.SeedSequence([42,u])).standard_normal(256) for u in first}
    em={y:embed(s[0],basis) for y,s in snaps.items()}
    pd.DataFrame([s[3] for s in snaps.values()]).to_csv(out/'counts.csv',index=False)
    (out/'config.json').write_text(json.dumps(dict(args=vars(a),python=platform.python_version(),sklearn=sklearn.__version__,networkx=nx.__version__,numpy=np.__version__,embedding='shared ID-seeded Gaussian projection; sum of 0-3 row-normalized adjacency propagations; L2 normalization',dimension=256,embedding_seed=42,negative_ratio=1,pr_area='trapezoidal',task='first observed link; known endpoints; one-year horizon',topological_features=['JC','AA','PA','CN']),indent=2))
    rows=[]
    for y in (2020,2021):
        G,tr,at,_=snaps[y-1]; T,te,ae,_=snaps[y]
        for seed in range(a.seed,a.seed+a.repeats):
            rng=np.random.default_rng(np.random.SeedSequence([seed,y])); train=tr+negatives(G,at,len(tr),rng);test=te+negatives(T,ae,len(te),rng)
            yt=np.r_[np.ones(len(tr)),np.zeros(len(tr))];labels=np.r_[np.ones(len(te)),np.zeros(len(te))]
            X=features(*em[y-1],train);Z=features(*em[y],test);scores=topo(T,test)
            cv=StratifiedKFold(3,shuffle=True,random_state=seed)
            models=[('LR',make_pipeline(StandardScaler(),LogisticRegression(max_iter=500,random_state=seed)),{'logisticregression__C':[.01,1,100]}),('MLP',make_pipeline(StandardScaler(),MLPClassifier(hidden_layer_sizes=(4,2),alpha=.5,max_iter=500,random_state=seed)),{}),('RF',RandomForestClassifier(n_estimators=100,random_state=seed,n_jobs=1),{'max_depth':[2,6,10]})]
            train_topo=topo(G,train)
            cols=['JC','AA','PA','CN']
            Xtop=np.column_stack([train_topo[c] for c in cols]); Ztop=np.column_stack([scores[c] for c in cols])
            params={}
            for suffix,train_x,test_x in [('',X,Z),('_topo',Xtop,Ztop)]:
                for name,base,grid in models:
                    model=clone(base)
                    if grid:model=GridSearchCV(model,grid,scoring='average_precision',cv=cv,n_jobs=a.jobs,error_score='raise')
                    model.fit(train_x,yt); key=name+suffix
                    scores[key]=model.predict_proba(test_x)[:,1];params[key]=model.best_params_ if grid else {'hidden_layer_sizes':[4,2],'alpha':.5,'max_iter':500}
            for name,s in scores.items():
                precision,recall,_=precision_recall_curve(labels,s);rows.append(dict(test_year=y,seed=seed,method=name,AUROC=roc_auc_score(labels,s),AUCPR=auc(recall,precision),AP=average_precision_score(labels,s)))
            pd.DataFrame(dict(source=[u for u,v in train],target=[v for u,v in train],label=yt)).to_csv(out/f'train_{y}_{seed}.csv',index=False)
            pd.DataFrame(dict(source=[u for u,v in test],target=[v for u,v in test],label=labels,**scores)).to_csv(out/f'scores_{y}_{seed}.csv',index=False)
            (out/f'models_{y}_{seed}.json').write_text(json.dumps(params,indent=2))
            df=pd.DataFrame(rows);df.to_csv(out/'runs.csv',index=False);summary=df.groupby(['test_year','method'])[['AUROC','AUCPR','AP']].agg(['count','mean','std']);summary.columns=['_'.join(c) for c in summary.columns];summary.to_csv(out/'summary.csv');print(y,seed,flush=True)
    print(summary)
if __name__=='__main__':main()
