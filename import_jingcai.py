"""Convert the user's old Chinese odds table, leaving unknown sale flags closed."""
import argparse,csv
from pathlib import Path
from select_tickets import as_cn
FIELDS=['match_id','match_date','home_team_cn','away_team_cn','normal_win','normal_draw','normal_lose','quote_at','kickoff_at','slate','single_ok','double_ok']
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('input',type=Path)
    p.add_argument('--quote-at',required=True,help='实际截图/导出报价北京时间，不能填比赛结束以后')
    p.add_argument('--slate',required=True,help='真实共同可售分组，例如 2026-12-14 周一')
    p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    quote=as_cn(a.quote_at)
    raw=a.input.read_bytes()
    try:text=raw.decode('utf-8-sig')
    except UnicodeDecodeError:text=raw.decode('gb18030')
    with a.out.open('x',newline='',encoding='utf-8-sig') as f:
        w=csv.writer(f);w.writerow(FIELDS)
        for r in csv.DictReader(text.splitlines()):
            kick=as_cn(r['开赛时间'])
            if quote>=kick:raise ValueError('报价时间晚于或等于开球：'+r['场次'])
            w.writerow([f'{a.slate}/{r["场次"]}',kick.date(),r['主队'],r['客队'],r['胜'],r['平'],r['负'],
                        quote.isoformat(),kick.isoformat(),a.slate,
                        r.get('胜平负单关','')=='是',r.get('胜平负过关','')=='是'])
if __name__=='__main__':main()
