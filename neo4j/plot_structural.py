"""Generate structural ranking and community size plots from run_all exports.

Ranked individuals are labelled by identifiers rather than personal names.
This reproduces the quantitative content, not the precise original figure style.
"""
import argparse
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter
import pandas as pd

def save(fig,out,name):
    fig.tight_layout()
    for ext in ('png','pdf'):
        fig.savefig(out/f'{name}.{ext}',dpi=300,bbox_inches='tight')
    plt.close(fig)

def run(root,out):
    out.mkdir(parents=True,exist_ok=True)
    metrics=[('degree','Degree centrality'),('betweenness','Betweenness centrality'),('pagerank_weighted','Weighted PageRank')]
    fig,axes=plt.subplots(1,3,figsize=(11,4.2))
    for (key,label),ax in zip(metrics,axes):
        frame=pd.read_csv(root/'centrality'/f'{key}.csv',dtype={'lecturerID':str})
        top=frame.head(10).iloc[::-1]
        ax.barh(top.lecturerID,top.score)
        ax.set_title(label); ax.set_xlabel('Score')
        f,a=plt.subplots(figsize=(6,4))
        a.plot(frame['rank'],frame.score)
        a.set(xlabel='Rank',ylabel=label)
        save(f,out,f'{key}_ranking')
    save(fig,out,'top10')
    sizes=pd.read_csv(root/'community'/'community_sizes.csv')['size']
    maximum=int(sizes.max())
    bounds=[(1,1)]+[(lo,min(lo+49 if lo>2 else 50,maximum)) for lo in [2]+list(range(51,maximum+1,50)) if lo<=maximum]
    labels=[str(a) if a==b else f'{a}–{b}' for a,b in bounds]
    percentages=[100*sizes.between(a,b).sum()/len(sizes) for a,b in bounds]
    f,a=plt.subplots(figsize=(8,5))
    a.bar(labels,percentages)
    a.set(xlabel='Community Size',ylabel='Percentage of Communities')
    a.yaxis.set_major_formatter(PercentFormatter(100,decimals=0))
    save(f,out,'community_sizes')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--input',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();run(a.input,a.output)
