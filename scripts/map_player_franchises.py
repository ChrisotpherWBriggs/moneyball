#!/usr/bin/env python3
import argparse,csv,json,hashlib,tempfile,os,shutil,re
from pathlib import Path
from collections import Counter,defaultdict
ROOT=Path(__file__).resolve().parent.parent
# Explicit historical names, checked against canonical season registry.
RULES={}
def rule(code,start,end,fid,name): RULES.setdefault(code,[]).append((start,end,fid,name))
for code,fid,name,start in [('ATL','ATL','Atlanta Falcons',1970),('BUF','BUF','Buffalo Bills',1970),('CAR','CAR','Carolina Panthers',1995),('CHI','CHI','Chicago Bears',1970),('CIN','CIN','Cincinnati Bengals',1970),('DAL','DAL','Dallas Cowboys',1970),('DEN','DEN','Denver Broncos',1970),('DET','DET','Detroit Lions',1970),('GNB','GB','Green Bay Packers',1970),('IND','IND','Indianapolis Colts',1984),('JAX','JAX','Jacksonville Jaguars',1995),('KAN','KC','Kansas City Chiefs',1970),('MIA','MIA','Miami Dolphins',1970),('MIN','MIN','Minnesota Vikings',1970),('NOR','NO','New Orleans Saints',1970),('NYG','NYG','New York Giants',1970),('NYJ','NYJ','New York Jets',1970),('PHI','PHI','Philadelphia Eagles',1970),('PIT','PIT','Pittsburgh Steelers',1970),('SEA','SEA','Seattle Seahawks',1976),('SFO','SF','San Francisco 49ers',1970),('TAM','TB','Tampa Bay Buccaneers',1976),('NWE','NE','New England Patriots',1971),('ARI','ARI','Arizona Cardinals',1994),('LAC','LAC','Los Angeles Chargers',2017),('LAR','LAR','Los Angeles Rams',2016),('LVR','LV','Las Vegas Raiders',2020)]: rule(code,start,2025,fid,name)
for args in [('CLE',1970,1995,'CLE','Cleveland Browns'),('CLE',1999,2025,'CLE','Cleveland Browns'),('BAL',1970,1983,'IND','Baltimore Colts'),('BAL',1996,2025,'BAL','Baltimore Ravens'),('HOU',1970,1996,'TEN','Houston Oilers'),('HOU',2002,2025,'HOU','Houston Texans'),('STL',1970,1987,'ARI','St. Louis Cardinals'),('STL',1995,2015,'LAR','St. Louis Rams'),('BOS',1970,1970,'NE','Boston Patriots'),('PHO',1988,1993,'ARI','Phoenix Cardinals'),('RAM',1970,1994,'LAR','Los Angeles Rams'),('SDG',1970,2016,'LAC','San Diego Chargers'),('OAK',1970,1981,'LV','Oakland Raiders'),('OAK',1995,2019,'LV','Oakland Raiders'),('RAI',1982,1994,'LV','Los Angeles Raiders'),('TEN',1997,1998,'TEN','Tennessee Oilers'),('TEN',1999,2025,'TEN','Tennessee Titans'),('WAS',1970,2019,'WAS','Washington Redskins'),('WAS',2020,2021,'WAS','Washington Football Team'),('WAS',2022,2025,'WAS','Washington Commanders')]: rule(*args)
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):
 with p.open(newline='',encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def write(p,fields,rows):
 with p.open('w',newline='',encoding='utf-8') as f:
  w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
def require(ok,msg):
 if not ok: raise ValueError(msg)
def main():
 p=argparse.ArgumentParser();p.add_argument('--reports',type=Path,default=ROOT/'reports');a=p.parse_args();r=a.reports
 t=r/'III-B.1';c=r/'III-C.2';out=r/'III-D.1';require(not out.exists(),'Output already exists')
 tm=t/'canonical_teams_manifest.json';pm=c/'canonical_player_identity_manifest.json';m=json.loads(pm.read_text());n=json.loads(tm.read_text());require(m['version']=='III-C.2' and n['version']=='III-B.1','Wrong parent versions');require(m['raw_replay_verified'] and n['raw_hashes_verified'],'Parents not production verified')
 for folder,manifest in [(t,n),(c,m)]:
  for file,digest in manifest['output_sha256'].items():require(sha(folder/file)==digest,f'Hash mismatch {file}')
 teams=read(t/'canonical_team_seasons.csv');registry={(x['season'],x['franchise_id']):x['team_name'] for x in teams};require(len(registry)==len(teams)==1669,'Team registry count')
 players=read(c/'canonical_players.csv');ids={x['player_id'] for x in players};seasons=read(c/'canonical_player_seasons.csv');ps={(x['player_id'],x['season']) for x in seasons};require(len(ids)==len(players)==m['players'] and len(ps)==len(seasons)==m['player_seasons'],'Parent duplicate/count');require(all(k[0] in ids for k in ps),'Orphan season')
 links=read(c/'canonical_player_identity_links.csv');require(len(links)==m['observations'],'Link count');findings=read(c/'canonical_player_identity_findings.csv');flags=defaultdict(set)
 for x in findings:flags[x['player_id'],x['season']].add(x['rule'])
 mapped=[];rels=defaultdict(list);aliases=Counter();seen=set();keys=set();counts=Counter();combined=defaultdict(set)
 for x in links:
  k=x['player_id'],x['season'];require(k in ps,'Orphan link');ref=x['source'],x['line'];require(ref not in seen,'Duplicate source reference');seen.add(ref);keys.add(k);code=x['team'];year=int(x['season']);fid='';name=''
  if x['scope']=='COMBINED':
   require(re.fullmatch(r'[2-9][0-9]*TM',code),'Invalid combined code');combined[k].add(code)
  else:
   require(x['scope']=='TEAM','Unknown scope');matches=[(f,nm) for lo,hi,f,nm in RULES.get(code,[]) if lo<=year<=hi];require(len(matches)==1,f'Unknown/ambiguous alias {year} {code}');fid,name=matches[0];require(registry.get((x['season'],fid))==name,f'Historical name mismatch {year} {code} {name}');rels[(*k,fid)].append(x);aliases[x['season'],code,fid,name]+=1
  status='REVIEW' if flags[k] else 'MAPPED';counts[x['scope']]+=1;mapped.append(dict(x,franchise_id=fid,team_name=name,relationship_status=status,review_rules='|'.join(sorted(flags[k]))))
 require(keys==ps,'Unrepresented player seasons');rows=[]
 for (pid,season,fid),obs in sorted(rels.items()):
  k=pid,season;rows.append(dict(player_id=pid,season=season,franchise_id=fid,team_name=registry[season,fid],source_abbreviations='|'.join(sorted({x['team'] for x in obs})),tables='|'.join(sorted({x['table'] for x in obs})),observations=len(obs),relationship_status='REVIEW' if flags[k] else 'MAPPED',review_rules='|'.join(sorted(flags[k]))))
 require(sum(x['observations'] for x in rows)==counts['TEAM'],'Relationship count mismatch')
 tmp=Path(tempfile.mkdtemp(prefix='.III-D.1-',dir=r))
 try:
  write(tmp/'canonical_player_team_seasons.csv',list(rows[0]),rows);write(tmp/'canonical_player_franchise_links.csv',list(mapped[0]),mapped)
  write(tmp/'canonical_franchise_aliases.csv',['season','abbreviation','franchise_id','team_name','observations'],[dict(zip(['season','abbreviation','franchise_id','team_name','observations'],(*k,v))) for k,v in sorted(aliases.items())]);write(tmp/'canonical_player_relationship_review.csv',['player_id','season','rule','detail'],findings)
  manifest=dict(version='III-D.1',parents={'III-B.1':sha(tm),'III-C.2':sha(pm)},observations=len(mapped),scope=dict(counts),relationships=len(rows),aliases=len(aliases),distinct_abbreviations=len({k[1] for k in aliases}),combined_player_seasons=len(combined),review_relationships=sum(x['relationship_status']=='REVIEW' for x in rows),review_findings=len(findings),output_sha256={f.name:sha(f) for f in sorted(tmp.iterdir())});(tmp/'canonical_player_franchise_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n');os.rename(tmp,out);print(json.dumps(manifest,indent=2));print('Output:',out)
 finally:
  if tmp.exists():shutil.rmtree(tmp)
if __name__=='__main__':main()
