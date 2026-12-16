import unittest

from experiments.design.runner import Session, build, select, OUT, read_json
from experiments.design.replay import audit


class Design(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.session = Session()
        build(cls.session)

    def pick(self, rows, budget):
        return select(self.session,rows,range(len(rows)),[0,4],0,budget)[0]

    def test_switch_only_when_affordable_and_strictly_better(self):
        rows = [["a" if i else "b","x","x","x",str(i)] for i in range(5)]
        self.assertEqual(self.pick(rows,2),["read","p0"])
        self.assertEqual(self.pick(rows,3),["switch","p4"])
        self.assertEqual(self.pick(rows[:4],3),["read","p0"])

    def test_no_evidence_vs_no_budget(self):
        rows = [["x"]*4+[str(i)] for i in range(3)]
        self.assertEqual(self.pick(rows,2),"budget")
        self.assertEqual(self.pick(rows,3),["switch","p4"])
        self.assertEqual(self.pick([rows[0]]*3,3),"ambiguous")

    def test_replay(self):
        result = audit()
        self.assertEqual(result,read_json(OUT/"report.json"))
        self.assertTrue(all(g>=0 for g in result["gap"].values()))
        self.assertGreater(result["budgets"]["6"]["si"]["switches"],0)
        self.assertGreater(result["byScenario"]["10"]["restricted.si"]["ambiguous"],0)
