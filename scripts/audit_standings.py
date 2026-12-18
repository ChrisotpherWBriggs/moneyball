import csv
from pathlib import Path
from decimal import Decimal, InvalidOperation
from collections import Counter

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / 'data'
REPORTS = ROOT / 'reports'

def number(s):
    try:
        n = Decimal(s.strip())
        return n if n.is_finite() else None
    except (AttributeError, InvalidOperation):
        return None

def name(s):
    return ' '.join(s.strip().rstrip('*+').strip().split())

def expected(y):
    return 26 if y <= 1975 else 28 if y <= 1994 else 30 if y <= 1998 else 31 if y <= 2001 else 32

def schedule(y, team):
    if y == 2022 and team in ('Buffalo Bills', 'Cincinnati Bengals'): return 16
    return 14 if y <= 1977 else 9 if y == 1982 else 15 if y == 1987 else 16 if y <= 2020 else 17

def main():
    REPORTS.mkdir(parents=True, exist_ok=True)
    findings, totals, counts = [], [], Counter()
    def check(y, team, rule, actual, target, tolerance=0, detail=''):
        status = 'UNAVAILABLE' if actual is None or target is None else 'PASS' if abs(actual-target)<=tolerance else 'MISMATCH'
        counts[rule,status]+=1
        if status != 'PASS': findings.append(dict(season=y,team=team,rule=rule,status=status,actual=actual,expected=target,detail=detail))
        return status
    def issue(y, team, rule, detail):
        counts[rule,'STRUCTURAL']+=1
        findings.append(dict(season=y,team=team,rule=rule,status='STRUCTURAL',actual='',expected='',detail=detail))
    def load(y, category, table, fields, ranked=False):
        path=DATA/str(y)/category/f'{y}_{table}.csv'
        records={}; valid=True
        try:
            with path.open(encoding='utf-8-sig',newline='') as f:
                reader=csv.DictReader(f)
                required=set(fields)|{'season','team'}|({'ranker'} if ranked else set())
                if not required.issubset(reader.fieldnames or []):
                    issue(y,'', 'schema', f'{path}: missing {sorted(required-set(reader.fieldnames or []))}'); return None
                for r in reader:
                    if None in r or any(v is None for v in r.values()):
                        issue(y,'','malformed_row',f'{path}:{reader.line_num}'); valid=False; continue
                    if ranked:
                        rank=number(r['ranker'])
                        if rank is None or rank<=0 or rank!=int(rank): continue
                    elif not any(r[k].strip() for k in ('wins','losses','points','points_opp')):
                        counts['standings_header','EXCLUDED']+=1; continue
                    t=name(r['team'])
                    if not t or t in records or r['season'].strip()!=str(y):
                        issue(y,t,'identity',f'{path}:{reader.line_num}'); valid=False; continue
                    records[t]=r
        except OSError as e:
            issue(y,'','file',str(e)); return None
        return records if valid else None
    def val(y,t,r,k,signed=False,decimal=False):
        n=number(r.get(k))
        if n is None or (not signed and n<0) or (not decimal and n!=int(n)):
            issue(y,t,'invalid_or_missing_value',f'{k}={r.get(k)!r}'); return None
        return n
    for y in range(1970,2026):
        before=len(findings)
        fields=['wins','losses','win_loss_perc','points','points_opp','points_diff']
        a=load(y,'team','AFC',fields); b=load(y,'team','NFC',fields)
        o=load(y,'team','team_stats',['g','points'],True); d=load(y,'opponent','team_stats',['g','points'],True)
        if any(x is None for x in (a,b,o,d)):
            print(f'{y}: skipped (input error)'); continue
        if a.keys() & b.keys():
            issue(y,'','conference_overlap',str(sorted(a.keys()&b.keys()))); continue
        s={**a,**b}
        for label,rows in [('standings',s),('team',o),('opponent',d)]: check(y,'',label+'_count',len(rows),expected(y))
        for label,rows in [('team',o),('opponent',d)]:
            if s.keys()!=rows.keys(): issue(y,'','team_set',f'{label}: standings only={sorted(s.keys()-rows.keys())}; stats only={sorted(rows.keys()-s.keys())}')
        accum={k:[] for k in ('wins','losses','ties','pf','pa','diff','games')}
        for t,r in sorted(s.items()):
            w,l,pf,pa=[val(y,t,r,k) for k in ('wins','losses','points','points_opp')]
            diff=val(y,t,r,'points_diff',signed=True)
            pct=val(y,t,r,'win_loss_perc',decimal=True)
            # Missing ties are not silently filled: derive candidate from observed games.
            tie=number(r.get('ties')); go=val(y,t,o[t],'g') if t in o else None; gd=val(y,t,d[t],'g') if t in d else None
            if tie is None and not (r.get('ties') or '').strip() and go is not None and go==gd and w is not None and l is not None and go==w+l:
                tie=Decimal(0); counts['ties','INFERRED_ZERO']+=1
            elif tie is None or tie<0 or tie!=int(tie):
                issue(y,t,'ties_unresolved',repr(r.get('ties'))); tie=None
            g=w+l+tie if None not in (w,l,tie) else None
            check(y,t,'games_team',g,go); check(y,t,'games_opponent',g,gd); check(y,t,'schedule',g,schedule(y,t))
            check(y,t,'win_pct',pct,(w+tie/2)/g if g else None,Decimal('.000500001'))
            check(y,t,'point_diff',diff,pf-pa if None not in (pf,pa) else None)
            check(y,t,'points_for',pf,val(y,t,o[t],'points') if t in o else None)
            check(y,t,'points_against',pa,val(y,t,d[t],'points') if t in d else None)
            for k,v in zip(accum,(w,l,tie,pf,pa,diff,g)): accum[k].append(v)
        complete=len(s)==expected(y) and all(None not in v for v in accum.values())
        if complete:
            z={k:sum(v) for k,v in accum.items()}
            check(y,'','league_wins_losses',z['wins'],z['losses']); check(y,'','league_tie_parity',z['ties']%2,0)
            check(y,'','league_points',z['pf'],z['pa']); check(y,'','league_point_diff',z['diff'],0); check(y,'','league_game_parity',z['games']%2,0)
            totals.append(dict(season=y,**z,league_games=z['games']/2,points_per_team_game=z['pf']/z['games'] if z['games'] else ''))
        else: issue(y,'','league_coverage','Incomplete standings; league totals withheld')
        print(f'{y}: {len(findings)-before} findings')
    def write(file, rows, cols):
        with (REPORTS/file).open('w',newline='',encoding='utf-8') as f:
            wr=csv.DictWriter(f,fieldnames=cols); wr.writeheader(); wr.writerows(rows)
    write('audit_standings.csv',findings,['season','team','rule','status','actual','expected','detail'])
    write('audit_standings_summary.csv',[dict(rule=r,status=s,count=n) for (r,s),n in sorted(counts.items())],['rule','status','count'])
    write('audit_standings_league.csv',totals,['season','wins','losses','ties','pf','pa','diff','games','league_games','points_per_team_game'])
    for (r,s),n in sorted(counts.items()): print(f'{r:30} {s:20} {n:8,}')
    print(f'Total findings: {len(findings)}; complete league seasons: {len(totals)}')

if __name__=='__main__': main()
