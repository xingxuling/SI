import unittest
from copy import deepcopy
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch

from experiments.revalue.runner import Session, OUT, read_json, write_json, root, build
from experiments.revalue.selector import advance, choose
from experiments.revalue.resume import restore
from experiments.revalue.replay import audit
from rl.wire import Rejected


class Revalue(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = Session()
        build(cls.s)
        cls.saved = read_json(OUT/"saved.json")
        cls.key = next(iter(cls.saved))
        cls.state = cls.saved[cls.key]

    def test_resume_does_not_repeat_completed_work(self):
        original = deepcopy(self.state)
        with patch("experiments.revalue.selector.choose", wraps=choose) as compute:
            after = advance(self.s,self.state,1,self.key)
        self.assertEqual(compute.call_count,1)
        self.assertEqual(original,self.state)
        self.assertEqual(after["history"][:-1],original["history"])
        ids = [r[3] for r in after["history"]]
        self.assertEqual(len(ids),len(set(ids)))
        final = advance(self.s,after,39,self.key)
        self.assertEqual(final,read_json(OUT/"resumed.json")[self.key])
        self.assertEqual(advance(self.s,final,0,self.key),final)

    def test_reject_wrong_context_or_image(self):
        for field in ("image","contextRoot"):
            state = deepcopy(self.state)
            state[field] = "0"*64
            with self.assertRaises(Rejected):
                advance(self.s,state,1,self.key)
        state = deepcopy(self.state)
        state["context"]["left"] += 1
        with self.assertRaises(Rejected):
            advance(self.s,state,1,self.key)
        for bad in (-1,True,0.5):
            with self.assertRaises(Rejected):
                advance(self.s,self.state,bad,self.key)

    def test_corrupt_bundle_rejected_before_resume(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"tampered.json"
            bad = deepcopy(self.saved)
            bad[self.key]["history"][0][4] += 1
            write_json(path,bad)
            with self.assertRaisesRegex(Rejected,"digest"):
                restore(path,root("a11-bundle",self.saved),1)

    def test_independent_bounds_and_full_replay(self):
        report = audit()
        self.assertEqual(report,read_json(OUT/"report.json"))
        self.assertEqual(report["trials"],5184)
        self.assertGreater(report["work"]["live8"]["reallocations"],0)
        self.assertGreater(report["work"]["live48"]["pruned"],0)
        self.assertEqual(report["resume"]["cases"],len(self.saved))
        for rows in report["budgets"].values():
            self.assertLessEqual(rows["live48"]["unique"],rows["oracle"]["unique"])
