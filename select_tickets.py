"""No network, no purchases. Produce locked paper selections from timestamped quotes."""
import argparse,hashlib,json
from pathlib import Path
from zoneinfo import ZoneInfo
import numpy as np,pandas as pd
from model import clean_dates,history,norm,infer,choose,ODDS,odds_ok,TARGET,LABELS
CN=ZoneInfo('Asia/Shanghai')

def as_cn(x):
    if pd.isna(x) or not str(x).strip(): raise ValueError('缺少时间')
    t=pd.Timestamp(x)
    return t.tz_localize(CN) if t.tzinfo is None else t.tz_convert(CN)
def select(fixtures,model,asof,history_file=None):
    data=clean_dates(fixtures)
    for field in ['quote_at','kickoff_at','slate','single_ok','double_ok']:
        if field not in data:raise ValueError('缺少字段 '+field)
    if data[['home_score','away_score']].notna().any().any():raise ValueError('赛前输入不得含赛果')
    age=[]; valid=[]
    for r in data.itertuples(index=False):
        try:
            q,k=as_cn(r.quote_at),as_cn(r.kickoff_at)
            age.append(float((asof-q).total_seconds()/60))
            valid.append(q<=asof<k and (asof-q)<=pd.Timedelta(hours=2) and k.date()==r.date.date())
        except (ValueError,TypeError,OverflowError):
            age.append(None);valid.append(False)
    yes=np.array(valid,dtype=bool)&odds_ok(data[ODDS].to_numpy(float))
    rejected=data.loc[~yes,'match_id'].astype(str).tolist()
    data=data.loc[yes].reset_index(drop=True)
    empty=dict(asof=asof.isoformat(),excluded=rejected,screened=0,action='空单',real={'single':[],'double':[]},
               paper={'single':[],'double':[]},probabilities=[],notes=['没有完整且同一时点可核对的有效报价'])
    if not len(data):return empty
    p=norm(data[ODDS].to_numpy(float))
    notes=[]
    if history_file:
        h=clean_dates(pd.read_csv(history_file,encoding='utf-8-sig',low_memory=False))
        # The calendar day only granularity requires using strictly earlier completed results.
        h=h[(h.date<asof.tz_localize(None).normalize())&h.home_score.notna()&h.away_score.notna()].copy()
        h['part']='historical'
        tagged=data.assign(part='fixture')
        known=set(h.home_team_cn)|set(h.away_team_cn)
        merged=pd.concat([h,tagged],ignore_index=True)
        forms=history(merged)[merged.part.eq('fixture').to_numpy()]
        ch=.5*p+.5*infer(p,forms,model['form'])
        base=.5*p+.5*infer(p,np.zeros((len(data),5)),model['calibrated'])
        unknown=~(data.home_team_cn.isin(known)&data.away_team_cn.isin(known)).to_numpy()
        ch[unknown]=base[unknown]
        if unknown.any():notes.append('未匹配到历史中文队名的比赛自动回退到只校准赔率。')
        family='冻结形态模型与市场各占半；缺队史则回退'
    else:
        ch=.5*p+.5*infer(p,np.zeros((len(data),5)),model['calibrated'])
        family='只校准赔率的备用模型，与市场各占半'
        notes.append('未加载球队历史；该备用模型只用于纸上观察。')
    positions={'single':choose(data,ch,'single',model['edge'],slippage=model['slippage']),
               'double':choose(data,ch,'double',model['edge'],slippage=model['slippage'])}
    diagnostics=[dict(id=str(r.match_id),teams=f'{r.home_team_cn} vs {r.away_team_cn}',
                      estimates={LABELS[z]:float(v) for z,v in zip(TARGET,ch[i])},
                      break_even={LABELS[z]:float(1/v) for z,v in zip(TARGET,data.iloc[i][ODDS])}) for i,r in enumerate(data.itertuples(index=False))]
    notes.extend(['纸上候选不是实票建议；真实出票条件与历史初盘不等同。',
                  '串关只比较两场并假设独立；每腿折减 2% 的净赔率部分。'])
    return dict(asof=asof.isoformat(),excluded=rejected,screened=len(data),model=family,action='空单',
                real={'single':[],'double':[]},paper=positions,probabilities=diagnostics,notes=notes)

def seal(p):
    return hashlib.sha256(json.dumps(p,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('fixtures',type=Path);p.add_argument('--history',type=Path)
    p.add_argument('--as-of');p.add_argument('--out',type=Path,default=Path('赛前锁单.json'))
    a=p.parse_args()
    frozen=Path(__file__).with_name('frozen_model.json')
    model=json.loads(frozen.read_text(encoding='utf-8'))
    fixtures=pd.read_csv(a.fixtures,encoding='utf-8-sig',dtype={'match_id':str,'slate':str}).fillna('')
    out=select(fixtures,model,as_cn(a.as_of) if a.as_of else pd.Timestamp.now(tz=CN),a.history)
    out['model_sha256']=hashlib.sha256(frozen.read_bytes()).hexdigest()
    out['input_sha256']=hashlib.sha256(a.fixtures.read_bytes()).hexdigest()
    out['lock_sha256']=seal(out)
    with a.out.open('x',encoding='utf-8') as f:json.dump(out,f,ensure_ascii=False,indent=2)
    print('真实建议：空单；纸上单关 %s 张，2串1 %s 张。结果已另存到 %s。'%(len(out['paper']['single']),len(out['paper']['double']),a.out))
if __name__=='__main__':main()
