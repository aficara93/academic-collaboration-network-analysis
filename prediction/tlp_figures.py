"""Repeated missing-link reconstruction on an undirected, unweighted graph.
Usage: python tlp_figures.py coauthors_network.csv --nodes lecturer_ids.csv --repeats 30
Optional --nodes nodes.csv: one column of node IDs with header, including isolates.
"""
import argparse, time
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from pathlib import Path
import numpy as np
import pandas as pd
import networkx as nx
from scipy import sparse
from sklearn.metrics import roc_auc_score, average_precision_score, precision_recall_curve, auc, roc_curve


def interpolate_curve(x, y, grid):
    # Collapse repeated x coordinates to the upper endpoint of vertical segments.
    unique, inverse = np.unique(x, return_inverse=True)
    upper = np.full(len(unique), -np.inf)
    np.maximum.at(upper, inverse, y)
    return np.interp(grid, unique, upper)


def plot_curves(curves, rows, p, grid, out):
    names = {'CN':'Common Neighbors', 'JC':'Jaccard Coefficient',
             'AA':'Adamic–Adar', 'PA':'Preferential Attachment'}
    data = pd.DataFrame(rows)
    for kind, metric, xlabel, ylabel in [
        ('roc','AUROC','False Positive Rate','True Positive Rate'),
        ('pr','AUCPR','Recall','Precision')]:
        fig, ax = plt.subplots(figsize=(6.4,4.8))
        records = []
        for name in names:
            values = np.asarray(curves[kind][name])
            mean = values.mean(axis=0)
            sd = values.std(axis=0, ddof=1) if len(values)>1 else np.zeros_like(mean)
            scores = data.loc[data.algorithm == name, metric]
            line, = ax.plot(grid, mean, label=f'{names[name]} ({metric}={scores.mean():.3f})')
            ax.fill_between(grid, np.clip(mean-sd,0,1), np.clip(mean+sd,0,1), color=line.get_color(), alpha=.15)
            records.extend(dict(algorithm=name, x=x, mean=y, sd=z) for x,y,z in zip(grid,mean,sd))
        if kind == 'roc':
            ax.plot([0,1],[0,1], '--', color='gray', linewidth=1)
        else:
            baseline = data.positive.iloc[0]/(data.positive.iloc[0]+data.negative.iloc[0])
            ax.axhline(baseline, linestyle='--', color='gray', linewidth=1, label='Random baseline')
        ax.set(xlim=(0,1), ylim=(0,1.02), xlabel=xlabel, ylabel=ylabel,
               title=f'Percentage of removed edges: {p:.0%}')
        ax.legend(loc='lower right' if kind=='roc' else 'upper right', fontsize=8)
        fig.tight_layout()
        stem = out/f'{kind}_{round(p*100)}'
        fig.savefig(stem.with_suffix('.png'), dpi=300, bbox_inches='tight')
        fig.savefig(stem.with_suffix('.pdf'), bbox_inches='tight')
        plt.close(fig)
        pd.DataFrame(records).to_csv(out/f'{stem.name}_curve.csv',index=False)


def run(args):
    df = pd.read_csv(args.csv, header=0, names=['source','target','weight'], dtype={'source':str,'target':str})
    G = nx.from_pandas_edgelist(df, 'source','target')
    if args.nodes:
        G.add_nodes_from(pd.read_csv(args.nodes,dtype=str).iloc[:,0].dropna())
    if nx.number_of_selfloops(G):
        raise ValueError('Unexpected self-loops')
    nodes = sorted(G.nodes()); n = len(nodes)
    idx = {v:i for i,v in enumerate(nodes)}
    edges = np.array(sorted(tuple(sorted((idx[u],idx[v]))) for u,v in G.edges()), dtype=np.int32)
    m = len(edges)
    i,j = np.triu_indices(n,1)
    original = np.zeros((n,n),dtype=bool)
    original[edges[:,0],edges[:,1]]=True
    print(f'Nodes={n}, edges={m}, components={nx.number_connected_components(G)}',flush=True)
    rows=[]; out=Path(args.output); out.mkdir(parents=True,exist_ok=True)
    grid = np.linspace(0,1,2001)
    for p in args.fractions:
        curves = {kind:{name:[] for name in ("CN","JC","AA","PA")} for kind in ("roc","pr")}
        first_row = len(rows)
        for seed in range(args.seed,args.seed+args.repeats):
            start=time.perf_counter()
            perm=np.random.default_rng(seed).permutation(m)
            k=int(p*m); train=edges[perm[k:]]
            u,v=train.T
            A=sparse.csr_matrix((np.ones(2*len(train)),(np.r_[u,v],np.r_[v,u])),shape=(n,n))
            deg=np.asarray(A.sum(axis=1)).ravel()
            keep=np.ones((n,n),dtype=bool);keep[u,v]=False
            mask=keep[i,j]; x,y=i[mask],j[mask]; labels=original[x,y]
            assert labels.sum()==k
            cn=(A@A).toarray()[x,y]
            denom=deg[x]+deg[y]-cn
            jc=np.divide(cn,denom,out=np.zeros_like(cn),where=denom>0)
            w=np.zeros(n); w[deg>1]=1/np.log(deg[deg>1])
            aa=(A@sparse.diags(w)@A).toarray()[x,y]
            pa=deg[x]*deg[y]
            for name,scores in [('CN',cn),('JC',jc),('AA',aa),('PA',pa)]:
                precision,recall,_=precision_recall_curve(labels,scores)
                fpr,tpr,_ = roc_curve(labels,scores)
                curves['roc'][name].append(interpolate_curve(fpr,tpr,grid))
                curves['pr'][name].append(interpolate_curve(recall,precision,grid))
                rows.append(dict(removal=p,seed=seed,algorithm=name,nodes=n,training_edges=m-k,positive=int(labels.sum()),negative=int((~labels).sum()),AUROC=roc_auc_score(labels,scores),AUCPR=auc(recall,precision),AP=average_precision_score(labels,scores)))
            elapsed=time.perf_counter()-start
            for row in rows[-4:]: row['run_seconds']=elapsed
            pd.DataFrame(rows).to_csv(out/'runs.csv',index=False)
            print(f'{p:.0%}, seed {seed}: {elapsed:.2f} s',flush=True)
        plot_curves(curves, rows[first_row:], p, grid, out)
    data=pd.DataFrame(rows)
    summary=data.groupby(['removal','algorithm']).agg(repeats=('seed','count'),positive=('positive','first'),negative=('negative','first'),AUROC_mean=('AUROC','mean'),AUROC_sd=('AUROC','std'),AUCPR_mean=('AUCPR','mean'),AUCPR_sd=('AUCPR','std'),AP_mean=('AP','mean'),AP_sd=('AP','std')).reset_index()
    summary.to_csv(out/'summary.csv',index=False)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('csv');p.add_argument('--nodes');p.add_argument('--repeats',type=int,default=10);p.add_argument('--seed',type=int,default=42);p.add_argument('--fractions',type=float,nargs='+',default=[.2,.5,.7,.9]);p.add_argument('--output',default='tlp_results_figures');run(p.parse_args())
