import unittest
import numpy as np,pandas as pd
from model import *
from select_tickets import as_cn,seal,select
from backtest import slate
def fixture():
    return pd.DataFrame([
        dict(match_id='F1',match_date='2027-01-01',home_team_cn='A',away_team_cn='B',normal_win=2.1,normal_draw=3.5,normal_lose=3.5,quote_at='2027-01-01 18:40',kickoff_at='2027-01-01 21:00',slate='Z',single_ok='true',double_ok='true'),
        dict(match_id='F2',match_date='2027-01-01',home_team_cn='C',away_team_cn='D',normal_win=2.2,normal_draw=3.4,normal_lose=3.5,quote_at='2027-01-01 18:40',kickoff_at='2027-01-01 22:00',slate='Z',single_ok='',double_ok='true')])
class Tests(unittest.TestCase):
    def test_time_group_history(self):
        d=fixture()
        d=pd.concat([d,pd.DataFrame([dict(d.iloc[0],match_id='F3',match_date='2027-01-02')])])
        d['home_score']=[4,2,0];d['away_score']=[0,1,2]
        a=history(clean_dates(d))
        d.iloc[0,d.columns.get_loc('home_score')]=0
        b=history(clean_dates(d))
        np.testing.assert_allclose(a[:2],b[:2])
        self.assertFalse(np.allclose(a[2],b[2]))
    def test_slates(self):
        self.assertEqual(slate(pd.Timestamp('2026-12-15'),'周一005'),'2026-12-14')
        self.assertEqual(slate(pd.Timestamp('2026-12-15'),'周六005'),'')
    def test_paper_and_flags(self):
        d=clean_dates(fixture())
        p=np.array([[.65,.2,.15],[.64,.2,.16]])
        a=choose(d,p,'single')
        b=choose(d,p,'double')
        self.assertEqual(len(a),1);self.assertEqual(len(b),1)
        self.assertEqual(b[0]['legs'][0]['id'],'F1')
        d.loc[1,'slate']='another slate'
        self.assertEqual(choose(d,p,'double'),[])
    def test_settlement_both_must_win(self):
        d=clean_dates(fixture());p=np.array([[.65,.2,.15],[.64,.2,.16]])
        b=choose(d,p,'double')
        self.assertEqual(settle(b,{'F1':0,'F2':1})[0]['net'],-1.)
        self.assertAlmostEqual(settle(b,{'F1':0,'F2':0})[0]['net'],b[0]['odds']-1)
        self.assertEqual(settle(b,{'F1':0}),[])
    def test_price_slippage_and_minimum_timing(self):
        self.assertAlmostEqual(float(clipped_prices([3.],.02)[0]),2.96)
        m=__import__('json').loads(Path('frozen_model.json').read_text(encoding='utf-8'))
        d=fixture()
        z=select(d,m,as_cn('2027-01-01 23:00'))
        self.assertEqual(z['screened'],0)
        c=select(d,m,as_cn('2027-01-01 19:00'))
        self.assertEqual(c['screened'],2);self.assertEqual(c['real'],{'single':[],'double':[]})
    def test_tampering_changes_lock(self):
        self.assertNotEqual(seal({'bet':'D'}),seal({'bet':'H'}))
if __name__=='__main__':unittest.main()
