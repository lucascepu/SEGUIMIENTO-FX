import unittest
from scripts.sync_futuros_a3 import reconcile, contract_key, catalog_expiries, EXPIRY_SOURCE

KEYS=["DIC 26","ENE 27","FEB 27","MAR 27","ABR 27","MAY 27","JUN 27","JUL 27","AGO 27","SEP 27","OCT 27","NOV 27"]
EXPIRIES=dict(zip(KEYS,["2026-12-30","2027-01-29","2027-02-26","2027-03-31","2027-04-30","2027-05-31","2027-06-30","2027-07-30","2027-08-31","2027-09-30","2027-10-29","2027-11-30"]))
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
        result, snapshot, stats=reconcile(history,daily,EXPIRIES)
        self.assertEqual(stats["additions"],23)
        self.assertEqual(stats["new_dates"],1)
        self.assertEqual(len(snapshot["contracts"]),12)
        self.assertEqual(snapshot["expiry_source"],EXPIRY_SOURCE)
        self.assertEqual(snapshot["contracts"]["DIC 26"]["expiry"],"2026-12-30")
        self.assertEqual(result["DIC 26"],[1600,1602])
        self.assertEqual(reconcile(result,daily,EXPIRIES)[0],result)
        self.assertEqual(reconcile(result,daily,EXPIRIES)[2]["additions"],0)
    def test_partial_skipped(self):
        history={"dates":["2026-12-15"],"DIC 26":[1600]}
        result,snap,stats=reconcile(history,{"2026-12-16":{"DIC 26":{"settlement":1601,"volume":1}}},{})
        self.assertEqual(result,history)
        self.assertIsNone(snap)
        self.assertEqual(stats["skipped_partial"],["2026-12-16"])
    def test_prior_conflict_preserved(self):
        history={"dates":["2026-12-15"],"DIC 26":[1599]}
        result,_,stats=reconcile(history,{"2026-12-15":rows(),"2026-12-16":rows(2)},EXPIRIES)
        self.assertEqual(result["DIC 26"][0],1599)
        self.assertEqual(stats["conflicts_preserved"],1)
    def test_latest_conflict_stops(self):
        history={"dates":["2026-12-15"],"DIC 26":[1599]}
        with self.assertRaises(ValueError): reconcile(history,{"2026-12-15":rows()},EXPIRIES)
    def test_catalog_filter_and_exact_date(self):
        raw=[{"symbol":"DLR122026","securityType":"FUT","product":"DLR","maturityDate":"2026-12-29"},
             {"symbol":"DLR122026M","securityType":"FUT","product":"DLR","maturityDate":"2026-12-31"},
             {"symbol":"DLR122026 Call 1600","securityType":"OPT","product":"DLR","maturityDate":"2026-12-31"}]
        self.assertEqual(catalog_expiries(raw),{"DIC 26":"2026-12-29"})
        # Una modificación del mercado manda, aun si contradice el calendario de feriados.
        history={"dates":["2026-12-15"],"DIC 26":[1600]}
        _,snap,_=reconcile(history,{"2026-12-16":rows(2)},{**EXPIRIES,"DIC 26":"2026-12-29"})
        self.assertEqual(snap["contracts"]["DIC 26"]["expiry"],"2026-12-29")

    def test_missing_official_expiry_fails_closed(self):
        history={"dates":["2026-12-15"],"DIC 26":[1600]}
        with self.assertRaisesRegex(ValueError,"Vencimiento oficial"):
            reconcile(history,{"2026-12-16":rows(2)},{k:v for k,v in EXPIRIES.items() if k!="ENE 27"})

    def test_conflicting_catalog_fails(self):
        with self.assertRaises(ValueError):
            catalog_expiries([{"symbol":"DLR122026","securityType":"FUT","product":"DLR","maturityDate":v}
                              for v in ("2026-12-30","2026-12-31")])

    def test_maturity_can_cross_calendar_month(self):
        self.assertEqual(catalog_expiries([{"symbol":"DLR032020","securityType":"FUT","product":"DLR","maturityDate":"2020-04-01"}]),
                         {"MAR 20":"2020-04-01"})

    def test_rolling_curve_uses_official_expiry(self):
        history={"dates":["2026-12-30"],"DIC 26":[1630],"ENE 27":[1663]}
        # Diciembre ya venció; no exigirlo en la siguiente rueda de enero.
        current={k:v for k,v in rows(2).items() if k!="DIC 26"}
        _,snap,_=reconcile(history,{"2027-01-04":current},EXPIRIES)
        self.assertNotIn("DIC 26",snap["contracts"])

if __name__ == "__main__": unittest.main()
