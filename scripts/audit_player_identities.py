#!/usr/bin/env python3
"""III-C.1: non-mutating player identity discovery; no permanent IDs assigned."""
import csv
import hashlib
import json
import re
from collections import defaultdict, Counter
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
TABLES = ('passing','receiving','rushing','scrimmage','scoring')

def discover(data, reports, years=range(1970,2026)):
    reports.mkdir(parents=True, exist_ok=True)
    groups = defaultdict(list); by_id = defaultdict(set); by_name = defaultdict(set)
    issues = []; hashes = {}; counts = Counter(); observations = []
    def issue(rule, name='', season='', age='', detail=''):
        issues.append(dict(rule=rule,name=name,season=season,age=age,detail=detail))
    for year in years:
        for table in TABLES:
            path = data / str(year) / table / f'{year}_{table}.csv'
            hashes[str(path.relative_to(data))] = hashlib.sha256(path.read_bytes()).hexdigest()
            with path.open(encoding='utf-8-sig',newline='') as f:
                reader=csv.DictReader(f)
                required={'name_display','age','team_name_abbr','ranker'}
                if not required <= set(reader.fieldnames or []):
                    raise ValueError(f'{path}: missing {required-set(reader.fieldnames or [])}')
                for line,r in enumerate(reader,2):
                    name=r['name_display'].strip()
                    if name=='League Average':
                        counts['summary_rows_skipped']+=1; continue
                    if not name or not r['ranker'].strip().isdigit():
                        issue('INVALID_ROW',name,year,detail=f'{table}:{line}'); continue
                    age=r['age'].strip(); team=r['team_name_abbr'].strip(); pid=(r.get('player_id') or '').strip()
                    if not age.isdigit() or not 15<=int(age)<=65:
                        issue('MISSING_OR_INVALID_AGE',name,year,age,f'{table}:{line}')
                        cohort=''
                    else: cohort=year-int(age)
                    if not team: issue('MISSING_TEAM',name,year,age,f'{table}:{line}')
                    scope='COMBINED' if re.fullmatch(r'\d+TM',team,re.I) else ('TEAM' if team else 'UNKNOWN')
                    o=dict(season=year,table=table,source=str(path.relative_to(data)),line=line,name=name,age=age,team=team,scope=scope,source_player_id=pid,cohort=cohort)
                    observations.append(o); groups[(name,year,age)].append(o)
                    if pid: by_id[pid].add((name,cohort))
                    if cohort!='': by_name[name].add(cohort)
                    counts['source_rows']+=1; counts['rows_with_id' if pid else 'rows_without_id']+=1
    careers=defaultdict(list); seasons=[]
    for (name,year,age),obs in sorted(groups.items()):
        ids={o['source_player_id'] for o in obs if o['source_player_id']}
        teams={o['team'] for o in obs if o['scope']=='TEAM'}
        combined={o['team'] for o in obs if o['scope']=='COMBINED'}
        cohort=obs[0]['cohort']; exact=defaultdict(list)
        for o in obs: exact[(o['table'],o['team'])].append(o)
        duplicate=any(len(v)>1 for v in exact.values())
        if duplicate: issue('DUPLICATE_TABLE_TEAM',name,year,age,str([k for k,v in exact.items() if len(v)>1]))
        if len(ids)>1: issue('MULTIPLE_SOURCE_IDS',name,year,age,'|'.join(sorted(ids)))
        if len(teams)>1 and not combined: issue('MULTI_TEAM_NO_COMBINED',name,year,age,'|'.join(sorted(teams)))
        for code in combined:
            if int(code[:-2])!=len(teams): issue('SPLIT_COUNT_DIFFERENCE',name,year,age,f'{code}; observed teams={len(teams)}')
        status='REVIEW' if duplicate or len(ids)>1 or cohort=='' or any(not o['team'] for o in obs) else ('SOURCE_ID_CANDIDATE' if ids else 'COHORT_CANDIDATE')
        s=dict(name=name,season=year,age=age,cohort=cohort,source_ids='|'.join(sorted(ids)),teams='|'.join(sorted(teams)),combined='|'.join(sorted(combined)),tables='|'.join(sorted({o['table'] for o in obs})),rows=len(obs),status=status)
        seasons.append(s)
        if cohort!='': careers[(name,cohort)].append(s)
    career_rows=[]
    for (name,cohort),ss in sorted(careers.items()):
        ids={p for s in ss for p in s['source_ids'].split('|') if p}
        status='REVIEW' if len(ids)>1 or any(s['status']=='REVIEW' for s in ss) else ('SOURCE_ID_CANDIDATE' if ids else 'COHORT_ONLY')
        if len(ids)>1: issue('COHORT_MULTIPLE_IDS',name,detail=f'{cohort}: {sorted(ids)}')
        career_rows.append(dict(name=name,cohort=cohort,first_season=min(s['season'] for s in ss),last_season=max(s['season'] for s in ss),seasons=len(ss),source_ids='|'.join(sorted(ids)),status=status))
    for pid,keys in sorted(by_id.items()):
        names={n for n,c in keys}; cohorts={c for n,c in keys if c!=''}
        if len(names)>1 or len(cohorts)>1: issue('SOURCE_ID_NAME_OR_COHORT_VARIATION',detail=f'{pid}: {sorted(map(str,keys))}')
    for name,cohorts in sorted(by_name.items()):
        if len(cohorts)>1: issue('NAME_MULTIPLE_COHORTS',name,detail='|'.join(map(str,sorted(cohorts))))
    def write(name, rows, fields):
        with (reports/name).open('w',encoding='utf-8',newline='') as f:
            w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(rows)
    write('player_identity_observations.csv',observations,['season','table','source','line','name','age','team','scope','source_player_id','cohort'])
    write('player_identity_seasons.csv',seasons,['name','season','age','cohort','source_ids','teams','combined','tables','rows','status'])
    write('player_identity_careers.csv',career_rows,['name','cohort','first_season','last_season','seasons','source_ids','status'])
    write('player_identity_findings.csv',issues,['rule','name','season','age','detail'])
    summary=dict(version='III-C.1',files=len(hashes),counts=dict(counts),season_candidates=len(seasons),career_candidates=len(career_rows),distinct_source_ids=len(by_id),season_status=dict(Counter(s['status'] for s in seasons)),career_status=dict(Counter(s['status'] for s in career_rows)),findings=dict(Counter(i['rule'] for i in issues)),input_sha256=hashes)
    (reports/'player_identity_manifest.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps({k:v for k,v in summary.items() if k!='input_sha256'},indent=2))
    return summary

if __name__=='__main__':
    discover(ROOT/'data',ROOT/'reports')
