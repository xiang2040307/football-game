"""Train on earlier seasons, select tickets without labels, then settle holdouts."""
import argparse, hashlib, json,re
from pathlib import Path
import numpy as np,pandas as pd
from model import clean_dates,history,norm,result,fit,infer,choose,settle,summarize,ODDS,odds_ok

TRAIN_END='2021-01-01'
DEV_END='2023-01-01'
FIRST_END='2025-01-01'
END='2026-09-28'
PRIMARY='form_shrunk'
EDGE=.02
SLIP=.02
WD='一二三四五六日'
def slate(date,num):
    """Only map weekday labels to the same or preceding calendar day."""
    mm=re.fullmatch(r'周([一二三四五六日天])\d+',str(num).strip())
    if not mm:return ''
    w=mm[1].replace('天','日')
    offset=(date.day_of_week-WD.index(w))%7
    return str((date-pd.Timedelta(days=offset)).date()) if offset in (0,1) else ''
def main():
    pa=argparse.ArgumentParser(description=__doc__);pa.add_argument('source',type=Path);pa.add_argument('--out',type=Path,default=Path('.'))
    a=pa.parse_args();a.out.mkdir(exist_ok=True,parents=True)
    d=clean_dates(pd.read_csv(a.source,encoding='utf-8-sig',low_memory=False))
    d=d[(d.date<END)&d.home_score.notna()&d.away_score.notna()].copy().reset_index(drop=True)
    old=d[d.date<TRAIN_END]
    assert len(old)>1000,'missing training period'
    issues=pd.Series([slate(day,no) for day,no in zip(d.date,d.sporttery_match_number)],index=d.index)
    d['official']=d.match_id.astype(str).str.startswith('HIS-SPT-')
    d['known_slate']=issues.ne('')
    d['slate']=np.where(d.known_slate,issues,d.date.dt.strftime('%Y-%m-%d'))
    form=history(d)
    prices=d[ODDS].to_numpy(float)
    keep=odds_ok(prices)
    p=norm(prices[keep]);d=d.loc[keep].reset_index(drop=True); form=form[keep]
    y=result(d.home_score.to_numpy(),d.away_score.to_numpy())
    train=(d.date<TRAIN_END).to_numpy()
    m1=fit(p[train],form[train],y[train],'cal')
    m2=fit(p[train],form[train],y[train],'form')
    predictions={'market':p, 'calibrated':infer(p,form,m1), 'form_full':infer(p,form,m2)}
    predictions[PRIMARY]=.5*p+.5*predictions['form_full']
    # Variant fixed after the first experiment: recent rolling 4 years, refit before each quarter.
    rolling=p.copy()
    for quarter in sorted(d.loc[~train,'date'].dt.to_period('Q').unique()):
        boundary=quarter.start_time
        j=((d.date<boundary)&(d.date>=boundary-pd.DateOffset(years=4))).to_numpy()
        k=(d.date.dt.to_period('Q')==quarter).to_numpy()
        model=fit(p[j],form[j],y[j],'form')
        rolling[k]=infer(p[k],form[k],model)
    predictions['rolling_full']=rolling
    predictions['rolling_shrunk']=.5*p+.5*rolling
    panels={'development': (d.date>=TRAIN_END)&(d.date<DEV_END),
            'holdout_2023_24':(d.date>=DEV_END)&(d.date<FIRST_END),
            'holdout_2025_26':(d.date>=FIRST_END),
            'newer_official_id_only':(d.date>=FIRST_END)&d.official&d.known_slate}
    parameters={'train_end':TRAIN_END,'dev_end':DEV_END,'first_holdout_end':FIRST_END,'end_exclusive':END,
                'fit_count':int(train.sum()),'missing_price_excluded':int((~keep).sum()), 'primary_model':PRIMARY,
                'edge_after_slippage':EDGE,'slippage_on_profit_part_per_leg':SLIP,'source_sha256':hashlib.sha256(a.source.read_bytes()).hexdigest()}
    out={'protocol':parameters,'panels':{}}
    extract=[]; frozen={}
    # Select on the same assumptions in every panel; thresholds are diagnostic, not retuned on holdouts.
    for window,mask in panels.items():
        sub=d.loc[mask].copy().reset_index(drop=True)
        pp={k:v[mask.to_numpy()] for k,v in predictions.items()}
        label=y[mask.to_numpy()]
        rep=dict(n=len(sub), dates=[str(sub.date.min().date()),str(sub.date.max().date())],
                 official_ids=int(sub.official.sum()),known_slates=int(sub.known_slate.sum()),
                 logloss={k:float(-np.log(v[np.arange(len(v)),label]).mean()) for k,v in pp.items()},
                 strategies={})
        # strips outcome columns before generating a paper ticket; outcomes joined only afterwards.
        sale=sub[['date','match_id','home_team_cn','away_team_cn','slate',*ODDS]]
        observed=dict(zip(sub.match_id.astype(str),label))
        strategies=[('all_market_favorites',pp['market'],0.,True),
                    ('market_at_2pct',pp['market'],EDGE,False),
                    ('calibrated_at_2pct',pp['calibrated'],EDGE,False),
                    ('form_full_at_2pct',pp['form_full'],EDGE,False),
                    ('form_shrunk_at_0pct',pp[PRIMARY],0.,False),
                    ('form_shrunk_at_2pct',pp[PRIMARY],EDGE,False),
                    ('form_shrunk_at_5pct',pp[PRIMARY],.05,False),
                    ('form_shrunk_at_10pct',pp[PRIMARY],.1,False),
                    ('rolling_form_full_at_2pct',pp['rolling_full'],EDGE,False),
                    ('rolling_form_shrunk_at_2pct',pp['rolling_shrunk'],EDGE,False),
                    ('forced_model_best_in_range',pp[PRIMARY],EDGE,False),
                    ('forced_model_at_archive_quote',pp[PRIMARY],EDGE,False)]
        for name,probs,edge,naive in strategies:
            rr={}
            for kind in ['single','double']:
                tickets=choose(sale,probs,kind,edge=edge,allow_paper=True,slippage=0. if name=='forced_model_at_archive_quote' else SLIP,naive=naive,force=name.startswith('forced_model'))
                paid=settle(tickets,observed);rr[kind]=summarize(paid)
                if name in ('form_shrunk_at_2pct','forced_model_best_in_range'):
                    extract.extend(dict(window=window,strategy=name,kind=kind,**t) for t in paid)
                    frozen[f'{window}_{name}_{kind}']=tickets
            rep['strategies'][name]=rr
        out['panels'][window]=rep
    gate={}
    for kind,minimum in [('single',150),('double',80)]:
        series=[out['panels'][w]['strategies']['form_shrunk_at_2pct'][kind] for w in ['holdout_2023_24','holdout_2025_26']]
        gate[kind]=all(x['n']>=minimum and x['ci'] is not None and x['ci'][0]>0 for x in series)
    out['profit_evidence_gate']=gate
    out['execution_verified']=False
    out['limitations']=['Per-leg historical open quotes not an executable common timestamp','No archived sale flags','Pair product is a paper settlement convention, not a confirmed real ticket price','Only source matches with 90-minute scores and complete H/D/A quotes','Rolling adaptation added after the first run; results on these same panels are diagnostic only','Official IDs subset overlaps newer holdout']
    dep=dict(calibrated=m1,form=m2,train_end=TRAIN_END,edge=EDGE,slippage=SLIP,approval={'single':False,'double':False},date_rules='Asia/Shanghai',guard='historical_evidence_or_real_execution_not_verified',data_sha256=parameters['source_sha256'])
    for f,v in [('metrics.json',out),('frozen_model.json',dep)]:
        (a.out/f).write_text(json.dumps(v,ensure_ascii=False,indent=2),encoding='utf-8')
    pd.DataFrame(extract).to_csv(a.out/'paper_log.csv',index=False,encoding='utf-8-sig')
    (a.out/'frozen_paper_tickets.json').write_text(json.dumps(frozen,ensure_ascii=False,indent=2),encoding='utf-8')
    for w,rep in out['panels'].items():
        print(w,rep['n'],rep['known_slates'],rep['dates'],rep['logloss'])
        for k,x in rep['strategies'].items():
            print(k,[(t,m['n'],m['wins'],round(100*m['roi'],2) if m['roi'] is not None else None,m['ci']) for t,m in x.items()])
    print('gate',gate)
if __name__=='__main__':main()
