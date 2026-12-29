import json, unittest
from pathlib import Path
R=Path(__file__).resolve().parents[1]
class HistoryAudit(unittest.TestCase):
    def test_reconciled_history(self):
        h=json.loads((R/'futurosHistorico.json').read_text())
        a=json.loads((R/'data/futuros-historical-audit-2026-12-29.json').read_text())
        s=json.loads((R/'data/futuros-ultimo.json').read_text())
        ds=h['dates']; keys=set(h)-{'dates'}
        self.assertEqual(ds,sorted(set(ds)))
        self.assertTrue(all(len(h[k])==len(ds) for k in keys))
        end=a['range'][1]; start=a['range'][0]
        ix=[i for i,d in enumerate(ds) if start<=d<=end]
        count=sum(h[k][i] is not None for i in ix for k in keys)
        self.assertEqual(len(ix),a['counts']['official_trading_dates'])
        self.assertEqual(count,a['counts']['official_prices'])
        self.assertTrue(all(sum(h[k][i] is not None for k in keys)>=10 for i in ix))
        for x in a['replaced']:
            self.assertEqual(h[x['contract']][ds.index(x['date'])],x['official'])
        for x in a['unconfirmed']:
            self.assertTrue(x['date'] not in ds or h[x['contract']][ds.index(x['date'])] is None)
        self.assertIn(s['date'],ds)
        for k,v in s['contracts'].items():
            self.assertEqual(h[k][ds.index(s['date'])],v['settlement'])
        self.assertTrue(all(k in keys for k in ['ENE 26','FEB 26','MAR 26','ABR 26','MAY 26','JUN 26','JUL 26','AGO 26']))
if __name__=='__main__': unittest.main()
