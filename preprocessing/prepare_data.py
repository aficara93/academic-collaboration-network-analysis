"""Consolidated preprocessing of local IRIS/U-Gov Excel exports.

Based on the original csv_nodes.py and csv_relationships.py fragments.
The real exports and output CSVs are confidential. Use the synthetic
example for public execution. No external extraction API is assumed.
"""
import argparse
import json
from pathlib import Path
import pandas as pd

ID = 'autore: ID persona (IRIS)'
PUB = ['Handle','Anno di pubblicazione','Tipologia (definita da IRIS)',
       'rivista: denominazione','DOI']
PERSON = [ID,'autore: Nome','autore: Cognome','autore: Codice fiscale']
CLASS = [ID,'autore: Area ministeriale','autore: Settore SSD','autore: Settore concorsuale']
ROSTER = ['Cognome e Nome','Struttura di afferenza']


def author_id(value):
    if pd.isna(value) or not str(value).strip():
        return None
    # IRIS identifiers are integral; Excel may serialize them as floats.
    number = float(value)
    if not number.is_integer():
        raise ValueError('Non-integral IRIS identifier')
    return str(int(number))


def catalog(values, name, key, prefix):
    d = pd.DataFrame({name: values.drop_duplicates().reset_index(drop=True)})
    d[key] = [f'{prefix}{i}' for i in range(len(d))]
    return d


def prepare(iris_file, roster_file, out):
    iris = pd.read_excel(iris_file, usecols=list(dict.fromkeys(PUB+PERSON+CLASS)))
    roster = pd.read_excel(roster_file, usecols=ROSTER)
    iris[ID] = iris[ID].map(author_id)
    authors = iris[PERSON].drop_duplicates().dropna(subset=[ID]).copy()
    authors.columns = ['LecturerID','FirstName','LastName','CF']
    if authors.LecturerID.duplicated().any():
        raise ValueError('Conflicting author metadata for an IRIS ID; resolve against source before import.')
    publications = iris[PUB].drop_duplicates().dropna(subset=['Handle']).copy()
    publications.columns = ['PublicationHandle','PublicationYear','PublicationType','PublicationJournal','PublicationDOI']
    if publications.PublicationHandle.duplicated().any():
        raise ValueError('Conflicting metadata for a publication handle; resolve before import.')
    authored = iris[['Handle',ID]].drop_duplicates().dropna().copy()
    authored.columns = ['PublicationHandle','LecturerID']
    classifications = iris[CLASS].drop_duplicates().copy()
    classifications.columns = ['LecturerID','AreaName','AcademicDisciplineName','ARFName']
    # Normalisation used in the original CSV script: keep the code before " -".
    for name,prefix in [('AreaName','MIN. '),('AcademicDisciplineName','Settore '),('ARFName',None)]:
        s=classifications[name].fillna('N.D.').astype(str)
        if prefix:
            s=s.str.replace(prefix,'',regex=False)
        classifications[name]=s.str.split(' -',n=1).str[0].replace('', 'N.D.')
    classifications = classifications.drop_duplicates()
    # Catalogue mappings remain valid even if the corresponding author ID is missing.
    # A missing ID cannot create a Lecturer endpoint during graph import.
    ad = catalog(classifications.AcademicDisciplineName,'AcademicDisciplineName','AcademicDisciplineID','AD')
    arf = catalog(classifications.ARFName,'ARFName','ARFID','ARF')
    area = catalog(classifications.AreaName,'AreaName','AreaID','A')
    # Exact name matching (not an IRIS-ID match, not probabilistic/fuzzy matching).
    # Reproduce original asymmetric NBSP handling and normalise departments to lowercase.
    names = authors[['LecturerID','FirstName','LastName']].copy()
    names['Cognome e Nome']=(names.LastName.astype(str)+' '+names.FirstName).str.lower()
    roster = roster.dropna(subset=ROSTER).copy()
    roster['Cognome e Nome']=roster['Cognome e Nome'].str.lower().str.replace('\xa0',' ',regex=False)
    roster['DepName']=roster['Struttura di afferenza'].astype(str).str.lower()
    deps = catalog(roster.DepName,'DepName','DepID','D')
    rel_deps = names[['LecturerID','Cognome e Nome']].merge(roster[['Cognome e Nome','DepName']],on='Cognome e Nome')[['LecturerID','DepName']].drop_duplicates()
    files = {'lecturers':authors,'publications':publications,'is_author':authored,
             'relationships':classifications,'ad':ad,'arf':arf,'area':area,
             'departments':deps,'rel_dep':rel_deps}
    out.mkdir(parents=True,exist_ok=True)
    for name,frame in files.items():
        frame.to_csv(out/f'{name}.csv',index=False)
    statistics={'source_records':len(iris),'records_missing_author_id':int(iris[ID].isna().sum()),
        'authors':len(authors),'publications':len(publications),'authorship_relationships':len(authored),
        'AD_nodes':len(ad),'ARF_nodes':len(arf),'Area_nodes':len(area),'Dept_nodes':len(deps),
        'author_discipline_relationships':len(classifications.dropna(subset=['LecturerID'])[['LecturerID','AcademicDisciplineName']].drop_duplicates()),
        'discipline_field_relationships':len(classifications[['AcademicDisciplineName','ARFName']].drop_duplicates()),
        'field_area_relationships':len(classifications[['ARFName','AreaName']].drop_duplicates()),
        'author_department_relationships':len(rel_deps),'authors_with_department':rel_deps.LecturerID.nunique()}
    (out/'preprocessing_summary.json').write_text(json.dumps(statistics,indent=2)+'\n')
    print(json.dumps(statistics,indent=2))
    return statistics


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--iris',type=Path,required=True);p.add_argument('--roster',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();prepare(a.iris,a.roster,a.output)
