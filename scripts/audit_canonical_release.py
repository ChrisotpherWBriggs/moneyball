#!/usr/bin/env python3
"""III-E: read-only release gate; run from scripts/ in Moneyball."""
import argparse,csv,json,hashlib,tempfile,os,shutil
from pathlib import Path
from collections import Counter,defaultdict
from decimal import Decimal
ROOT=Path(__file__).resolve().parent.parent

def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
def need(ok,msg):
 if not ok:raise ValueError(msg)
def rows(p):
 with p.open(encoding='utf-8-sig',newline='') as f:
  yield from csv.DictReader(f)
def index(p,keys):
 d={}
 for x in rows(p):
  k=tuple(x[i] for i in keys);need(k not in d,f'Duplicate {p.name}: {k}');d[k]=x
 return d

def audit(r,data,out):
 specs={'III-A.1':('','canonical_teams_manifest.json'),'III-B.1':('III-B.1','canonical_teams_manifest.json'),'III-C.1':('','player_identity_manifest.json'),'III-C.2':('III-C.2','canonical_player_identity_manifest.json'),'III-D.1':('III-D.1','canonical_player_franchise_manifest.json'),'III-D.2':('III-D.2','canonical_player_statistics_manifest.json'),'III-D.3':('III-D.3','player_reconciliation_manifest.json')}
 m={};paths={};hashes={};checks=[]
 def passed(name,count):checks.append((name,count,'PASS'));print(name,count,flush=True)
 for v,(folder,name) in specs.items():
  p=r/folder/name;paths[v]=p.parent;m[v]=json.loads(p.read_text());hashes[v]=sha(p);need(m[v]['version']==v,'Version '+v)
  for n,h in m[v].get('output_sha256',{}).items():need(sha(p.parent/n)==h,'Output hash '+v+'/'+n)
 passed('Manifest output fingerprints',sum(len(x.get('output_sha256',{})) for x in m.values()))
 for child,parent,key in [('III-B.1','III-A.1','parent_manifest_sha256'),('III-C.2','III-C.1','parent_manifest_sha256'),('III-D.2','III-C.1','discovery_sha256'),('III-D.3','III-D.2','parent_sha256')]:need(m[child][key]==hashes[parent],'Parent mismatch '+child)
 for child in ('III-D.1','III-D.2'):
  for parent,h in m[child]['parents'].items():need(h==hashes[parent],'Parent mismatch '+child+'/'+parent)
 passed('Manifest dependency chain',7)
 raw={}
 for v in ('III-A.1','III-C.1'):
  for n,h in m[v]['input_sha256'].items():
   p=data/(n[5:] if n.startswith("data/") else n);need(sha(p)==h,'Raw hash '+n);raw[n]=h
 passed('Raw input fingerprints',len(raw))
 for n,h in m['III-B.1']['evidence_sha256'].items():need(sha(r/n)==h,'Recovery evidence '+n)
 b,c,d,e,g=[paths[v] for v in ('III-B.1','III-C.2','III-D.1','III-D.2','III-D.3')]
 F=index(b/'canonical_franchises.csv',['franchise_id']);S=index(b/'canonical_team_seasons.csv',['season','franchise_id']);L=index(b/'canonical_league_seasons.csv',['season']);P=index(c/'canonical_players.csv',['player_id']);PS=index(c/'canonical_player_seasons.csv',['player_id','season']);TS=index(d/'canonical_player_team_seasons.csv',['player_id','season','franchise_id']);A=index(d/'canonical_franchise_aliases.csv',['season','abbreviation'])
 need((len(F),len(S),len(L),len(P),len(PS),len(TS))==(32,1669,56,9983,35485,36102),'Registry counts')
 totals=defaultdict(Counter)
 for (y,f),x in S.items():
  need((f,) in F and (y,) in L,'Team foreign key');need(int(x['games'])==sum(int(x[k]) for k in ('wins','losses','ties')),'WLT');need(int(x['points_for'])-int(x['points_against'])==int(x['point_diff']),'Point diff')
  for k in ('games','wins','losses','ties','points_for','points_against'):totals[y][k]+=int(x[k])
 for (y,),x in L.items():
  t=totals[y];need(t['wins']==t['losses'] and t['points_for']==t['points_against'] and t['games']%2==0,'League balance '+y)
  for k,j in [('games','games'),('wins','wins'),('losses','losses'),('ties','ties'),('pf','points_for'),('pa','points_against')]:need(int(x[k])==t[j],'League total '+y+'/'+k)
  need(abs(Decimal(x['points_per_team_game'])-Decimal(t['points_for'])/t['games'])<Decimal('1e-20'),'League PPG')
 for p,y in PS:need((p,) in P and (y,) in L,'Player season FK')
 for p,y,f in TS:need((p,y) in PS and (y,f) in S,'Player team FK')
 passed('Registry and league checks',sum(map(len,(F,S,L,P,PS,TS))))
 I=index(c/'canonical_player_identity_links.csv',['source','line']);D=index(d/'canonical_player_franchise_links.csv',['source','line']);need(I.keys()==D.keys(),'Link keys');tc=Counter();pc=Counter();groups=defaultdict(list);teams=defaultdict(set);combined=set()
 for ref,x in D.items():
  need(all(x[k]==v for k,v in I[ref].items()),'Identity lineage '+str(ref));p,y,f=x['player_id'],x['season'],x['franchise_id'];need((p,y) in PS,'Link FK');pc[p,y]+=1;groups[p,y,x['table']].append(x)
  if x['scope']=='TEAM':
   need((p,y,f) in TS and A[y,x['team']]['franchise_id']==f,'Team link FK');tc[p,y,f]+=1;teams[p,y].add(f)
  else:need(x['scope']=='COMBINED' and not f,'Combined scope');combined.add((p,y))
 need(tc==Counter({k:int(x['observations']) for k,x in TS.items()}) and pc==Counter({k:int(x['observations']) for k,x in PS.items()}),'Observation counts')
 passed('Identity and franchise lineage',len(D))
 decisions=index(e/'canonical_player_annual_selection.csv',['player_id','season','table']);need(decisions.keys()==groups.keys(),'Annual groups');chosen={}
 for k,obs in groups.items():
  x=decisions[k];co=[z for z in obs if z['scope']=='COMBINED'];sel=co[0] if len(co)==1 else obs[0] if not co and len(obs)==1 and len(teams[k[:2]])==1 and k[:2] not in combined and obs[0]['relationship_status']!='REVIEW' else None
  status='OBSERVED_COMBINED' if len(co)==1 else 'MULTIPLE_COMBINED' if len(co)>1 else 'OBSERVED_SINGLE_TEAM' if sel else 'ANNUAL_UNRESOLVED';need(x['status']==status and int(x['observations'])==len(obs),'Selection '+str(k));need((x['source'],x['line'])==((sel['source'],sel['line']) if sel else ('','')),'Selection reference')
  if sel:chosen[sel['source'],sel['line']]=status
 schemas={x['source']:set(x['fields'].split('|')) for x in rows(e/'canonical_player_statistical_schemas.csv')};inventory=Counter();fieldcounts=Counter()
 # Compare each output directly to raw source values, one raw file cached at a time.
 for scope,name in [('ANNUAL','canonical_player_season_statistics.csv'),('TEAM','canonical_player_team_statistics.csv')]:
  seen=defaultdict(set);last=None;rr={}
  for x in rows(e/name):
   ref=x['source'],x['line'];z=D[ref];field=x['field'];need(field in schemas[ref[0]] and field not in seen[ref],'Field schema/duplicate');seen[ref].add(field)
   need(all(x[k]==z[k] for k in ('player_id','season','table','identity_status','relationship_status','review_rules')),'Stat lineage')
   need(x['franchise_id']==(z['franchise_id'] if scope=='TEAM' else '') and (z['scope']=='TEAM' if scope=='TEAM' else ref in chosen),'Stat scope');need(x['annual_selection']==chosen.get(ref,''),'Selection lineage')
   if last!=ref[0]:rr={str(i):v for i,v in enumerate(rows(data/ref[0]),2)};last=ref[0]
   val=rr[ref[1]][field];need(x['raw_value']==val and x['value']==(val if val.strip() else '') and x['status']==('OBSERVED' if val.strip() else 'UNRESOLVED'),'Raw value mismatch '+str(ref))
   inventory[x['table'],field,x['status']]+=1;fieldcounts[scope,x['status']]+=1
  expected={k for k,z in D.items() if (z['scope']=='TEAM' if scope=='TEAM' else k in chosen)};need(seen.keys()==expected and all(v==schemas[k[0]] for k,v in seen.items()),'Field coverage '+scope)
  passed(scope+' raw field lineage',sum(len(v) for v in seen.values()))
 need(inventory==Counter({(x['table'],x['field'],x['status']):int(x['count']) for x in rows(g/'player_field_inventory.csv')}),'Inventory mismatch')
 # Team recovery ledger and baseline equality.
 key=['season','franchise_id','category','table','field'];base=index(paths['III-A.1']/'canonical_team_statistics.csv',key);ledger=index(b/'canonical_recovery_ledger.csv',key);enh=index(b/'canonical_team_statistics.csv',key);need(base.keys()==enh.keys() and ledger.keys()<=base.keys(),'Team stats keys')
 for k,x in enh.items():
  old=base[k];need(k[:2] in S,'Team stat FK')
  if k in ledger:
   z=ledger[k];need(old['status']=='UNRESOLVED' and not old['raw_value'] and not old['value'] and x==dict(old,value=z['value'],status=z['status']) and z['source']==old['source'],'Recovery lineage')
  else:need(x==old,'Unapproved team change')
 passed('Team statistical lineage',len(enh))
 findings=list(rows(g/'player_reconciliation_findings.csv'));need(len(findings)==m['III-D.3']['findings'],'Finding count');summary=Counter()
 for x in rows(g/'player_reconciliation_summary.csv'):summary[x['rule']+':'+x['status']]+=int(x['count'])
 need(dict(summary)==m['III-D.3']['counts'],'Summary mismatch');need(len(list(rows(g/'player_recovery_candidates.csv')))==m['III-D.3']['candidate_cells'],'Candidate count')
 exceptions=[]
 for x in findings:exceptions.append(dict(domain='PLAYER_STAT',season=x['season'],player_id=x['player_id'],franchise_id=x['franchise_id'],table=x['table'],field=x['field'],rule=x['rule'],status=x['status'],detail=json.dumps(x,sort_keys=True)))
 for x in rows(c/'canonical_player_identity_findings.csv'):exceptions.append(dict(domain='IDENTITY',season=x.get('season',''),player_id=x.get('player_id',''),franchise_id='',table='',field='',rule=x.get('rule',''),status='REVIEW',detail=json.dumps(x,sort_keys=True)))
 for k,x in enh.items():
  if x['status']=='UNRESOLVED':exceptions.append(dict(domain='TEAM_STAT',season=k[0],player_id='',franchise_id=k[1],table=k[3],field=k[4],rule='MISSING_VALUE',status='UNRESOLVED',detail=json.dumps(x,sort_keys=True)))
 passed('Diagnostic report reconciliation',len(findings))
 def write(n,header,items):
  with (out/n).open('w',newline='',encoding='utf-8') as f:w=csv.writer(f);w.writerow(header);w.writerows(items)
 write('release_checks.csv',['check','count','status'],checks)
 header=['domain','season','player_id','franchise_id','table','field','rule','status','detail'];write('release_exceptions.csv',header,([x[k] for k in header] for x in exceptions))
 policy={'annual':'Use selected observed annual rows only; no sum of annual and franchise values','identity':'Exclude PROVISIONAL_COHORT from strict identity-dependent analysis; review flagged seasons','rates':'Recalculate from validated components; undefined denominator stays null','missing':'Never blanket fill zero; awards are optional metadata','team':'Use observed and approved recoveries with provenance; unresolved stays null','limitations':'Diagnostic exceptions retained; no claim of external historical accuracy or exhaustive mathematical rules'}
 (out/'release_eligibility_policy.json').write_text(json.dumps(policy,indent=2)+'\n')
 manifest=dict(version='III-E.1',status='PASS_WITH_DOCUMENTED_LIMITATIONS',parents=hashes,raw_inputs=len(raw),checks=len(checks),exceptions=len(exceptions),field_status={':'.join(k):v for k,v in fieldcounts.items()},output_sha256={p.name:sha(p) for p in out.iterdir()});(out/'canonical_release_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n');print(json.dumps(manifest,indent=2))

def main():
 p=argparse.ArgumentParser();p.add_argument('--reports',type=Path,default=ROOT/'reports');p.add_argument('--data',type=Path,default=ROOT/'data');a=p.parse_args();out=a.reports/'III-E.1';need(not out.exists(),'Release already exists');tmp=Path(tempfile.mkdtemp(prefix='.III-E-',dir=a.reports))
 try:audit(a.reports,a.data,tmp);os.rename(tmp,out)
 finally:
  if tmp.exists():shutil.rmtree(tmp)
if __name__=='__main__':main()
