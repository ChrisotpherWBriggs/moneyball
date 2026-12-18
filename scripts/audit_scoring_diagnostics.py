#!/usr/bin/env python3
"""Moneyball II-C refinement. Requires the original identity audit beside this file."""
import csv
from collections import Counter
from audit_statistical_identities import DATA, REPORTS, TD, load, num, rows


def main():
    evidence = {}
    for r in rows(REPORTS/'audit_statistical_identities_evidence.csv'):
        if r['status'] != 'APPLIED_PROVISIONALLY': continue
        key = (int(r['season']), r['category'], r['team'], r['table'], r['field'])
        if key in evidence: raise ValueError(f'Duplicate evidence: {key}')
        evidence[key] = num(r['value'])
    used=set(); counts=Counter(); output=[]
    for year in range(1970,2026):
        for cat in ('team','opponent'):
            tables={t:load(year,cat,t) for t in ('team_stats','passing','team_scoring','returns')}
            names=set(tables['team_stats'])
            if any(set(t)!=names for t in tables.values()): raise ValueError('Team sets differ')
            for team in sorted(names):
                raw={t:dict(rs[team]) for t,rs in tables.items()}
                if len({num(r['g']) for r in raw.values()})!=1: raise ValueError('Games differ')
                c=raw['team_scoring']; s=raw['team_stats']; p=raw['passing']
                def emit(rule,status,**kw):
                    counts[year,cat,rule,status]+=1
                    if status!='PASS' or kw.get('candidate') is not None:
                        output.append(dict(season=year,category=cat,team=team,rule=rule,status=status,**kw))
                def val(r,f):
                    v=num(r.get(f)); return v if v is not None and v>=0 else None
                def blank(r,f): return f in r and not r[f].strip()
                for t,r in raw.items():
                    for f in r:
                        key=(year,cat,team,t,f)
                        if key not in evidence: continue
                        v=evidence[key]; used.add(key)
                        if not blank(r,f) or v is None or v<0: raise ValueError(f'Stale evidence {key}')
                        # Recheck the actual source relationship, not just the old report.
                        parts=[val(c,x) for x in TD if not blank(c,x)]
                        arithmetic=(t=='team_scoring' and f in TD[2:] and all(x in c for x in TD) and all(val(c,x) is not None for x in TD[:2]) and None not in parts and sum(parts)==val(c,'alltd') and v==0)
                        mapping={'prtd':'punt_ret_td','krtd':'kick_ret_td'}
                        cross=(t=='team_scoring' and f in mapping and val(raw['returns'],mapping[f])==v) or (t=='passing' and f=='pass_int' and val(s,'pass_int')==v)
                        if not (arithmetic or cross): raise ValueError(f'Unverified evidence {key}')
                for t,r in raw.items():
                    for f in r:
                        key=(year,cat,team,t,f)
                        if key in evidence: r[f]=str(evidence[key])
                a,b=num(s.get('pass_yds')),num(p.get('pass_yds'))
                emit('passing_yards_equality','UNAVAILABLE' if None in (a,b) else 'PASS' if a==b else 'MISMATCH',actual=a,expected=b)
                td=val(c,'alltd'); parts=[val(c,f) for f in TD]; total=None if None in parts else sum(parts)
                td_ok=td is not None and total==td
                emit('touchdowns','UNAVAILABLE' if None in (td,total) else 'PASS' if td_ok else 'MISMATCH',actual=td,expected=total,detail=str(dict(zip(TD,parts))))
                for f,cut in [('two_pt_md',1994),('two_pt_att',1994),('def_two_pt',2015)]:
                    if year<cut:
                        if blank(c,f): emit('historical_'+f,'STRUCTURAL_ZERO_CANDIDATE',candidate=0)
                        elif val(c,f)==0: emit('historical_'+f,'PASS')
                        else: emit('historical_'+f,'UNAVAILABLE' if f not in c else 'MISMATCH',detail=str(c.get(f)))
                off=0 if year<1994 and (blank(c,'two_pt_md') or val(c,'two_pt_md')==0) else val(c,'two_pt_md')
                de=0 if year<2015 and (blank(c,'def_two_pt') or val(c,'def_two_pt')==0) else val(c,'def_two_pt')
                att=val(c,'two_pt_att'); safety=val(c,'safety_md'); xp=val(c,'xpm'); fg=val(c,'fgm')
                if year>=1994:
                    emit('two_point_attempts','UNAVAILABLE' if None in (off,att) else 'PASS' if off<=att else 'MISMATCH',actual=off,expected=att,detail=f'def_two_pt={de}')
                pts=val(s,'points'); score=val(c,'scoring')
                emit('points_agreement','UNAVAILABLE' if None in (pts,score) else 'PASS' if pts==score else 'MISMATCH',actual=pts,expected=score)
                # Same-record cohort: neither formula receives a coverage advantage.
                if year>=2015:
                    for target,actual in [('team_stats',pts),('team_scoring',score)]:
                        if None in (td,xp,fg,off,de,safety,actual):
                            emit('paired_scoring_'+target,'UNAVAILABLE'); continue
                        inc=6*td+xp+3*fg+2*off+2*safety; sep=inc+2*de
                        status='BOTH' if actual==inc==sep else 'INCLUSIVE_ONLY' if actual==inc else 'SEPARATE_ONLY' if actual==sep else 'NEITHER'
                        emit('paired_scoring_'+target,status,actual=actual,expected=inc,alternative=sep,detail=f'def_two_pt={de}')
                for label in (('inclusive','separate') if year>=2015 else ('era',)):
                    components=(td,xp,fg,off)+( (de,) if label=='separate' else () )
                    base=None if None in components else 6*td+xp+3*fg+2*off+(2*de if label=='separate' else 0)
                    for target,actual in [('team_stats',pts),('team_scoring',score)]:
                        expected=None if base is None or safety is None else base+2*safety
                        emit('scoring_'+label+'_'+target,'UNAVAILABLE' if None in (actual,expected) else 'PASS' if actual==expected else 'MISMATCH',actual=actual,expected=expected,detail=f'TD={td}; XP={xp}; FG={fg}; C={off}; D={de}; S={safety}')
                    if blank(c,'safety_md'):
                        residual=None if base is None or pts is None or pts!=score else pts-base
                        candidate=residual/2 if residual is not None and residual>=0 and residual%2==0 and td_ok and (year<1994 or (att is not None and off<=att)) else None
                        emit('safety_residual_'+label,'RECOVERY_CANDIDATE' if candidate is not None else 'UNRESOLVED',actual=pts,expected=base,candidate=candidate,detail=f'scoring={score}; residual={residual}; td_reconciled={td_ok}; hypothesis={label}')
        print(f'{year}: complete')
    if set(evidence)!=used: raise ValueError(f'Unused evidence: {len(set(evidence)-used)}')
    def write(name,records,fields):
        with (REPORTS/name).open('w',newline='',encoding='utf-8') as f:
            w=csv.DictWriter(f,fieldnames=fields.split()); w.writeheader(); w.writerows(records)
    write('audit_scoring_diagnostics.csv',output,'season category team rule status actual expected alternative candidate detail')
    write('audit_scoring_diagnostics_summary.csv',[dict(season=y,category=c,rule=r,status=s,count=n) for (y,c,r,s),n in sorted(counts.items())],'season category rule status count')
    totals=Counter()
    for (_,_,r,s),n in counts.items(): totals[r,s]+=n
    for (r,s),n in sorted(totals.items()): print(f'{r:45} {s:30} {n:8,}')
    print(f'Prior evidence rechecked: {len(used):,}')

if __name__=='__main__': main()
