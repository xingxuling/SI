import unittest

from experiments.horizon.runner import Session,build,choose,read_json,OUT
from experiments.horizon.replay import audit,integer


class Horizon(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = Session()
        build(cls.s)

    def test_delayed_identification(self):
        lines = [list(row) for row in ["0002","2110","0200","0022","2122","1200"]]
        def plan(mode,budget):
            v,_,_ = choose(self.s,lines,range(6),0,range(4),budget,mode)
            return v[1],integer(v[2]),integer(v[3])
        self.assertEqual(plan("one",2),("p0",1,1))
        self.assertEqual(plan("two",2),("p1",6,0))
        self.assertEqual(plan("two",1),plan("one",1))

    def test_unaffordable_and_no_split(self):
        rows = [list("00000"), list("00001")]
        for mode in ("one","two"):
            self.assertEqual(choose(self.s,rows,range(2),0,[0,4],2,mode)[0],"budget")
            self.assertEqual(choose(self.s,rows,range(2),0,[0],2,mode)[0],"ambiguous")

    def test_a7_regression(self):
        results = read_json(OUT/"regression.json")
        self.assertEqual([r[4][1][0] for r in results],[1,11,11,11])
        self.assertEqual([r[5] for r in results],["budget","unique","unique","unique"])

    def test_full_archive(self):
        report = audit()
        self.assertEqual(report,read_json(OUT/"report.json"))
        for b,d in report["deltas"].items():
            self.assertGreaterEqual(d["gap"],0)
            pair = report["paired"][b]
            self.assertEqual(d["depth"],pair.get("win",0)-pair.get("loss",0))
