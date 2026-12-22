import unittest
from scripts.sync_futuros_a3 import reconcile, contract_key, expiry

KEYS=["DIC 26","ENE 27","FEB 27","MAR 27","ABR 27","MAY 27","JUN 27","JUL 27","AGO 27","SEP 27","OCT 27","NOV 27"]
def rows(offset=0):
    return {k:{"settlement":1600+i*25+offset,"volume":100} for i,k in enumerate(KEYS)}

class TestA3(unittest.TestCase):
    def test_symbol_filter(self):
        self.assertEqual(contract_key("DLR122026"),"DIC 26")
        self.assertIsNone(contract_key("DLR122026C1700"))
        self.assertIsNone(contract_key("DLR132026"))
    def test_merge_idempotent_and_extend(self):
        history={"dates":["2026-12-15"],"DIC 26":[1600]}
        daily={"2026-12-15":rows(),"2026-12-16":rows(2)}
        result, snapshot, stats=reconcile(history,daily,{})
        self.assertEqual(stats["additions"],23)
        self.assertEqual(stats["new_dates"],1)
        self.assertEqual(len(snapshot["contracts"]),12)
        self.assertEqual(result["DIC 26"],[1600,1602])
        self.assertEqual(reconcile(result,daily,{})[0],result)
        self.assertEqual(reconcile(result,daily,{})[2]["additions"],0)
    def test_partial_skipped(self):
        history={"dates":["2026-12-15"],"DIC 26":[1600]}
        result,snap,stats=reconcile(history,{"2026-12-16":{"DIC 26":{"settlement":1601,"volume":1}}},{})
        self.assertEqual(result,history)
        self.assertIsNone(snap)
        self.assertEqual(stats["skipped_partial"],["2026-12-16"])
    def test_prior_conflict_preserved(self):
        history={"dates":["2026-12-15"],"DIC 26":[1599]}
        result,_,stats=reconcile(history,{"2026-12-15":rows(),"2026-12-16":rows(2)},{})
        self.assertEqual(result["DIC 26"][0],1599)
        self.assertEqual(stats["conflicts_preserved"],1)
    def test_latest_conflict_stops(self):
        history={"dates":["2026-12-15"],"DIC 26":[1599]}
        with self.assertRaises(ValueError): reconcile(history,{"2026-12-15":rows()},{})
    def test_expiry(self):
        self.assertEqual(expiry("DIC 26",{"2026-12-31":"feriado"}),"2026-12-30")
        self.assertEqual(expiry("ENE 27",{}),"2027-01-29")

if __name__ == "__main__": unittest.main()
