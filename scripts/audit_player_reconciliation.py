#!/usr/bin/env python3
"""III-D.3 read-only diagnostic; candidates are not applied."""
import argparse,csv,json,hashlib,tempfile,os,shutil,re
from pathlib import Path
from collections import Counter,defaultdict
from decimal import Decimal,InvalidOperation
ROOT=Path(__file__).resolve().parent.parent
ADD=set('games games_started pass_cmp pass_att pass_yds pass_td pass_int pass_first_down pass_sacked pass_sacked_yds comebacks gwd targets rec rec_yds rec_td rec_first_down rush_att rush_yds rush_td rush_first_down touches yds_from_scrimmage rush_receive_td fumbles punt_ret_td kick_ret_td fumbles_rec_td def_int_td other_td total_td two_pt_md def_two_pt xpm xpa fgm fga safety_md scoring'.split())
MAX={'pass_long','rec_long','rush_long'}
# Fumbles and games are intentionally excluded from cross-table recovery.
CROSS=ADD-{'fumbles','games','games_started'} | MAX
RATES={
 'pass_cmp_pct':('pass_cmp','pass_att',100),'pass_td_pct':('pass_td','pass_att',100),'pass_int_pct':('pass_int','pass_att',100),
 'pass_yds_per_att':('pass_yds','pass_att',1),'pass_yds_per_cmp':('pass_yds','pass_cmp',1),'pass_yds_per_g':('pass_yds','games',1),
 'rec_yds_per_rec':('rec_yds','rec',1),'rec_per_g':('rec','games',1),'rec_yds_per_g':('rec_yds','games',1),'catch_pct':('rec','targets',100),'rec_yds_per_tgt':('rec_yds','targets',1),
 'rush_yds_per_att':('rush_yds','rush_att',1),'rush_yds_per_g':('rush_yds','games',1),'rush_att_per_g':('rush_att','games',1),'yds_per_touch':('yds_from_scrimmage','touches',1),'points_per_g':('scoring','games',1)}
SUMS={'touches':('rec','rush_att'),'yds_from_scrimmage':('rec_yds','rush_yds'),'rush_receive_td':('rush_td','rec_td')}
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest() if hasattr(hashlib,'file_digest') else _sha(f)
def _sha(f):
 h=hashlib.sha256()
 for b in iter(lambda:f.read(1048576),b''):h.update(b)
 return h.hexdigest()
def rows(p):
 with p.open(newline='',encoding='utf-8-sig') as f:yield from csv.DictReader(f)
def need(ok,msg):
 if not ok:raise ValueError(msg)
def num(s):
 try:
  n=Decimal(s.strip());return n if n.is_finite() else None
 except (InvalidOperation,AttributeError):return None
def audit(parent,links_path,out):
 mp=parent/'canonical_player_statistics_manifest.json';m=json.loads(mp.read_text());need(m['version']=='III-D.2','Wrong parent version')
 for n,h in m['output_sha256'].items():need(sha(parent/n)==h,'Hash mismatch '+n)
 dm=links_path.parent/'canonical_player_franchise_manifest.json';d=json.loads(dm.read_text());need(sha(dm)==m['parents']['III-D.1'],'Link parent mismatch');need(sha(links_path)==d['output_sha256'][links_path.name],'Link hash mismatch')
 links=defaultdict(list);teams=defaultdict(set);review=set();provisional=set()
 for x in rows(links_path):
  k=(x['player_id'],x['season']);links[(*k,x['table'])].append(x)
  if x['scope']=='TEAM':teams[k].add(x['franchise_id'])
  if x['relationship_status']=='REVIEW':review.add(k)
  if x['identity_status']=='COHORT_ONLY':provisional.add(k)
 decisions={(x['player_id'],x['season'],x['table']):x for x in rows(parent/'canonical_player_annual_selection.csv')}
 need(set(decisions)==set(links),'Selection coverage mismatch')
 counts=Counter();inventory=Counter();candidates=defaultdict(set);conflicts=set();details={};findings=0
 # Process one season at a time using compact per-record dictionaries, input sorted by source year.
 def season_groups(path):
  import itertools
  for y,it in itertools.groupby(rows(path),lambda x:x['season']):
   groups=defaultdict(dict)
   for x in it:
    k=(x['player_id'],x['franchise_id'],x['table']);f=x['field'];need(f not in groups[k],'Duplicate field '+str(k));groups[k][f]=x['value'];inventory[x['table'],f,x['status']]+=1
   yield y,groups
 with (out/'player_reconciliation_findings.csv').open('w',newline='') as ff:
  w=csv.writer(ff);w.writerow(['season','player_id','franchise_id','table','field','rule','status','actual','expected','evidence'])
  def emit(y,p,f,t,field,rule,status,actual='',expected='',evidence=''):
   nonlocal findings
   counts[y,rule,status]+=1
   if status not in ('PASS','UNAVAILABLE','NOT_APPLICABLE'):
    w.writerow([y,p,f,t,field,rule,status,actual,expected,evidence]);findings+=1
   key=(y,p,f,t,field)
   if status=='CANDIDATE':candidates[key].add(str(expected));details.setdefault(key,[]).append(rule+':'+evidence)
   if status=='MISMATCH':conflicts.add(key)
  def check(y,p,f,t,field,rule,record,expected,evidence,tol=Decimal(0),recover=True):
   if field not in record or expected is None:emit(y,p,f,t,field,rule,'UNAVAILABLE');return
   raw=record[field];actual=num(raw)
   if actual is None:
    status='INVALID' if raw.strip() else ('CANDIDATE' if recover and (p,y) not in review and (p,y) not in provisional else 'WITHHELD')
   else:status='PASS' if abs(actual-expected)<=tol else 'MISMATCH'
   emit(y,p,f,t,field,rule,status,raw,expected,evidence)
  import itertools
  for aa,tt in itertools.zip_longest(season_groups(parent/'canonical_player_season_statistics.csv'),season_groups(parent/'canonical_player_team_statistics.csv')):
   need(aa and tt and aa[0]==tt[0],'Season stream mismatch');y,A=aa;_,T=tt
   for G in (A,T):
    by=defaultdict(dict)
    for (p,f,t),r in G.items():
     by[p,f][t]=r
     for field,(n,dn,mul) in RATES.items():
      if field not in r:continue
      a,b=num(r.get(n,'')),num(r.get(dn,''));expected=a*mul/b if a is not None and b is not None and b>0 else None
      check(y,p,f,t,field,'RATE',r,expected,n+'/'+dn,Decimal('.050001'),False)
     for field,parts in SUMS.items():
      if field not in r:continue
      vals=[num(r.get(i,'')) for i in parts];check(y,p,f,t,field,'IDENTITY_SUM',r,sum(vals) if None not in vals else None,'+'.join(parts))
    for (p,f),tables in by.items():
     for field in CROSS:
      present={t:r for t,r in tables.items() if field in r}
      if len(present)<2:continue
      vals={num(r[field]) for r in present.values() if r[field].strip()}
      if None in vals or len(vals)>1:
       for t,r in present.items():emit(y,p,f,t,field,'CROSS_TABLE','MISMATCH',r[field],'','|'.join(sorted(present)))
      elif vals:
       for t,r in present.items():check(y,p,f,t,field,'CROSS_TABLE',r,next(iter(vals)),'|'.join(sorted(s for s in present if present[s][field].strip())))
   for (p,f,t),r in A.items():
    dec=decisions[p,y,t]
    if dec['status']!='OBSERVED_COMBINED':continue
    obs=links[p,y,t];combined=[x for x in obs if x['scope']=='COMBINED'];splits=[x for x in obs if x['scope']=='TEAM'];fs={x['franchise_id'] for x in splits};match=re.fullmatch(r'(\d+)TM',combined[0]['team'],re.I) if len(combined)==1 else None
    complete=bool(match and int(match[1])==len(fs)==len(splits) and fs==teams[p,y] and (p,y) not in review)
    if not complete:emit(y,p,'',t,'','SPLIT_COMPLETENESS','INCOMPLETE',len(fs),match[1] if match else '', '|'.join(sorted(fs)));continue
    for field in (ADD|MAX)&r.keys():
     vals=[num(T.get((p,s,t),{}).get(field,'')) for s in sorted(fs)]
     expected=(max(vals) if field in MAX else sum(vals)) if vals and None not in vals else None
     check(y,p,'',t,field,'SPLIT_MAX' if field in MAX else 'SPLIT_SUM',r,expected,'|'.join(sorted(fs)),recover=field not in {'games','games_started','fumbles'})
   for (p,sy,t),dec in decisions.items():
    if sy==y and dec['status']=='ANNUAL_UNRESOLVED':emit(y,p,'',t,'','ANNUAL_SELECTION','WITHHELD',dec['observations'],'','No explicit annual record; no inferred completeness')
   print('Audited',y,flush=True)
 def write(name,header,data):
  with (out/name).open('w',newline='') as f:w=csv.writer(f);w.writerow(header);w.writerows(data)
 write('player_reconciliation_summary.csv',['season','rule','status','count'],[(*k,v) for k,v in sorted(counts.items())]);write('player_field_inventory.csv',['table','field','status','count'],[(*k,v) for k,v in sorted(inventory.items())])
 write('player_recovery_candidates.csv',['season','player_id','franchise_id','table','field','candidate_values','status','evidence'],[(*k,'|'.join(sorted(v)),'REVIEW_CONFLICT' if len(v)!=1 or k in conflicts else 'PROPOSED',';'.join(details[k])) for k,v in sorted(candidates.items())])
 result=dict(version='III-D.3',parent_sha256=sha(mp),findings=findings,candidate_cells=len(candidates),field_rows=sum(inventory.values()),counts=dict(Counter({})),output_sha256={p.name:sha(p) for p in out.iterdir()});result['counts']={f'{rule}:{status}':sum(v for (y,r,s),v in counts.items() if (r,s)==(rule,status)) for rule,status in sorted({(r,s) for y,r,s in counts})};(out/'player_reconciliation_manifest.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
def main():
 p=argparse.ArgumentParser();p.add_argument('--reports',type=Path,default=ROOT/'reports');p.add_argument('--parent',type=Path);a=p.parse_args();r=a.reports;out=r/'III-D.3';need(not out.exists(),'Output exists');tmp=Path(tempfile.mkdtemp(prefix='.III-D.3-',dir=r))
 try:audit(a.parent or r/'III-D.2',r/'III-D.1'/'canonical_player_franchise_links.csv',tmp);os.rename(tmp,out)
 finally:
  if tmp.exists():shutil.rmtree(tmp)
if __name__=='__main__':main()
