#!/usr/bin/env python3
"""Moneyball III-B.1: immutable baseline, strict evidence overlay."""
import argparse, csv, hashlib, json, shutil, tempfile
from collections import Counter, defaultdict
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
TD='rushtd rectd prtd krtd frtd ditd otd'.split()
def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):
    with p.open(newline='',encoding='utf-8-sig') as f: return list(csv.DictReader(f))
def require(ok,msg):
    if not ok: raise ValueError(msg)
def write(p,rows):
    with p.open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--reports',type=Path,default=ROOT/'reports'); ap.add_argument('--skip-raw-check',action='store_true',help='Offline verification only; not for production'); a=ap.parse_args(); r=a.reports
    manifest=json.loads((r/'canonical_teams_manifest.json').read_text()); require(manifest['version']=='III-A.1','Wrong baseline version')
    for name,h in manifest['output_sha256'].items(): require(digest(r/name)==h,f'Baseline hash mismatch: {name}')
    if not a.skip_raw_check:
        for name,h in manifest['input_sha256'].items(): require(digest(ROOT/name)==h,f'Raw source changed: {name}')
    teams={(x['season'],x['team_name']):x['franchise_id'] for x in read(r/'canonical_team_seasons.csv')}
    stats=read(r/'canonical_team_statistics.csv'); fields=('season','franchise_id','category','table','field')
    index={tuple(x[f] for f in fields):x for x in stats}; require(len(index)==len(stats)==382948,'Duplicate or missing statistics')
    def key(x,t,f): return (x['season'],teams[x['season'],x['team']],x['category'],t,f)
    def observed(k):
        x=index[k]; return int(x['raw_value']) if x['status']=='OBSERVED' and x['raw_value'].isdigit() else None
    candidates={}; ledger=[]; counts=Counter(); evidence_names=['audit_statistical_identities_evidence.csv','audit_scoring_diagnostics.csv']
    def add(k,status,source):
        require(k not in candidates,f'Duplicate candidate {k}'); x=index[k]; require(x['status']=='UNRESOLVED' and not x['raw_value'].strip() and not x['value'].strip(),f'Not blank {k}'); candidates[k]=(status,source)
    for x in read(r/evidence_names[0]):
        require(x['status']=='APPLIED_PROVISIONALLY' and x['value']=='0','Unexpected evidence'); k=key(x,x['table'],x['field']); s=set(x['sources'].split(';')); require(s in ({'TD_SUM'},{'CROSS_TABLE'},{'TD_SUM','CROSS_TABLE'}),'Unknown evidence')
        if 'TD_SUM' in s:
            require(k[3]=='team_scoring' and k[4] in TD[2:],f'Invalid TD target {k}'); vals=[observed(k[:3]+('team_scoring',f)) for f in TD]; total=observed(k[:3]+('team_scoring','alltd')); require(total is not None and sum(v for v in vals if v is not None)==total and all(v is not None or (f in TD[2:] and not index[k[:3]+('team_scoring',f)]['raw_value'].strip()) for f,v in zip(TD,vals)),f'TD evidence failed {k}')
        if 'CROSS_TABLE' in s:
            mapping={('team_scoring','prtd'):('returns','punt_ret_td'),('team_scoring','krtd'):('returns','kick_ret_td'),('passing','pass_int'):('team_stats','pass_int')}; require(observed(k[:3]+mapping[k[3:]])==0,f'Cross-table evidence failed {k}')
        add(k,'CORROBORATED' if len(s)==2 else 'INFERRED' if 'TD_SUM' in s else 'CROSS_TABLE',x['sources'])
    for x in read(r/evidence_names[1]):
        if x['status']!='STRUCTURAL_ZERO_CANDIDATE': continue
        f,limit={'historical_two_pt_md':('two_pt_md',1994),'historical_def_two_pt':('def_two_pt',2015)}[x['rule']]; require(int(x['season'])<limit and x['candidate']=='0','Invalid structural evidence'); add(key(x,'team_scoring',f),'STRUCTURAL_ZERO',x['rule'])
    for k,(status,source) in candidates.items():
        x=index[k]; x['value']='0'; x['status']=status; counts[status]+=1; ledger.append({**dict(zip(fields,k)),'raw_value':x['raw_value'],'value':'0','status':status,'evidence':source,'source':x['source']})
    require(counts==Counter(CORROBORATED=4808,CROSS_TABLE=25,INFERRED=5081,STRUCTURAL_ZERO=3954),f'Unexpected recovery counts {counts}')
    after=Counter(x['status'] for x in stats); require(after['UNRESOLVED']==21439 and after['OBSERVED']==347641,'Unexpected coverage')
    dest=r/'III-B.1'; require(not dest.exists(),f'Output exists: {dest}'); tmp=Path(tempfile.mkdtemp(prefix='.III-B-',dir=r))
    try:
        for name in manifest['output_sha256']:
            if name!='canonical_team_statistics.csv': shutil.copyfile(r/name,tmp/name)
        write(tmp/'canonical_team_statistics.csv',stats); write(tmp/'canonical_recovery_ledger.csv',ledger)
        summary={'version':'III-B.1','parent':'III-A.1','parent_manifest_sha256':digest(r/'canonical_teams_manifest.json'),'raw_hashes_verified':not a.skip_raw_check,'policy':'TD and cross-table zeros; historical structural zeros; all safety deferred','recoveries':dict(counts),'statistical_status':dict(after),'evidence_sha256':{n:digest(r/n) for n in evidence_names},'output_sha256':{p.name:digest(p) for p in sorted(tmp.iterdir())}}
        (tmp/'canonical_teams_manifest.json').write_text(json.dumps(summary,indent=2)+'\n'); tmp.rename(dest)
    finally:
        if tmp.exists(): shutil.rmtree(tmp)
    print(json.dumps(summary,indent=2)); print(f'Output: {dest}')
if __name__=='__main__': main()
