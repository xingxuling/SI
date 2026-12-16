import unittest
from experiments.adaptive.runner import OUT, read_json, Session, linked
from experiments.adaptive.replay import audit


class Adaptive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.session = Session()
        cls.session.adopt(read_json(OUT/"image.json"))

    def choose(self, masks):
        return self.session.run([linked(["a", "b"]), linked([linked(row) for row in masks])])["value"]

    def test_priority_and_tie(self):
        self.assertEqual(self.choose([["a", "b"], ["b"]]), ["ask", "b"])
        self.assertEqual(self.choose([["b"], ["a"]]), ["ask", "a"])

    def test_missing_evidence(self):
        self.assertEqual(self.choose([["unavailable"]]), "ambiguous")
        self.assertEqual(self.choose([]), "accept")

    def test_replay_and_blind_spot(self):
        report = audit()
        self.assertEqual(report, read_json(OUT/"report.json"))
        i, changed, _, result = report["firstFalseAccept"]
        self.assertEqual(result["value"], i)
        self.assertNotIn(changed, [event[0] for event in result["events"]])
        self.assertEqual(report["shifts"]["falseAccept"], 261)
