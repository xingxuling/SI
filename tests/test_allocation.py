import unittest
from itertools import product
from four_equations import nat,items
from wave_inversion import linked
from experiments.allocation.runner import Session,build,decide,read_json,OUT
from experiments.allocation.replay import audit


class Allocation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = Session()
        build(cls.s)

    def allocate(self, mode, cap, jobs):
        rows = linked([["job",f"j{i}",nat(n),nat(v)] for i,(n,v) in enumerate(jobs)])
        return items(self.s.run([mode,nat(cap),rows],"allocate")["value"])

    def test_priority_ties_and_saturated_jobs(self):
        jobs = [(5,4),(6,2),(4,0),(9,9)]
        self.assertEqual(self.allocate("gain",2,jobs),
                         [["expand","j1"],["expand","j2"],["pending","j0"]])
        self.assertEqual(self.allocate("order",2,jobs),
                         [["expand","j0"],["expand","j1"],["pending","j2"]])
        self.assertEqual(self.allocate("gain",0,[(3,1)]),[["pending","j0"]])

    def test_pending_is_not_impossibility(self):
        lines = [list(bits) for bits in product("01",repeat=3)]
        def run(mode):
            return decide(self.s,lines,mode,range(8),0,range(3),3)
        action,value,stats = run("gain0")
        self.assertEqual((action,value,stats["expanded"],len(stats["pending"])),("pending",0,0,6))
        self.assertEqual(run("gain8")[:2],(0,8))

    def test_archived_overflows(self):
        for name,mode,pool,action,score,stats in read_json(OUT/"regression.json"):
            self.assertEqual(stats["eligible"],54 if name=="tip" else 64)
            if mode=="cap48":
                self.assertEqual(stats["expanded"],0)
            if mode=="gain8":
                self.assertEqual(stats["expanded"],8)
                self.assertTrue(stats["pending"])

    def test_all_traces(self):
        report = audit()
        self.assertEqual(report,read_json(OUT/"report.json"))
        self.assertEqual(report["trials"],5184)
        for b,modes in report["budgets"].items():
            for cap in ("8","48"):
                paired = report["paired"][b][cap]
                self.assertEqual(paired.get("win",0)-paired.get("loss",0),
                                 modes["gain"+cap]["unique"]-modes["order"+cap]["unique"])
