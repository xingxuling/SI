import unittest
from itertools import product
from experiments.depth.runner import Session,build,decide,OUT,read_json
from experiments.depth.replay import audit


class Depth(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = Session()
        build(cls.s)

    def test_zero_two_step_value_can_hide_complete_solution(self):
        lines = [list(bits) for bits in product("01",repeat=3)]
        def run(mode):
            return decide(self.s,lines,mode,range(8),0,range(3),3)
        self.assertEqual(run("stop")[:2],("abstain",0))
        self.assertEqual(run("two")[:2],(0,0))
        action,score,cost = run("cap8")
        self.assertEqual((action,score,cost["expanded"]),(0,8,6))

    def test_cap_and_saturation(self):
        lines = [list(bits)+list(bits[:2]) for bits in product("01",repeat=3)]
        small = decide(self.s,lines,"cap8",range(8),0,range(5),5)
        large = decide(self.s,lines,"cap48",range(8),0,range(5),5)
        self.assertEqual((small[2]["eligible"],small[2]["expanded"]),(10,0))
        self.assertEqual(large[2]["expanded"],10)
        self.assertEqual(large[1],8)
        complete = decide(self.s,lines,"cap48",range(4),0,range(5),5)
        self.assertEqual((complete[1],complete[2]["depth"]),(4,2))

    def test_independent_replay(self):
        result = audit()
        self.assertEqual(result,read_json(OUT/"report.json"))
        self.assertEqual(result["trials"],3888)
        for modes in result["budgets"].values():
            self.assertGreaterEqual(modes["oracle"]["unique"],max(r["unique"] for r in modes.values()))
