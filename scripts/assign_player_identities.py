#!/usr/bin/env python3
"""III-C.2: deterministic identity assignment, preserving observation provenance."""
import csv, json, hashlib, uuid, tempfile, shutil
from pathlib import Path
from collections import defaultdict, Counter
ROOT=Path(__file__).resolve().parent.parent
NS=uuid.UUID('c294b52e-53d8-4e19-9f51-13862a9a70e2')
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):
    with p.open(newline='',encoding='utf-8-sig') as f: return list(csv.DictReader(f))
def require(ok,msg):
    if not ok: raise ValueError(msg)
def build(reports,data=None):
    parent=reports/'player_identity_manifest.json'; m=json.loads(parent.read_text())
    require(m['version']=='III-C.1','Wrong parent version')
    if data is not None:
        require(len(m['input_sha256'])==280,'Unexpected input count')
        for p,h in m['input_sha256'].items(): require(sha(data/p)==h,f'Raw hash mismatch: {p}')
        from audit_player_identities import discover
        with tempfile.TemporaryDirectory() as d:
            discover(data,Path(d))
            for n in ('observations','seasons','careers','findings'):
                p=f'player_identity_{n}.csv'
                require(sha(reports/p)==sha(Path(d)/p),f'Discovery replay mismatch: {p}')
    obs=read(reports/'player_identity_observations.csv')
    require(len(obs)==m['counts']['source_rows'],'Observation count mismatch')
    require(len({(o['source'],o['line']) for o in obs})==len(obs),'Duplicate source rows')
    career=defaultdict(set); exact=defaultdict(set); idgroups=defaultdict(set)
    def ck(o): return (o['name'],o['cohort'])
    def ek(o): return (o['name'],o['season'],o['age'],o['team'])
    for o in obs:
        p=o['source_player_id']; career[ck(o)]
        require(o['cohort'] and int(o['season'])-int(o['age'])==int(o['cohort']),'Invalid cohort')
        if p: career[ck(o)].add(p); exact[ek(o)].add(p); idgroups[p].add(ck(o))
    require(all(len(v)==1 for v in idgroups.values()),'Source ID name/cohort conflict')
    require(len(career)==m['career_candidates'] and len(idgroups)==m['distinct_source_ids'],'Candidate count mismatch')
    players={}; links=[]; seasons=defaultdict(list); unresolved=[]
    for o in obs:
        p=o['source_player_id']; ids=career[ck(o)]; e=exact[ek(o)]
        if p: status='SOURCE_ID'
        elif len(e)==1 and o['scope']=='TEAM': p=next(iter(e)); status='TEAM_MATCH'
        elif len(ids)==1: p=next(iter(ids)); status='CAREER_MATCH'
        elif not ids: status='COHORT_ONLY'
        else: status='UNRESOLVED'
        key=['PFR',p] if p else ['COHORT',*ck(o)]
        uid='' if status=='UNRESOLVED' else str(uuid.uuid5(NS,json.dumps(key,ensure_ascii=False)))
        link={**o,'player_id':uid,'assigned_source_id':p,'identity_status':status}; links.append(link)
        if not uid: unresolved.append(link); continue
        players.setdefault(uid,dict(player_id=uid,name=o['name'],cohort=o['cohort'],source_player_id=p,identity_status='SOURCE_ANCHORED' if p else 'PROVISIONAL_COHORT'))
        seasons[(uid,o['season'])].append(link)
    ss=[]; findings=[]
    for (uid,y),rr in sorted(seasons.items()):
        teams=sorted({r['team'] for r in rr if r['scope']=='TEAM'}); combined=sorted({r['team'] for r in rr if r['scope']=='COMBINED'})
        counts=Counter((r['table'],r['team']) for r in rr)
        if any(v>1 for v in counts.values()): findings.append(dict(player_id=uid,season=y,rule='DUPLICATE_TABLE_TEAM',detail=str([k for k,v in counts.items() if v>1])))
        if len(teams)>1 and not combined: findings.append(dict(player_id=uid,season=y,rule='MULTI_TEAM_NO_COMBINED',detail='|'.join(teams)))
        for c in combined:
            if int(c[:-2])!=len(teams): findings.append(dict(player_id=uid,season=y,rule='SPLIT_COUNT_DIFFERENCE',detail=f'{c}: {len(teams)}'))
        ss.append(dict(player_id=uid,season=y,age=rr[0]['age'],teams='|'.join(teams),combined='|'.join(combined),observations=len(rr)))
    out=reports/'III-C.2'; require(not out.exists(),f'Output already exists: {out}')
    tmp=Path(tempfile.mkdtemp(prefix='.III-C.2-',dir=reports))
    try:
        def write(n,rows,fields):
            with (tmp/n).open('w',newline='',encoding='utf-8') as f:
                w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(rows)
        write('canonical_players.csv',sorted(players.values(),key=lambda r:r['player_id']),list(next(iter(players.values()))))
        write('canonical_player_identity_links.csv',links,list(links[0]))
        write('canonical_player_seasons.csv',ss,list(ss[0]))
        write('canonical_player_identity_unresolved.csv',unresolved,list(links[0]))
        write('canonical_player_identity_findings.csv',findings,['player_id','season','rule','detail'])
        result=dict(version='III-C.2',parent_manifest_sha256=sha(parent),raw_replay_verified=data is not None,players=len(players),player_seasons=len(ss),observations=len(links),identity_status=dict(Counter(r['identity_status'] for r in links)),player_status=dict(Counter(r['identity_status'] for r in players.values())),findings=dict(Counter(r['rule'] for r in findings)),output_sha256={p.name:sha(p) for p in sorted(tmp.iterdir())})
        (tmp/'canonical_player_identity_manifest.json').write_text(json.dumps(result,indent=2)+'\n'); tmp.rename(out)
    finally:
        if tmp.exists(): shutil.rmtree(tmp)
    print(json.dumps(result,indent=2)); return result
if __name__=='__main__': build(ROOT/'reports',ROOT/'data')
