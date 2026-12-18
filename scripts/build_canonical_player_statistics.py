#!/usr/bin/env python3
"""III-D.2: lossless source-field construction; no statistical inference."""
import argparse,csv,json,hashlib,tempfile,os,shutil
from pathlib import Path
from collections import Counter,defaultdict
ROOT=Path(__file__).resolve().parent.parent
META={'season','player_id','name_display','team_name_abbr','age','ranker','pos'}
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def require(ok,msg):
    if not ok: raise ValueError(msg)
def read(p):
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def load_manifest(folder,name,version):
    p=folder/name;m=json.loads(p.read_text());require(m['version']==version,'Wrong version '+str(p))
    for file,digest in m['output_sha256'].items():require(sha(folder/file)==digest,'Hash mismatch '+file)
    return p,m
def selection(rows):
    combined=[x for x in rows if x['scope']=='COMBINED']
    if len(combined)==1:return combined[0],'OBSERVED_COMBINED'
    if len(combined)>1:return None,'MULTIPLE_COMBINED'
    if len(rows)==1 and rows[0]['season_team_count']==1 and not rows[0]['season_has_combined'] and rows[0]['relationship_status']!='REVIEW':return rows[0],'OBSERVED_SINGLE_TEAM'
    return None,'ANNUAL_UNRESOLVED'
def main():
    p=argparse.ArgumentParser();p.add_argument('--reports',type=Path,default=ROOT/'reports');p.add_argument('--data',type=Path,default=ROOT/'data');a=p.parse_args();r=a.reports;out=r/'III-D.2';require(not out.exists(),'Output exists')
    c=r/'III-C.2';d=r/'III-D.1';cp,cm=load_manifest(c,'canonical_player_identity_manifest.json','III-C.2');dp,dm=load_manifest(d,'canonical_player_franchise_manifest.json','III-D.1');require(dm['parents']['III-C.2']==sha(cp),'Parent chain mismatch');require(cm['raw_replay_verified'],'Unverified identity parent')
    discovery=r/'player_identity_manifest.json';require(sha(discovery)==cm['parent_manifest_sha256'],'Discovery hash mismatch');raw=json.loads(discovery.read_text())['input_sha256'];require(len(raw)==280,'Raw inventory count')
    links=read(d/'canonical_player_franchise_links.csv');ps=read(c/'canonical_player_seasons.csv');ts=read(d/'canonical_player_team_seasons.csv');pk={(x['player_id'],x['season']) for x in ps};tk={(x['player_id'],x['season'],x['franchise_id']) for x in ts};require(len(pk)==len(ps)==cm['player_seasons'] and len(tk)==len(ts)==dm['relationships'],'Parent key count');require(len(links)==dm['observations']==cm['observations'],'Link count')
    byfile=defaultdict(dict);groups=defaultdict(list);teams=defaultdict(set);combined=set();seen=set();scope=Counter()
    for x in links:
        k=x['player_id'],x['season'];require(k in pk,'Orphan season');ref=x['source'],int(x['line']);require(ref not in seen,'Duplicate reference');seen.add(ref);byfile[ref[0]][ref[1]]=x;groups[(*k,x['table'])].append(x);scope[x['scope']]+=1
        if x['scope']=='TEAM':require((*k,x['franchise_id']) in tk,'Orphan team');teams[k].add(x['franchise_id'])
        else:require(x['scope']=='COMBINED' and not x['franchise_id'],'Invalid scope');combined.add(k)
    require(dict(scope)==dm['scope'] and set(byfile)==set(raw),'Scope or inventory mismatch');require({(*k,f) for k,fs in teams.items() for f in fs}==tk,'Team coverage mismatch');require({k[:2] for k in groups}==pk,'Season coverage mismatch')
    chosen={}; decisions=[]
    for k,rows in sorted(groups.items()):
        for x in rows:x.update(season_team_count=len(teams[k[:2]]),season_has_combined=k[:2] in combined)
        x,status=selection(rows);decisions.append(dict(player_id=k[0],season=k[1],table=k[2],status=status,source=x['source'] if x else '',line=x['line'] if x else '',observations=len(rows)))
        if x:chosen[x['source'],int(x['line'])]=status
    tmp=Path(tempfile.mkdtemp(prefix='.III-D.2-',dir=r));counts=Counter();fields=Counter();schemas=[]
    base=['player_id','season','franchise_id','table','field','raw_value','value','status','source','line','identity_status','relationship_status','review_rules','annual_selection']
    try:
        with (tmp/'canonical_player_season_statistics.csv').open('w',newline='',encoding='utf-8') as af,(tmp/'canonical_player_team_statistics.csv').open('w',newline='',encoding='utf-8') as tf:
            aw=csv.DictWriter(af,fieldnames=base);tw=csv.DictWriter(tf,fieldnames=base);aw.writeheader();tw.writeheader()
            for source,digest in sorted(raw.items()):
                path=a.data/source;require(sha(path)==digest,'Raw hash mismatch '+source);refs=byfile[source];found=set()
                with path.open(newline='',encoding='utf-8-sig') as f:
                    reader=csv.DictReader(f);header=reader.fieldnames or [];require(len(header)==len(set(header)) and {'name_display','age','team_name_abbr','ranker'}<=set(header),'Invalid header '+source);stats=[h for h in header if h not in META];require(bool(stats),'No stats '+source);schemas.append(dict(source=source,fields='|'.join(stats)))
                    for line,row in enumerate(reader,2):
                        require(None not in row and None not in row.values(),f'Malformed {source}:{line}')
                        if line not in refs:
                            require(row['name_display'].strip()=='League Average',f'Unlinked raw row {source}:{line}');counts['summary_rows_skipped']+=1;continue
                        x=refs[line];found.add(line);require(all(row[h].strip()==x[k] for h,k in [('name_display','name'),('age','age'),('team_name_abbr','team')]) and (row.get('player_id') or '').strip()==x['source_player_id'],f'Identity mismatch {source}:{line}');require(row.get('season',x['season']).strip()==x['season'],f'Season mismatch {source}:{line}');counts['source_rows']+=1
                        annual=chosen.get((source,line),'');counts['source_fields']+=len(stats)
                        for field in stats:
                            value=row[field];status='OBSERVED' if value.strip() else 'UNRESOLVED';record={k:x[k] for k in ['player_id','season','franchise_id','table','source','line','identity_status','relationship_status','review_rules']};record.update(field=field,raw_value=value,value=value if value.strip() else '',status=status,annual_selection=annual)
                            if x['scope']=='TEAM':tw.writerow(record);counts['team_fields']+=1;fields['TEAM',status]+=1
                            if annual:aw.writerow(dict(record,franchise_id=''));counts['annual_fields']+=1;fields['ANNUAL',status]+=1
                            if x['scope']=='COMBINED' and not annual:counts['unselected_combined_fields']+=1
                require(found==set(refs),'Missing source references '+source)
        require(counts['source_rows']==len(links),'Source row reconciliation');require(not counts['unselected_combined_fields'],'Unselected combined records require review before publishing')
        for name,rows in [('canonical_player_annual_selection.csv',decisions),('canonical_player_statistical_schemas.csv',schemas)]:
            with (tmp/name).open('w',newline='',encoding='utf-8') as f:w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
        manifest=dict(version='III-D.2',parents={'III-C.2':sha(cp),'III-D.1':sha(dp)},discovery_sha256=sha(discovery),raw_hashes_verified=True,counts=dict(counts),annual_selection=dict(Counter(x['status'] for x in decisions)),field_status={':'.join(k):v for k,v in fields.items()},output_sha256={f.name:sha(f) for f in sorted(tmp.iterdir())});(tmp/'canonical_player_statistics_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n');os.rename(tmp,out);print(json.dumps(manifest,indent=2))
    finally:
        if tmp.exists():shutil.rmtree(tmp)
if __name__=='__main__':main()
