"""将 risk.py 的默认 3100 元压力测试做成可离线打开的中文报告。"""
from risk import BASE, PLANS, PANEL, MODES, sequence, read_history, replay, KIND
from math import ceil, log10
from pathlib import Path

colors=["#086c70","#c2442a","#604ac5"]
labels=["固定 100 元","5 档翻倍","12 档递增"]
def amount(v):
    return f"{v:,.2f}".replace("-","−")
def plot(curves,n):
    levels=[v for line in curves for v in line]+[0,3100]
    raw=(max(levels)-min(levels))/4
    base=10**int(log10(raw))
    step=next(f*base for f in [1,1.5,2,2.5,3,4,5,6,8,10] if f*base>=raw)
    hi=ceil(max(levels)/step)*step
    lo=-ceil(-min(levels)/step)*step
    x=lambda i:92+834*i/n
    y=lambda v:22+252*(hi-v)/(hi-lo)
    svg=['<svg viewBox="0 0 952 330" role="img" aria-label="三套方案依次结算后的模拟余额，圆点代表结束位置">']
    for j in range(round((hi-lo)/step)+1):
        v=lo+j*step
        color="#84918d" if not v else "#dce4e2"
        svg.append(f'<path d="M92 {y(v):.2f}h834" stroke="{color}"/><text x="79" y="{y(v)+5:.2f}" text-anchor="end">{v:,.0f}</text>')
    for i in [0,round(n/4),round(n/2),round(n*3/4),n]:
        svg.append(f'<text x="{x(i):.1f}" y="308" text-anchor="middle">{i}</text>')
    for line,c,l in zip(curves,colors,labels):
        pts=" ".join(f"{x(i):.1f},{y(v):.1f}" for i,v in enumerate(line))
        svg.append(f'<polyline points="{pts}" fill="none" stroke="{c}" stroke-width="2.3" stroke-linejoin="round"><title>{l}</title></polyline>')
        svg.append(f'<circle cx="{x(len(line)-1):.2f}" cy="{y(line[-1]):.2f}" fill="{c}" r="5" stroke="#fff" stroke-width="1.5"><title>{l} · 第 {len(line)-1} 张 · {amount(line[-1])} 元</title></circle>')
    return "".join(svg)+"</svg>"

def block(panel,kind,rows,capped):
    tickets=sequence(rows,MODES[0])
    n=len(tickets)
    desc=f'{panel} · {kind}　/　{len(rows)} 张历史纸票中保留 {n} 张，命中 {sum(r["hit"] for r in tickets)} 张'
    curves=[]
    tab=""
    for name,steps,c,l in zip(PLANS,PLANS.values(),colors,labels):
        trace=[]
        st=replay(tickets,steps,3100 if capped else None,trace)
        line=[3100]+[3100+float(r[-2]) for r in trace]
        curves.append(line)
        k=st['已结算']
        cap=st['首次不足日期'] or '已跑完'
        lose=amount(st['净损益'])
        roi=st["收益率%"]
        v=cap if capped else f'{roi:+.2f}%'
        tab+=f'<tr><th scope="row" style="color:{c}"><i></i>{l}</th><td>{k}</td><td>{amount(line[-1])}</td><td>{lose}</td><td>{amount(st["最大回撤"])}</td><td>{v}</td></tr>'
    tip="余额不足时停止，圆点之后没有继续投入。三种方案的实际结算票数可能不同。" if capped else "假定可无限垫资。余额可以跌破零，收益率以累计投入为分母。此图用于比较同一票序的损益。"
    last="首次不足日期" if capped else "收益率"
    return f"""<section><h2>{desc}</h2><div class="scroll"><table><thead><tr><th>金额规则</th><th>已结算</th><th>期末余额</th><th>净损益</th><th>最大回撤</th><th>{last}</th></tr></thead><tbody>{tab}</tbody></table></div>
    <div class="row"><b>模拟余额（元）</b><span>横轴为已结算票数</span></div>{plot(curves,n)}<p class="caption">{tip}</p></section>"""

def main():
    groups=read_history(BASE/"history_v6.csv")
    keys=[(p,k,"历史初盘") for p in [PANEL['holdout_2025_26'],PANEL['holdout_2023_24'],PANEL['newer_official_id_only']] for k in ["2串1","单关"]]
    names=["后段 · 2 串 1","后段 · 单关","前段 · 2 串 1","前段 · 单关","编号子集 · 2 串 1","编号子集 · 单关"]
    def choice(idx,group,title,active):
        return f'<input type="radio" id="{idx}" name="{group}" {"checked" if active else ""}><label for="{idx}">{title}</label>'
    tabs=''.join(choice("p"+str(i),"period",v,i==0) for i,v in enumerate(names))
    scopes=choice("limit","budget","3,100 元，不补款",True)+choice("all","budget","允许负余额，跑完全程",False)
    cases=""
    rules=""
    for i,(p,k,q) in enumerate(keys):
        for cap in [True,False]:
            mode="limit" if cap else "all"
            key=f"r{i}{mode}"
            rules+=f"#p{i}:checked~#{mode}:checked~#{key}{{display:block}}"
            cases+=f'<div class="case" id="{key}">'+block(p,k,groups[(p,k,q)],cap)+'</div>'
    html="""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>胜平负 V6 ｜ 投入金额与连败压力测试</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f0f3f1;color:#1b3533;font:16px/1.7 system-ui,'Microsoft Yahei',sans-serif;font-variant-numeric:tabular-nums}main{max-width:1070px;margin:auto;padding:38px 26px}header,section,article{border-radius:15px;padding:28px;background:white}header{background:#113a39;color:white}small{font-weight:700;letter-spacing:1px;color:#a8e0cd}
h1{font-size:clamp(25px,4vw,40px);margin:10px 0 8px;line-height:1.32}p{margin:8px 0}header p{color:#e0eeeb;max-width:890px}h2{font-size:19px;margin:0 0 15px}strong{color:#ffd7a5}h3{font-size:14px;letter-spacing:1px;margin:20px 0 5px;color:#506260}
input{position:absolute;opacity:0;width:1px;height:1px}label{display:inline-block;background:white;padding:7px 14px;border:1px solid #d4dfda;cursor:pointer;margin:0 6px 6px 0;border-radius:7px;font-weight:600;font-size:14px}input:checked+label{background:#115c59;color:white;border-color:#115c59}input:focus-visible+label{outline:3px solid #d6913a}label:hover{border-color:#115c59}
.case{display:none}section,article{margin:14px 0}.scroll{overflow:auto}table{border-collapse:collapse;width:100%;white-space:nowrap}th,td{font-size:15px;text-align:right;padding:10px 8px;border-bottom:1px solid #dce4e1}th:first-child{text-align:left}thead th{background:#f3f6f5;color:#516560;font-size:14px}i{display:inline-block;width:10px;height:10px;border-radius:100%;background:currentColor;margin-right:7px}.row{display:flex;justify-content:space-between;margin:25px 0 0;font-size:14px}svg{display:block;width:100%;font:16px system-ui;fill:#526463}.caption,footer{color:#506461;font-size:14px}article p{font-size:15px}a{color:#076865}
@media(max-width:680px){main{padding:14px 9px}header,section,article{padding:15px}label{font-size:13px;padding:6px 9px}th,td{font-size:13px}h2{font-size:16px}svg{font-size:21px}.scroll th:first-child{position:sticky;left:0;background:white}}
"""+rules+"""</style><main><header><small>胜平负 V6　/　历史压力测试</small>
<h1>五档翻倍在第 13 张票前停下了</h1>
<p>2025 年至 2026 年 9 月的 2 串 1 模拟中，3,100 元起步，结算 12 张后还剩 <strong>626.40 元</strong>，不足以支付下一档的 800 元。只有允许负余额，才能跑完这 308 张票并录得 2,631.79 元的账面盈利。</p></header>
<h3>选择期间与玩法</h3>"""+tabs+"<h3>选择资金限制</h3>"+scopes+cases+"""
<article><h2>如何读这次回测</h2>
<p><b>严格筛选没有出票。</b> V6 的两个测试期共 7,644 场，严格组均为空。图表采用强制出票的历史对照组，固定 100 元、5 档翻倍与 12 档递增分别从 3,100 元起算。三组使用相同的候选顺序，每个期间独立起算，不能把子集再计入总数。</p>
<p><b>怎样排先后。</b> 每个玩法按首场日期每天最多取一张，在符合原条件的票中选模型预期净收益率最高者。跨日票等到末场日之后才允许下一张。没有逐场可售及结算时间证明，日期仅作近似。末场日最晚为 2026 年 9 月 27 日。编号子集只保留后段带体彩来源标识且能核对期组的比赛，再重新组票。</p>
<p><b>怎样记账。</b> 命中即重置，全轮未中也重置。中票也可能整轮亏损。若赔率为 1.90，第 5 档才中，整轮为 1,600 × 1.90 − 3,100 = −60 元。12 档即使每次赔率都为 5.00，第 5 注才中也只赚 80 元。最大回撤是从此前余额最高点到之后低点的最大差额。</p>
<p><b>结果随样本变化。</b> 在前段 390 张 2 串 1 上，允许负余额的 5 档翻倍亏损 30,900.13 元。后段相同玩法允许负余额时最大回撤仍有 17,071.36 元。资金规则没有改变单票命中率，本次模拟无法证明持续获利。</p></article>
<footer>前段为 2023–2024 年，后段为 2025 年至 2026 年 9 月 27 日。图表仅用历史初盘，组合赔率以乘积估算，未核实实际可售性与成交价。<a href="https://github.com/qqyg000/lottery-football/blob/0ed423b68eb6bc2fc9015e0f07cabccc033f8dc3/src/main/resources/data/historical_odds_data.csv">原始数据版本</a>　·　<a href="https://github.com/QJHWC/football-prediction">研究参考项目</a></footer></main></html>"""
    (BASE/"V6_倍投压力测试.html").write_text(html,encoding="utf-8")
if __name__=="__main__": main()
