import unittest, json
from risk import D, PLANS, MODES, BASE, read_history, replay, sequence

A,B,C=PLANS.values()
def fake(bits,odds=2):
    return [dict(first="2025-01-01",last="2025-01-01",edge=D(0),hit=b=="1",
                 odds=D(str(odds)),combo=str(i),order=i) for i,b in enumerate(bits)]
class RiskTest(unittest.TestCase):
    def test_cost(self):
        self.assertEqual(sum(B),3100)
        self.assertEqual(sum(C),2890)
        self.assertEqual(replay(fake("0"*12),C)["净损益"],-2890)
    def test_reset_on_cap(self):
        x=replay(fake("000001"),B)
        self.assertEqual((x["净损益"],x["最大回撤"],x["整轮未中"]),(-3000,3100,1))
    def test_reset_on_hit(self):
        self.assertEqual(replay(fake("0101"),B)["净损益"],200)
    def test_hit_but_loss(self):
        x=replay(fake("00001",1.9),B)
        self.assertEqual((x["净损益"],x["中但本轮仍亏"]),(-60,1))
        self.assertEqual(replay(fake("00001",5),C)["净损益"],80)
        self.assertEqual(replay(fake("0"*11+"1",5),C)["净损益"],110)
    def test_missing_funds(self):
        x=replay(fake("000001"),B,3100)
        self.assertEqual((x["已结算"],x["余额"]),(5,0))
        self.assertEqual(replay(fake("01"),B,299)["已结算"],1)
        self.assertEqual(replay(fake("01"),B,300)["已结算"],2)
    def test_empty(self):
        self.assertIsNone(replay([],A)["收益率%"])
    def test_drawdown(self):
        self.assertEqual(replay(fake("110001"),A)["最大回撤"],300)
    def test_timing(self):
        rows=fake("1011")
        rows[1].update(last="2025-01-02",edge=D("0.1"))
        rows[2].update(first="2025-01-02",last="2025-01-02")
        rows[3].update(first="2025-01-03",last="2025-01-03")
        self.assertEqual([x["order"] for x in sequence(rows,MODES[0])],[1,3])
        for row in rows: row["hit"]=not row["hit"]
        self.assertEqual([x["order"] for x in sequence(rows,MODES[0])],[1,3])
    def test_history(self):
        groups=read_history(BASE/"history_v6.csv")
        self.assertEqual(len(groups),12)
        for rows in groups.values():
            sel=sequence(rows,MODES[0])
            self.assertTrue(all(a["last"]<b["first"] for a,b in zip(sel,sel[1:])))
        r=groups[("2025–2026.09","2串1","历史初盘")]
        self.assertEqual(replay(sequence(r,MODES[1]),A)["净损益"],-271.82)
        t=sequence(r,MODES[0])
        self.assertEqual(len(t),308)
        x=replay(t,B,3100)
        self.assertEqual((x["已结算"],x["余额"],x["首次不足日期"]),(12,626.4,"2025-01-25"))
        self.assertEqual(replay(t,B)["净损益"],2631.79)
if __name__=="__main__": unittest.main()
