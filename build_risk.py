"""用 V6 原有模型和冻结参数重建历史纸票。仅比较，不产生未来选票。"""
from pathlib import Path
import argparse, csv, hashlib, json, math
import numpy as np
import pandas as pd
from model import clean_dates, history, norm, result, infer, choose, settle, ODDS, odds_ok
from backtest import slate, DEV_END, FIRST_END, END

BASE = Path(__file__).resolve().parent
def load_json(name):
    return json.loads((BASE/name).read_text(encoding="utf-8"))

def main():
    pa=argparse.ArgumentParser(description=__doc__)
    pa.add_argument("archive",nargs="?",type=Path,default=BASE/"historical_odds_data.csv")
    args=pa.parse_args()
    model=load_json("frozen_model.json")
    metrics=load_json("metrics.json")
    if hashlib.sha256(args.archive.read_bytes()).hexdigest()!=model["data_sha256"]:
        raise ValueError("历史表与 V6 版本不一致")
    d=clean_dates(pd.read_csv(args.archive,encoding="utf-8-sig",low_memory=False))
    d=d[(d.date<END)&d.home_score.notna()&d.away_score.notna()].copy().reset_index(drop=True)
    issue=pd.Series([slate(day,no) for day,no in zip(d.date,d.sporttery_match_number)])
    d["verified"]=d.match_id.astype(str).str.startswith("HIS-SPT-") & issue.ne("")
    d["slate"]=np.where(issue.ne(""),issue,d.date.dt.strftime("%Y-%m-%d"))
    x=history(d)
    price=d[ODDS].to_numpy(float)
    keep=odds_ok(price)
    d=d.loc[keep].reset_index(drop=True)
    p=norm(price[keep])
    shrunk=.5*p+.5*infer(p,x[keep],model["form"])
    windows={"holdout_2023_24":(d.date>=DEV_END)&(d.date<FIRST_END),
             "holdout_2025_26":d.date>=FIRST_END,
             "newer_official_id_only":(d.date>=FIRST_END)&d.verified}
    output=[]
    for w,mask in windows.items():
        m=metrics["panels"][w]
        sub=d.loc[mask].reset_index(drop=True)
        if len(sub)!=m["n"]: raise ValueError("样本量不符")
        probs=shrunk[mask.to_numpy()]
        sale=sub[["date","match_id","home_team_cn","away_team_cn","slate",*ODDS]]
        for label,slip,force in [("form_shrunk_at_2pct",.02,False),
                                  ("forced_model_at_archive_quote",0,True),
                                  ("forced_model_best_in_range",.02,True)]:
            for kind in ("single","double"):
                chosen=choose(sale,probs,kind,edge=.02,allow_paper=True,slippage=slip,force=force)
                # 先冻结每张纸票的选项，再用独立赛果结算。
                observed=dict(zip(sub.match_id.astype(str),result(sub.home_score,sub.away_score)))
                paid=settle(chosen,observed)
                original=m["strategies"][label][kind]
                if not (len(chosen)==len(paid)==original["n"] and sum(int(v["won"]) for v in paid)==original["wins"]
                        and math.isclose(math.fsum(v["net"] for v in paid),original["net"],abs_tol=1e-7)):
                    raise ValueError("未复现原结果 "+w+label+kind)
                if not force and paid: raise ValueError("严格组改变，需单独报告")
                if not force: print(w,kind,"严格筛选",len(paid))
                for i,(ticket,row) in enumerate(zip(chosen,paid)):
                    begin=min(x["date"] for x in ticket["legs"])
                    output.append(dict(panel=w,price="archive" if slip==0 else "stress",kind=kind,
                        order=i,first=begin,last=row["date"],combo=row["combo"],odds=round(row["odds"],10),
                        edge=round(ticket["edge"],12),hit=int(row["won"])))
    with (BASE/"history_v6.csv").open("w",encoding="utf-8-sig",newline="") as f:
        wr=csv.DictWriter(f,fieldnames=list(output[0]))
        wr.writeheader()
        wr.writerows(output)
    print("全部 18 组与原 V6 的注数、命中数、净收益一致。已保存 history_v6.csv")
if __name__=="__main__": main()
