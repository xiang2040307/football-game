"""Settle a sealed paper list against a separately obtained score CSV."""
import argparse,json
from pathlib import Path
import pandas as pd
from model import settle,summarize
from select_tickets import seal
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('lock',type=Path);p.add_argument('results',type=Path);a=p.parse_args()
    lock=json.loads(a.lock.read_text(encoding='utf-8'))
    claim=lock.pop('lock_sha256')
    if seal(lock)!=claim: raise ValueError('锁单校验失败，不能评分')
    data=pd.read_csv(a.results,dtype={'match_id':str})
    if data.match_id.duplicated().any(): raise ValueError('赛果编号重复')
    market={'H':0,'D':1,'A':2,'胜':0,'平':1,'负':2}
    outcomes={str(r.match_id):market[r.result] for r in data.itertuples(index=False) if r.result in market}
    out={}
    for kind,tickets in lock['paper'].items():
        rows=settle(tickets,outcomes)
        out[kind]=dict(**summarize(rows),pending_or_requires_manual_settlement=len(tickets)-len(rows),details=rows)
    print(json.dumps(out,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
