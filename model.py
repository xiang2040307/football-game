"""Frozen chronological 1X2 probabilities and paper ticket selection."""
from collections import defaultdict, deque
from itertools import combinations
from pathlib import Path
import math
import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.special import softmax, logsumexp

TARGET='HDA'
ODDS=['normal_win','normal_draw','normal_lose']
FEATURE=['market_HA','market_DA','elo','goals_attack','goals_defense','rest_diff','form_rate']
TEAMS=['home_team_cn','away_team_cn']
LABELS={'H':'主胜','D':'平局','A':'客胜'}
def odds_ok(o):
    return (np.isfinite(o)&(o>1)).all(1)
def norm(o):
    q=1/np.asarray(o,dtype=float)
    return q/q.sum(axis=1,keepdims=True)
def result(h,a):
    return np.where(h>a,0,np.where(h==a,1,2))

def history(d):
    """Features for an entire UTC+8 calendar day are generated before any update."""
    forecasts=np.zeros((len(d),5))
    rate=defaultdict(lambda:1500.0)
    queue=defaultdict(lambda:deque(maxlen=8))
    last={}
    for day,g in d.reset_index(drop=True).groupby('date',sort=True):
        updates=[]
        for i,r in enumerate(g.itertuples(index=True)):
            k=r.Index
            h,a=r.home_team_cn,r.away_team_cn
            delta=rate[h]-rate[a]
            def form(t):
                q=queue[t]
                points=np.sum(q,axis=0) if q else np.zeros(3)
                return (points+np.array([4.05,4.05,1.5]))/(len(q)+3)
            gh,ga=form(h),form(a)
            gap=lambda t:min(25,(day-last[t]).days) if t in last else 10
            forecasts[k]=[delta,gh[0]-ga[0],ga[1]-gh[1],gap(h)-gap(a),gh[2]-ga[2]]
            if math.isfinite(r.home_score) and math.isfinite(r.away_score):
                x,y=r.home_score,r.away_score
                s=1. if x>y else .5 if x==y else 0.
                expected=1/(1+10**(-(delta+55)/400))
                updates.append((h,a,20*(s-expected),x,y,s))
        for h,a,dd,x,y,s in updates:
            rate[h]+=dd;rate[a]-=dd
            queue[h].append((x,y,s));queue[a].append((y,x,1-s))
            last[h]=last[a]=day
    return forecasts

def raw(p,shape,form):
    q=np.log(p)
    x=np.column_stack((q[:,0]-q[:,2],q[:,1]-q[:,2]))
    return np.column_stack((x,form)) if shape=='form' else x
def design(x,center,scale):
    return np.column_stack((np.ones(len(x)),np.clip((x-center)/scale,-5,5)))
def fit(p,form,y,shape,reg=.02):
    x=raw(p,shape,form);m=x.mean(0);s=np.where(x.std(0)>0,x.std(0),1)
    X=design(x,m,s); l=np.log(p); t=np.eye(3)[y]
    weights=np.full((X.shape[1],2),reg); weights[0]*=.3
    def f(flat):
        b=flat.reshape(weights.shape)
        z=l+np.column_stack((X@b,np.zeros(len(X))))
        loss=(logsumexp(z,axis=1)-z[np.arange(len(y)),y]).mean()
        jac=(X.T@(softmax(z,axis=1)-t)[:,:2])/len(X)
        return loss+(weights*b*b).sum()/2,(jac+weights*b).ravel()
    o=minimize(f,np.zeros(weights.size),method='L-BFGS-B',jac=True,options={'gtol':1e-8,'maxiter':320})
    if not o.success:raise RuntimeError(o.message)
    return dict(shape=shape,mean=m.tolist(),sd=s.tolist(),coef=o.x.reshape(weights.shape).tolist())
def infer(p,form,model):
    x=design(raw(p,model['shape'],form),np.asarray(model['mean']),np.asarray(model['sd']))
    return softmax(np.log(p)+np.column_stack((x@np.asarray(model['coef']),np.zeros(len(x)))),axis=1)

def clipped_prices(odds,slippage):
    return 1+(np.asarray(odds)-1)*(1-slippage)
def before_sell(k):
    return str(k).lower().strip() in ('true','yes','1','是')
def choose(d,p,kind,edge=.02,allow_paper=False,slippage=.02, naive=False, force=False):
    """At most one result per match; at most one 2x1 per verified or proxy slate."""
    face=d[ODDS].to_numpy(float);o=clipped_prices(face,slippage)
    slate=defaultdict(list); singles=[]
    for idx,r in enumerate(d.itertuples(index=False)):
        if kind=='single' and not (allow_paper or before_sell(getattr(r,'single_ok',''))):continue
        if kind=='double' and not (allow_paper or before_sell(getattr(r,'double_ok',''))):continue
        e=p[idx]*o[idx]-1
        legal=(p[idx]>=.20)&(o[idx]>=1.25)&(o[idx]<=5.)
        if naive:
            j=int(np.argmax(p[idx]))
        else:
            k=np.flatnonzero(legal if force else legal&(e>=edge))
            if not len(k):continue
            j=int(max(k,key=lambda z:e[z]))
        leg=dict(id=str(r.match_id),j=j,prob=float(p[idx,j]),odds=float(o[idx,j]),face=float(face[idx,j]),
                 edge=float(e[j]),date=str(r.date.date()),name=f'{r.home_team_cn} vs {r.away_team_cn}')
        if kind=='single':
            singles.append(make_ticket([leg]))
        else:
            slate_id=getattr(r,'slate','')
            if slate_id:slate[slate_id].append(leg)
    if kind=='single':return singles
    tickets=[]
    for _,legs in sorted(slate.items()):
        cand=[]
        for a,b in combinations(legs,2):
            if a['id']==b['id']:continue
            t=make_ticket([a,b])
            if not naive and (t['prob']<.12 or (not force and t['edge']<edge)):continue
            cand.append(t)
        if cand:tickets.append(max(cand,key=lambda t:t['prob'] if naive else t['edge']))
    return tickets
def make_ticket(legs):
    p=math.prod(l['prob'] for l in legs);o=math.prod(l['odds'] for l in legs)
    return dict(legs=legs,prob=p,odds=o,edge=p*o-1,date=max(x['date'] for x in legs))

def settle(tickets,results):
    out=[]
    for t in tickets:
        y=[results.get(k['id']) for k in t['legs']]
        if any(x is None for x in y):continue # incomplete/cancelled require own confirmed settlement
        won=all(x==k['j'] for x,k in zip(y,t['legs']))
        out.append(dict(date=t['date'],net=(t['odds'] if won else 0.)-1,won=won,combo=' × '.join(f"{k['id']} {LABELS[TARGET[k['j']]]}" for k in t['legs']),odds=t['odds'],model_p=t['prob']))
    return out

def summarize(settled):
    if not settled:return dict(n=0,wins=0,net=0.,roi=None,ci=None,max_drawdown=0.)
    d=pd.DataFrame(settled).sort_values('date',kind='stable'); daily=d.groupby('date').net.sum()
    curve=np.r_[0,daily.cumsum().to_numpy()]
    weeks=(pd.to_datetime(d.date)-pd.Timestamp('2000-01-01')).dt.days//28
    v=d.assign(group=weeks).groupby('group').net.agg(['sum','count']).to_numpy()
    ci=None
    if len(v)>=6:
        rng=np.random.default_rng(816);a=v[rng.integers(len(v),size=(5000,len(v)))].sum(1)
        ci=np.quantile(a[:,0]/a[:,1],[.025,.975]).tolist()
    return dict(n=len(d),wins=int(d.won.sum()),net=float(d.net.sum()),roi=float(d.net.mean()),ci=ci,
                max_drawdown=float((np.maximum.accumulate(curve)-curve).max()),groups=len(v))

def clean_dates(frame):
    d=frame.copy()
    d['date']=pd.to_datetime(d.match_date,format='%Y-%m-%d',errors='raise')
    for col in ['home_score','away_score',*ODDS]:
        d[col]=pd.to_numeric(d[col],errors='coerce') if col in d else np.nan
    d=d.sort_values(['date','match_id'],kind='stable').reset_index(drop=True)
    if d.match_id.duplicated().any(): raise ValueError('重复比赛 ID')
    if d[TEAMS].isna().any().any():raise ValueError('缺少球队')
    return d
