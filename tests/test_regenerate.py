import unittest
from experiments.regenerate.learn import A3, OUT, generate, read_json
from experiments.regenerate.replay import audit
from si.core import Session


class Regenerate(unittest.TestCase):
    def test_counterfactual_training_changes_rule_and_rollback(self):
        session = Session()
        keys = read_json(OUT/"seal.json")["ties"]
        child = generate(session, [[0,"full-open"],[1,"empty-empty"],[2,"full-open"]], keys)
        self.assertNotEqual(child["imageRoot"], read_json(OUT/"child.json")["imageRoot"])
        self.assertEqual(session.run(["empty-empty"],"revisit")["value"], "skip")
        self.assertEqual(session.run(["full-open"],"revisit")["value"], "measure")
        self.assertEqual(session.rollback(),read_json(A3/"image.json"))
        self.assertNotIn("recheck",session.calls)

    def test_tie_order(self):
        session = Session()
        generate(session, [[0,"full-full"],[1,"empty-open"]], read_json(OUT/"seal.json")["ties"])
        self.assertEqual(session.run(["empty-open"],"revisit")["value"], "measure")

    def test_matched_control_and_archive(self):
        report = audit()
        self.assertEqual(report,read_json(OUT/"report.json"))
        self.assertEqual(report["pairedFaultsAt21"],dict(childOnlyDetected=81,controlOnlyDetected=81,same=2358))
        for mode,groups in report["budgets"]["21"].items():
            self.assertEqual(groups["known"]["measurements"]+groups["fault"].get("false_accept",0),2520,mode)
