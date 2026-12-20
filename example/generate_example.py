"""Deterministic, wholly fictional IRIS/roster example (no real personal data)."""
import argparse, itertools, random, sys
from collections import Counter,defaultdict
from pathlib import Path
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'preprocessing'))
from prepare_data import prepare,ID,PUB,PERSON,CLASS,ROSTER


def generate(root):
    rng=random.Random(42);n=160;authors=list(range(1,n+1));groups={i:(i-1)%4 for i in authors}
    first={i:2016 if i<=120 or i>154 else 2017+(i-121)%4 for i in authors}
    isolated=set(range(155,161)); records=[];pid=0;past=set()
    def pub(year,ids):
        nonlocal pid
        pid+=1
        for i in ids:
            if i is None:
                person={ID:None,'autore: Nome':None,'autore: Cognome':None,'autore: Codice fiscale':None,
                        'autore: Area ministeriale':'N.D.','autore: Settore SSD':'N.D.','autore: Settore concorsuale':'N.D.'}
            else:
                g=groups[i];missing=i%7==0 or (i%13==0 and year==2016)
                person={ID:i,'autore: Nome':f'Author{i:03d}','autore: Cognome':'Synthetic','autore: Codice fiscale':None,
                        'autore: Area ministeriale':'N.D.' if missing else f'MIN. AREA {g+1:02d} - Fictional area',
                        'autore: Settore SSD':'N.D.' if missing else f'Settore SYN/{g+1:02d} - Fictional discipline',
                        'autore: Settore concorsuale':'N.D.' if missing else f'{g+1:02d}/S1 - Fictional field'}
            records.append(dict(zip(PUB,[f'SYNTH-{pid}',year,'Journal article','Synthetic journal',None]),**person))
    for y in range(2016,2022):
        active=[i for i in authors if first[i]<=y and i not in isolated]
        for i in authors:
            if first[i]==y:pub(y,[i])
        possible=list(itertools.combinations(active,2));new=[p for p in possible if p not in past]
        same=[p for p in new if groups[p[0]]==groups[p[1]]];cross=[p for p in new if groups[p[0]]!=groups[p[1]]]
        chosen=rng.sample(same,min(170,len(same)))+rng.sample(cross,25)
        repeated=rng.sample(sorted(past),min(50,len(past)))
        for p in chosen+repeated:pub(y,p)
        past.update(chosen)
        # Multi-author publications test clique projection and repeated authorship.
        for g in range(4):
            triple=rng.sample([i for i in active if groups[i]==g],3);pub(y,triple)
            past.update(tuple(sorted(p)) for p in itertools.combinations(triple,2))
    pub(2020,[None]);records.extend(records[:12])
    roster=[]
    for i in authors:
        if i%6:
            roster.append([f'Synthetic Author{i:03d}',f'Fictional Department {groups[i]+1}'])
    roster.append(['Synthetic Author001','Fictional Department 2'])
    root.mkdir(parents=True,exist_ok=True)
    raw=root/'raw';raw.mkdir(exist_ok=True)
    pd.DataFrame(records).to_excel(raw/'iris_example.xlsx',index=False)
    pd.DataFrame(roster,columns=ROSTER).to_excel(raw/'roster_example.xlsx',index=False)
    prepare(raw/'iris_example.xlsx',raw/'roster_example.xlsx',root/'csv')
    # Generate identical analysis inputs directly from prepared CSVs so that
    # the NetworkX-only branches can be tested without Neo4j.
    pubs=pd.read_csv(root/'csv/publications.csv');wrote=pd.read_csv(root/'csv/is_author.csv')
    annual=set();weights=Counter();firsts={}
    bypub=defaultdict(set)
    for r in wrote.itertuples(index=False):bypub[r.PublicationHandle].add(int(r.LecturerID))
    for r in pubs.itertuples(index=False):
        year=int(r.PublicationYear);ids=sorted(bypub[r.PublicationHandle])
        for i in ids:firsts[i]=min(firsts.get(i,year),year)
        for u,v in itertools.combinations(ids,2):weights[u,v]+=1;annual.add((year,u,v))
    out=root/'prediction_inputs';out.mkdir(exist_ok=True)
    pd.DataFrame(sorted(firsts),columns=['lecturerID']).to_csv(out/'lecturer_ids.csv',index=False)
    pd.DataFrame([(u,v,w) for (u,v),w in sorted(weights.items())],columns=['source','target','weight']).to_csv(out/'coauthors_network.csv',index=False)
    pd.DataFrame(sorted(annual),columns=['year','source','target']).to_csv(out/'annual_coauthors.csv',index=False)
    pd.DataFrame(sorted(firsts.items()),columns=['lecturerID','firstPublicationYear']).to_csv(out/'author_first_year.csv',index=False)
    print('Synthetic graph:',len(firsts),'authors,',len(weights),'distinct collaboration ties.')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,default=Path(__file__).resolve().parent);a=p.parse_args();generate(a.output)
