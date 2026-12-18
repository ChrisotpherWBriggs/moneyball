"""Moneyball III-A: observed team-season baseline; no scoring recovery overlay."""
import csv, json, hashlib, tempfile, os
from pathlib import Path
from decimal import Decimal
from collections import Counter
from audit_standings import number, name, expected, schedule
ROOT=Path(__file__).resolve().parent.parent
DATA=ROOT/'data'; REPORTS=ROOT/'reports'
# Stable project IDs, not provider abbreviations. Historical names remain intact.
GROUPS={
'ARI':'St. Louis Cardinals|Phoenix Cardinals|Arizona Cardinals', 'ATL':'Atlanta Falcons', 'BAL':'Baltimore Ravens', 'BUF':'Buffalo Bills', 'CAR':'Carolina Panthers', 'CHI':'Chicago Bears', 'CIN':'Cincinnati Bengals', 'CLE':'Cleveland Browns', 'DAL':'Dallas Cowboys', 'DEN':'Denver Broncos', 'DET':'Detroit Lions', 'GB':'Green Bay Packers', 'HOU':'Houston Texans', 'IND':'Baltimore Colts|Indianapolis Colts', 'JAX':'Jacksonville Jaguars', 'KC':'Kansas City Chiefs', 'LAC':'San Diego Chargers|Los Angeles Chargers', 'LAR':'Los Angeles Rams|St. Louis Rams', 'LV':'Oakland Raiders|Los Angeles Raiders|Las Vegas Raiders', 'MIA':'Miami Dolphins', 'MIN':'Minnesota Vikings', 'NE':'Boston Patriots|New England Patriots', 'NO':'New Orleans Saints', 'NYG':'New York Giants', 'NYJ':'New York Jets', 'PHI':'Philadelphia Eagles', 'PIT':'Pittsburgh Steelers', 'SEA':'Seattle Seahawks', 'SF':'San Francisco 49ers', 'TB':'Tampa Bay Buccaneers', 'TEN':'Houston Oilers|Tennessee Oilers|Tennessee Titans', 'WAS':'Washington Redskins|Washington Football Team|Washington Commanders'}
ALIASES={name(n):k for k,v in GROUPS.items() for n in v.split('|')}
TABLES=('team_stats','passing','rushing','team_scoring','kicking','punting','returns','team_conversions','drives')
def require(ok,msg):
    if not ok: raise ValueError(msg)
def integer(v,label,signed=False):
    n=number(v); require(n is not None and n==int(n) and (signed or n>=0),label); return int(n)
def main():
    REPORTS.mkdir(exist_ok=True); hashes={}; teams=[]; stats=[]; provenance=[]; league=[]; counts=Counter()
    def load(y,c,t,ranked=True,optional=False):
        p=DATA/str(y)/c/f'{y}_{t}.csv'
        if optional and not p.exists(): return {}
        rel=str(p.relative_to(ROOT)); hashes[rel]=hashlib.sha256(p.read_bytes()).hexdigest(); result={}
        with p.open(encoding='utf-8-sig',newline='') as f:
            rd=csv.DictReader(f); fields=rd.fieldnames or []
            require(len(fields)==len(set(fields)) and {'season','team'}.issubset(fields),f'{rel}: schema')
            for r in rd:
                require(None not in r and None not in r.values(),f'{rel}:{rd.line_num}: malformed')
                if ranked and 'ranker' in fields:
                    rank=number(r['ranker'])
                    if rank is None or rank<=0 or rank!=int(rank): continue
                if not ranked and not any(r.get(k,'').strip() for k in ('wins','losses','points','points_opp')): continue
                n=name(r['team']); require(n in ALIASES,f'{rel}: unmapped name {n!r}')
                k=ALIASES[n]; require(k not in result and r['season'].strip()==str(y),f'{rel}: duplicate or wrong season {n}')
                result[k]=(r,rel,rd.line_num)
        return result
    def prov(y,k,field,value,status,source,detail=''):
        provenance.append(dict(season=y,franchise_id=k,field=field,value=value,status=status,source=source,detail=detail)); counts[status]+=1
    for y in range(1970,2026):
        a=load(y,'team','AFC',False); b=load(y,'team','NFC',False); require(not a.keys()&b.keys(),f'{y}: conference overlap'); s={**a,**b}
        require(len(s)==expected(y),f'{y}: franchise count')
        allrows={}
        for c in ('team','opponent'):
            for t in TABLES:
                if t=='team_conversions' and y<1972 or t=='drives' and y<1998: continue
                rows=load(y,c,t); require(rows.keys()==s.keys(),f'{y}/{c}/{t}: franchise set mismatch'); allrows[c,t]=rows
        annual=Counter()
        for k,(r,p,line) in sorted(s.items()):
            src=f'{p}:{line}'; n=name(r['team']); o=allrows['team','team_stats'][k][0]; d=allrows['opponent','team_stats'][k][0]
            w,l,pf,pa=[integer(r.get(f),f'{src}:{f}') for f in ('wins','losses','points','points_opp')]; g=integer(o.get('g'),src); require(g>0 and g==integer(d.get('g'),src)==schedule(y,n),f'{src}: games')
            raw=r.get('ties',''); tie=integer(raw,src) if raw.strip() else 0; require(w+l+tie==g,f'{src}: WLT'); require(pf==integer(o.get('points'),src) and pa==integer(d.get('points'),src),f'{src}: points')
            diff=integer(r.get('points_diff'),src,True); require(diff==pf-pa,f'{src}: differential')
            pct=number(r.get('win_loss_perc')); modern=(Decimal(w)+Decimal(tie)/2)/g; historical=Decimal(w)/(w+l) if y<1972 and w+l else modern
            require(pct is not None and abs(pct-historical)<=Decimal('.000500001'),f'{src}: historical percentage')
            row=dict(season=y,franchise_id=k,team_name=n,conference='AFC' if k in a else 'NFC',games=g,wins=w,losses=l,ties=tie,points_for=pf,points_against=pa,point_diff=diff,win_pct_source=pct,win_pct_historical=historical,win_pct_normalized=modern)
            teams.append(row)
            for f,v in row.items():
                if f in ('season','franchise_id'): continue
                status='DERIVED' if f in ('win_pct_historical','win_pct_normalized','games','conference') else 'INFERRED' if f=='ties' and not raw.strip() else 'OBSERVED'
                detail='W+L equals games in both team_stats tables' if status=='INFERRED' else 'historical rule' if f=='win_pct_historical' else 'modern rule' if f=='win_pct_normalized' else ''
                prov(y,k,f,v,status,src,detail)
            for (c,t),rows in allrows.items():
                rr,pp,ll=rows[k]; require(integer(rr.get('g'),pp)==g,f'{pp}: games {k}')
                for f,v in rr.items():
                    if f in ('season','team','ranker','g'): continue
                    # Preserve source text, including nonnumeric formatted metrics.
                    stats.append(dict(season=y,franchise_id=k,category=c,table=t,field=f,raw_value=v,value=v,status='OBSERVED' if v.strip() else 'UNRESOLVED',source=f'{pp}:{ll}'))
                    counts['OBSERVED_STAT' if v.strip() else 'UNRESOLVED_STAT']+=1
            annual.update(games=g,wins=w,losses=l,ties=tie,pf=pf,pa=pa)
        require(annual['wins']==annual['losses'] and annual['ties']%2==0 and annual['games']%2==0 and annual['pf']==annual['pa'],f'{y}: league totals')
        league.append(dict(season=y,**annual,league_games=annual['games']//2,points_per_team_game=Decimal(annual['pf'])/annual['games']))
        print(f'{y}: {len(s)} franchise seasons validated')
    require(len(teams)==1669 and len(league)==56,'unexpected total coverage')
    # Publish only after full validation. Each file is atomically replaced; manifest last.
    outputs={'canonical_franchises.csv':[dict(franchise_id=k,historical_aliases=v) for k,v in sorted(GROUPS.items())], 'canonical_team_seasons.csv':teams,'canonical_team_statistics.csv':stats,'canonical_team_provenance.csv':provenance,'canonical_league_seasons.csv':league}
    with tempfile.TemporaryDirectory(dir=REPORTS) as tmp:
        tmp=Path(tmp); out_hash={}
        for fn,rows in outputs.items():
            with (tmp/fn).open('w',encoding='utf-8',newline='') as f:
                wr=csv.DictWriter(f,fieldnames=list(rows[0])); wr.writeheader(); wr.writerows(rows)
            out_hash[fn]=hashlib.sha256((tmp/fn).read_bytes()).hexdigest()
        manifest=dict(version='III-A.1',policy='observed baseline; inferred ties only; no scoring recoveries',counts=dict(counts),rows={k:len(v) for k,v in outputs.items()},input_sha256=hashes,output_sha256=out_hash)
        (tmp/'canonical_teams_manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
        for fn in outputs: os.replace(tmp/fn,REPORTS/fn)
        os.replace(tmp/'canonical_teams_manifest.json',REPORTS/'canonical_teams_manifest.json')
    print(json.dumps(manifest['rows'],indent=2)); print(dict(counts))
if __name__=='__main__': main()
