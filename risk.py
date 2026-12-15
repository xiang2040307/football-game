"""V6 已结算历史票的离线资金压力测试。仅用 Python 标准库。"""
from collections import defaultdict
from decimal import Decimal as D
from pathlib import Path
from datetime import date
import argparse, csv, json

BASE=Path(__file__).resolve().parent
PLANS={"固定100":(100,), "5档翻倍":(100,200,400,800,1600),
       "12档递增":(100,100,100,100,120,160,200,250,300,380,480,600)}
PANEL={"holdout_2023_24":"2023–2024","holdout_2025_26":"2025–2026.09",
       "newer_official_id_only":"后段可核对编号子集"}
KIND={"single":"单关","double":"2串1"}
PRICE={"archive":"历史初盘","stress":"净赔率98折"}
MODES=("逐日等结算","全票机械排序")
ZERO=D(0)
def read_history(path):
    groups=defaultdict(list)
    with path.open(encoding="utf-8-sig",newline="") as f:
        for r in csv.DictReader(f):
            key=(PANEL[r["panel"]],KIND[r["kind"]],PRICE[r["price"]])
            r["order"]=int(r["order"])
            r["odds"]=D(r["odds"])
            r["edge"]=D(r["edge"])
            if (not r["odds"].is_finite() or r["odds"]<=1 or not r["edge"].is_finite()
                    or date.fromisoformat(r["first"])>date.fromisoformat(r["last"])
                    or r["hit"] not in ("0","1") or not r["combo"]):
                raise ValueError("赔率、日期或赛果异常")
            r["hit"]=r["hit"]=="1"
            groups[key].append(r)
    for g in groups.values():
        if sorted(x["order"] for x in g)!=list(range(len(g))): raise ValueError("次序缺失或重复")
    return groups

def sequence(rows,mode):
    if mode==MODES[1]:
        # 同日内顺序仅为算术对照，可能根本无法逐注结算。
        return sorted(rows,key=lambda x:(x["last"],x["order"]))
    if mode!=MODES[0]: raise ValueError("未知时序")
    # 不使用 hit。当天先按预期净收益排序，若跨日未结算则跳过重叠比赛。
    chosen=[]
    for r in sorted(rows,key=lambda x:(x["first"],-x["edge"],x["order"])):
        if not chosen or r["first"]>chosen[-1]["last"]: chosen.append(r)
    return chosen

def replay(rows,steps,capital=None,trace=None):
    """capital=None 时让离线账本记负数，用于相同票序下的比较。"""
    if not steps or any(x<=0 for x in steps): raise ValueError("档位错误")
    if capital is not None and (not D(capital).is_finite() or capital<0): raise ValueError("本金错误")
    net=turn=peak=dd=cycle=ZERO
    n=hits=i=full=lost_hits=maximum=streak=longest=0
    stop=""
    for r in rows:
        amount=D(steps[i])
        if capital is not None and D(capital)+net<amount:
            stop=r["first"]
            break
        stage=i+1
        profit=amount*(r["odds"]-1) if r["hit"] else -amount
        n+=1
        maximum=max(maximum,int(amount))
        turn+=amount
        net+=profit
        peak=max(net,peak)
        dd=max(dd,peak-net)
        cycle+=profit
        if r["hit"]:
            hits+=1
            lost_hits+=int(cycle<0)
            streak=0
            state="中但本轮仍亏" if cycle<0 else "命中"
            i=0
        else:
            streak+=1
            longest=max(streak,longest)
            i=(i+1)%len(steps)
            full+=int(i==0)
            state="整轮未中" if i==0 else "未中"
        if trace is not None:
            trace.append([n,r["first"],r["last"],r["combo"],r["odds"],stage,amount,
                          state,profit,cycle,net,peak-net])
        if i==0: cycle=ZERO
    return {"已结算":n,"命中":hits,"投入":float(turn),"净损益":round(float(net),4),
            "收益率%":round(float(100*net/turn),4) if turn else None,
            "最大回撤":round(float(dd),4),"最高单笔":maximum,"最长连败":longest,
            "整轮未中":full,"中但本轮仍亏":lost_hits,
            "余额":round(float(D(capital)+net),4) if capital is not None else None,
            "首次不足日期":stop}

def write_csv(path,keys,rows):
    with path.open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.writer(f)
        w.writerow(keys)
        w.writerows(rows)

def main():
    pa=argparse.ArgumentParser(description=__doc__)
    pa.add_argument("--capital",type=D,default=D(3100),help="用于检验资金不足的模拟初始额")
    pa.add_argument("--out",type=Path,default=BASE/"结果")
    args=pa.parse_args()
    if not args.capital.is_finite() or args.capital<=0: pa.error("本金须为有限正数")
    args.out.mkdir(exist_ok=True,parents=True)
    out=[]
    trace_rows=[]
    for (panel,kind,price),rows in read_history(BASE/"history_v6.csv").items():
        for mode in MODES:
            tickets=sequence(rows,mode)
            for name,steps in PLANS.items():
                trace=[]
                stats=replay(tickets,steps,trace=trace)
                limited=replay(tickets,steps,args.capital)
                out.append(dict(期间=panel,玩法=kind,赔率=price,顺序=mode,方案=name,
                      原票数=len(rows),**stats,模拟本金=float(args.capital),
                      有限资金完成注数=limited["已结算"],首次不足=limited["首次不足日期"],
                      有限资金余额=limited["余额"],有限资金净损益=limited["净损益"],
                      有限资金最大回撤=limited["最大回撤"]))
                if price==PRICE["archive"] and mode==MODES[0]:
                    trace_rows.extend([[panel,kind,name]+x for x in trace])
                    print(panel,kind,name,stats["已结算"],stats["收益率%"],stats["净损益"],
                          stats["最大回撤"],stats["最长连败"],stats["整轮未中"],
                          stats["中但本轮仍亏"],limited["已结算"],limited["余额"])
    if not out: raise ValueError("没有已结算的历史行")
    write_csv(args.out/"汇总.csv",out[0].keys(),[r.values() for r in out])
    write_csv(args.out/"逐日初盘明细.csv",
              ["期间","玩法","方案","序号","首场日","末场日","记录","赔率","档位","金额",
               "结果","单票净损益","本轮至此","累计净损益","当前回撤"],trace_rows)
    (args.out/"risk.json").write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding="utf-8")
    print("仅为历史强制出票压力测试。严格筛选为零票。收益率以累计投入为分母。")
if __name__=="__main__": main()
