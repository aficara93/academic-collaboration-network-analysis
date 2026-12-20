import argparse
from common import DEFAULT_OUTPUT, write_json


def run(root):
    import networkx as nx
    import pandas as pd
    import math
    print('\n=== ANALISI DI SENSIBILITA AI PESI ===',flush=True)
    out = root/'sensitivity'
    out.mkdir(parents=True,exist_ok=True)
    nodes = pd.read_csv(root/'audit'/'lecturers.csv',dtype={'lecturerID':str})
    edges = pd.read_csv(root/'audit'/'collaboration_edges.csv')
    centrality = pd.read_csv(root/'centrality'/'centrality_all.csv',dtype={'lecturerID':str})
    G = nx.Graph()
    G.add_nodes_from(nodes.nodeId.astype(int))
    if len(G) != len(nodes) or len(centrality) != len(nodes):
        raise ValueError('Node counts/identifiers do not agree.')
    for row in edges.itertuples(index=False):
        a,b = int(row.source),int(row.target)
        w = float(row.weight)
        if a==b or G.has_edge(a,b) or not math.isfinite(w) or w<=0:
            raise ValueError('Invalid or duplicate collaboration edge; inspect the audit.')
        if a not in G or b not in G:
            raise ValueError('Unknown endpoint in collaboration edges.')
        G.add_edge(a,b,weight=w,distance=1.0/w)
    if set(centrality.nodeId) != set(G):
        raise ValueError('Audit and GDS node sets differ.')
    print('NetworkX:',nx.__version__,'— betweenness esatta: senza pesi, poi distanza 1/N_ITEM.',flush=True)
    # Calculate both betweenness variants with the same implementation
    # and scaling (unordered pairs, no normalization, no sampling).
    # Floating-point shortest path distances can affect exact ties.
    print('Betweenness unweighted (NetworkX)...',flush=True)
    bu=nx.betweenness_centrality(G,normalized=False,weight=None)
    print('Betweenness weighted (NetworkX): puo richiedere alcuni minuti...',flush=True)
    bw=nx.betweenness_centrality(G,normalized=False,weight='distance')
    df=centrality.drop(columns=['firstName','lastName'],errors='ignore').copy()
    df['betweenness_nx_unweighted']=df.nodeId.map(bu)
    df['betweenness_nx_weighted_inverse']=df.nodeId.map(bw)
    df['degree_nx']=df.nodeId.map(dict(G.degree()))
    df['strength_nx']=df.nodeId.map(dict(G.degree(weight='weight')))
    df.to_csv(out/'sensitivity_scores.csv',index=False)
    pairs=[
        ('degree_vs_betweenness','degree','betweenness'),
        ('degree_vs_weighted_pagerank','degree','pagerank_weighted'),
        ('betweenness_vs_weighted_pagerank','betweenness','pagerank_weighted'),
        ('pagerank_weighted_convergence','pagerank_weighted','pagerank_weighted_200'),
        ('pagerank_unweighted_convergence','pagerank_unweighted','pagerank_unweighted_200'),
        ('degree_vs_strength','degree','strength'),
        ('pagerank_unweighted_vs_weighted','pagerank_unweighted','pagerank_weighted'),
        ('betweenness_unweighted_vs_weighted','betweenness_nx_unweighted','betweenness_nx_weighted_inverse'),
        ('betweenness_gds_vs_nx_unweighted','betweenness','betweenness_nx_unweighted'),
    ]
    results=[]
    for label,a,b in pairs:
        rank_a=df[a].rank(method='average')
        rank_b=df[b].rank(method='average')
        rho=rank_a.corr(rank_b)
        top_a=set(df.sort_values([a,'nodeId'],ascending=[False,True]).head(10).nodeId)
        top_b=set(df.sort_values([b,'nodeId'],ascending=[False,True]).head(10).nodeId)
        results.append({'comparison':label,'all_nodes_spearman':rho,'top10_overlap':len(top_a&top_b),
                        'top10_overlap_fraction':len(top_a&top_b)/10})
    pd.DataFrame(results).to_csv(out/'sensitivity_summary.csv',index=False)
    # Compare numeric conventions for the original unweighted GDS scores.
    positive=df[df.betweenness_nx_unweighted>0]
    ratios=positive.betweenness/positive.betweenness_nx_unweighted
    metadata={'networkx_version':nx.__version__,'pandas_version':pd.__version__,
              'node_count':len(G),'edge_count':G.number_of_edges(),'weight_to_distance':'1.0 / N_ITEM',
              'betweenness_normalized':False,'betweenness_sampled':False,
              'spearman_ties':'average rank','top10_ties':'ascending internal nodeId (deterministic)',
              'max_abs_degree_gds_vs_nx':float((df.degree-df.degree_nx).abs().max()),
              'max_abs_strength_gds_vs_nx':float((df.strength-df.strength_nx).abs().max()),
              'gds_to_nx_unweighted_betweenness_ratio_min':float(ratios.min()) if len(ratios) else None,
              'gds_to_nx_unweighted_betweenness_ratio_max':float(ratios.max()) if len(ratios) else None}
    write_json(out/'sensitivity_metadata.json',metadata)
    print(pd.DataFrame(results).to_string(index=False),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description='Sensibilita delle centralita ai pesi, dai CSV gia esportati')
    p.add_argument('--output',type=__import__('pathlib').Path,default=DEFAULT_OUTPUT)
    args=p.parse_args()
    run(args.output)
