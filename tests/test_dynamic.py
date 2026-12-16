import unittest
from experiments.dynamic.replay import audit
from experiments.dynamic.runner import Session, build, choose, evaluate, read_json, OUT


class Dynamic(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = Session()
        build(cls.s)

    def test_exact_rational_keys_and_ties(self):
        rows = [["0",v,v] for v in ("-1/2","1/2","1/4","-1/4","3","5/8")]
        self.assertEqual(choose(self.s,rows,range(6),[0,1,2])[:2],[1,1])
        self.assertEqual(choose(self.s,rows,range(6),[0])[:2],[None,6])

    def test_si_runs_without_host_histogram(self):
        from unittest.mock import patch
        from experiments.dynamic import runner
        plan = dict(runner.PLAN,test=[["fixture",[],[],0]],modes=["si"])
        data = {"fixture":[["0",str(i)]+["0"]*10 for i in range(54)]}
        with patch.object(runner,"PLAN",plan), patch.object(runner,"Counter",side_effect=AssertionError):
            calls,traces,extra = evaluate(self.s,data)
        self.assertEqual(len(calls),1)
        self.assertEqual(calls[0][3:5],[1,1])
        self.assertFalse(extra)
        for _,target,_,events,_ in traces:
            self.assertEqual(events[-1][2],(target,))

    def test_independent_replay(self):
        result = audit()
        self.assertEqual(result,read_json(OUT/"report.json"))
        self.assertEqual(result["budgets"]["12"]["si"]["ambiguous"],result["extra"]["cases"])
        self.assertGreater(result["extra"]["unique"],0)
