import unittest

from experiments.transfer.replay import audit
from experiments.transfer.runner import OUT, PLAN, Session, evaluate, items, linked, read_json


class Transfer(unittest.TestCase):
    def test_same_generator_as_a4(self):
        report = audit()
        self.assertEqual(report,read_json(OUT/"report.json"))
        self.assertEqual(report["generator"], read_json(OUT.parent/"a4/report.json")["generator"])
        self.assertEqual(report["changedPaths"],162)
        self.assertEqual(report["budgets"]["3"]["child"],report["budgets"]["3"]["late"])

    def test_contradiction_and_ties(self):
        session = Session()
        session.adopt(read_json(OUT/"child.json"))
        rows = linked([["prediction", "m0", "1/2"],["prediction", "m1", "1/2"]])
        self.assertEqual(items(session.run(["0",rows],"survivors")["value"]),[])
        self.assertEqual(items(session.run(["1/2",rows],"survivors")["value"]),["m0","m1"])

    def test_reexecute_and_rollback(self):
        s = Session()
        parent = s.adopt(read_json(OUT/"parent.json"))
        s.adopt(read_json(OUT/"child.json"))
        tapes = read_json(OUT/"tapes.json")
        key, = [k for k in PLAN["keys"] if s.run([k],"revisit")["value"]=="measure"]
        child = evaluate(s,tapes,["child"],key)
        self.assertEqual(child,read_json(OUT/"trials.json")[::3])
        for wave,i,_,events in child:
            if wave=="symmetric":
                self.assertEqual(len(events),12)
                self.assertGreater(len(events[-1][2]),1)
                self.assertIn(i,events[-1][2])
        self.assertEqual(s.rollback(),parent)
        self.assertEqual(evaluate(s,tapes,["parent"]),read_json(OUT/"before.json"))
