#!/usr/bin/env python3
"""Moneyball II-C: read-only raw and provisional identity audit."""
import csv
from pathlib import Path
from decimal import Decimal, InvalidOperation
from collections import Counter

ROOT = Path(__file__).resolve().parent.parent
DATA, REPORTS = ROOT/'data', ROOT/'reports'
TD = 'rushtd rectd prtd krtd frtd ditd otd'.split()
TABLES = ['team_stats','passing','rushing','team_scoring','kicking','returns','team_conversions']

def num(x):
    try:
        v = Decimal(x)
        return v if v.is_finite() and v == v.to_integral_value() else None
    except (InvalidOperation, TypeError, ValueError):
        return None

def rows(path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        yield from csv.DictReader(f)

def write(name, data, columns):
    with (REPORTS/name).open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=columns); w.writeheader(); w.writerows(data)

def load(year,cat,table):
    out={}
    for r in rows(DATA/str(year)/cat/f'{year}_{table}.csv'):
        rank=num(r.get('ranker'))
        if rank is None or rank<=0: continue
        name=r['team'].strip()
        if not name or name in out or r['season']!=str(year) or (num(r['g']) or 0)<=0 or None in r or None in r.values():
            raise ValueError(f'Invalid row: {year} {cat} {table} {name}')
        out[name]=r
    expected=26 if year<=1975 else 28 if year<=1994 else 30 if year<=1998 else 31 if year<=2001 else 32
    if len(out)!=expected: raise ValueError(f'Team count: {year} {cat} {table}: {len(out)} != {expected}')
    return out

def main():
    REPORTS.mkdir(exist_ok=True)
    counts=Counter(); findings=[]; evidence=[]; used=set(); candidates={}
    for filename, inferred in [('audit_team_opponent_inferred_zeros_v2.csv',True),('audit_cross_table_recoveries.csv',False)]:
        for r in rows(REPORTS/filename):
            key=(int(r['season']),r['category'],r['team'],r['table' if inferred else 'target_table'],r['field' if inferred else 'target_field'])
            candidates.setdefault(key,[]).append((inferred,r))
    for year in range(1970,2026):
        for cat in ('team','opponent'):
            tables={t:load(year,cat,t) for t in TABLES if t!='team_conversions' or year>=1972}
            names=set(tables['team_stats'])
            if any(set(t)!=names for t in tables.values()): raise ValueError(f'Team sets differ: {year} {cat}')
            for team in sorted(names):
                raw={t:dict(rs[team]) for t,rs in tables.items()}
                if len({num(r['g']) for r in raw.values()})!=1: raise ValueError(f'Games differ: {year} {cat} {team}')
                provisional={t:dict(r) for t,r in raw.items()}
                for t,r in raw.items():
                    for field,value in r.items():
                        key=(year,cat,team,t,field)
                        if key not in candidates: continue
                        used.add(key); vals=[]; reasons=[]
                        for inferred,rec in candidates[key]:
                            v=num(rec['inferred_value' if inferred else 'candidate_value'])
                            if inferred:
                                parts=[num(r.get(f)) for f in TD if r.get(f,'').strip()]
                                valid=(t=='team_scoring' and field in TD[2:] and all(f in r for f in TD) and all(r[f].strip() for f in TD[:2]) and all(x is not None and x>=0 for x in parts) and sum(parts)==num(r.get('alltd')) and v==0)
                            else:
                                valid=(num(raw.get(rec['source_table'],{}).get(rec['source_field']))==v and v is not None and v>=0)
                            vals.append(v if valid else None); reasons.append('TD_SUM' if inferred else 'CROSS_TABLE')
                        ok=not value.strip() and None not in vals and len(set(vals))==1
                        if ok: provisional[t][field]=str(vals[0])
                        evidence.append(dict(season=year,category=cat,team=team,table=t,field=field,value=str(vals[0]),status='APPLIED_PROVISIONALLY' if ok else 'REJECTED',sources=';'.join(reasons)))
                for mode,record in [('RAW',raw),('PROVISIONAL',provisional)]:
                    def get(t,f): return num(record.get(t,{}).get(f))
                    def check(rule,left,terms,kind='EQ',note=''):
                        actual=get(*left); values=[get(t,f) for t,f,c in terms]
                        expected=None if any(v is None for v in values) else sum(v*c for v,(_,_,c) in zip(values,terms))
                        status='UNAVAILABLE' if actual is None or expected is None else ('PASS' if (actual==expected if kind=='EQ' else actual<=expected) else 'MISMATCH')
                        counts[mode,rule,status]+=1
                        if status!='PASS': findings.append(dict(season=year,category=cat,team=team,mode=mode,rule=rule,status=status,actual=actual,expected=expected,detail=note+'; '+str([(t,f,str(v)) for (t,f,c),v in zip(terms,values)])))
                    s,p,k,c='team_stats','passing','kicking','team_scoring'
                    def eq(rule,t,f,terms,note=''): check(rule,(t,f),terms,note=note)
                    eq('net_passing',s,'pass_yds',[(p,'pass_yds',1),(p,'pass_sacked_yds',-1)],'Proposed gross/net definition')
                    eq('total_yards',s,'total_yards',[(s,'pass_yds',1),(s,'rush_yds',1)])
                    eq('plays',s,'plays_offense',[(s,'pass_att',1),(s,'rush_att',1),(p,'pass_sacked',1)])
                    eq('turnovers',s,'turnovers',[(s,'pass_int',1),(s,'fumbles_lost',1)])
                    eq('first_downs',s,'first_down',[(s,f,1) for f in ['pass_fd','rush_fd','pen_fd']])
                    eq('touchdowns',c,'alltd',[(c,f,1) for f in TD], 'Provisional TD_SUM passes are not independent evidence')
                    for t,a,b in [(p,'pass_cmp','pass_att'),(k,'fgm','fga'),(k,'xpm','xpa'),(c,'two_pt_md','two_pt_att')]+([('team_conversions',a,b) for a,b in [('third_down_success','third_down_att'),('fourth_down_success','fourth_down_att'),('red_zone_scores','red_zone_att')]] if year>=1972 else []):
                        if t==c and year<1994: continue
                        check(f'{t}.{a}_le_{b}',(t,a),[(t,b,1)],'LE','Conversion definitions may overlap' if t==c else '')
                    # Structural zeros are evaluated without filling the source or overlay.
                    for f,cutoff in [('two_pt_md',1994),('two_pt_att',1994),('def_two_pt',2015)]:
                        if year<cutoff:
                            v=get(c,f); status='STRUCTURAL_BLANK' if not record[c].get(f,'').strip() else 'PASS' if v==0 else 'MISMATCH'
                            counts[mode,'historical_'+f,status]+=1
                            if status=='MISMATCH': findings.append(dict(season=year,category=cat,team=team,mode=mode,rule='historical_'+f,status=status,actual=v,expected=0,detail='Pre-introduction field'))
                    base=[(c,'alltd',6),(c,'xpm',1),(c,'fgm',3),(c,'safety_md',2)]
                    if year>=1994: base.append((c,'two_pt_md',2))
                    variants=[('inclusive',base),('separate',base+[(c,'def_two_pt',2)])] if year>=2015 else [('era',base)]
                    for label,terms in variants:
                        for t,f in [(c,'scoring'),(s,'points')]:
                            eq(f'scoring_{label}_{t}',t,f,terms,'Definition hypothesis; blanks not assumed zero')
        print(f'{year}: complete')
    for key in sorted(set(candidates)-used):
        y,cat,team,t,f=key; evidence.append(dict(season=y,category=cat,team=team,table=t,field=f,value='',status='TARGET_NOT_FOUND',sources=''))
    write('audit_statistical_identities.csv',findings,'season category team mode rule status actual expected detail'.split())
    write('audit_statistical_identities_summary.csv',[dict(mode=m,rule=r,status=s,count=n) for (m,r,s),n in sorted(counts.items())],'mode rule status count'.split())
    write('audit_statistical_identities_evidence.csv',evidence,'season category team table field value status sources'.split())
    for (m,r,s),n in sorted(counts.items()): print(f'{m:12} {r:45} {s:20} {n:8,}')
    print('Evidence:',dict(Counter(r['status'] for r in evidence)))

if __name__=='__main__': main()
