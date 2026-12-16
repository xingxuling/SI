import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from experiments.batch.runner import OUT, batch, full, planner, read_json, write_json, root
from experiments.batch.resume import restore
from rl.wire import Rejected


class Batch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fast = planner(batch)
        cls.ref = planner(full)
        cls.saved = read_json(OUT/"saved.json")

    def test_one_expansion_at_a_time(self):
        resumed = read_json(OUT/"resumed.json")
        for key,snap in self.saved.items():
            args = snap["context"]
            actual = batch.begin(self.fast,**args)
            expected = full.begin(self.ref,**args)
            for i in range(49):
                for field in ("decision","jobs","actions","history","partitions"):
                    self.assertEqual(actual[field],expected[field],(key,i,field))
                if i==8:
                    self.assertEqual(actual,snap)
                if i==48 or actual["decision"][3] is None:
                    break
                actual = batch.advance(self.fast,actual,1,key)
                expected = full.advance(self.ref,expected,1,key)
            self.assertEqual(actual,resumed[key])

    def test_ties_zero_bound_and_switch(self):
        for bases in ([0,0,0],[0,2,0],[1,0,0]):
            state = dict(actions=[[p,0,b,[p]] for p,b in enumerate(bases)],
                         jobs=[[p,list(range(n)),3,0,None] for p,n in enumerate([4,4,5])],
                         history=[],fuel=0)
            while True:
                ref = deepcopy(state)
                full.assess(self.ref,ref)
                batch.assess(self.fast,state)
                self.assertEqual(state["decision"],ref["decision"])
                a,v,p,i = state["decision"]
                if i is None:
                    break
                self.assertIsNone(state["jobs"][i][-1])
                exact = [3,1,0][p]
                state["jobs"][i][-1] = exact
                state["history"].append([a,v,p,i,exact])

    def test_reject_wrong_context_and_corrupt_rows(self):
        key = next(iter(self.saved))
        snap = deepcopy(self.saved[key])
        with self.assertRaises(Rejected):
            batch.advance(self.fast,snap,1,"wrong")
        self.assertEqual(batch.advance(self.fast,snap,0,key),snap)
        with TemporaryDirectory() as temp:
            path = Path(temp)/"bad.json"
            snap["rows"][0] = None
            write_json(path,{key:snap})
            with self.assertRaisesRegex(Rejected,"digest"):
                restore(path,root("a13-bundle",{key:self.saved[key]}),1)

    def test_batching_counts(self):
        report = read_json(OUT/"report.json")
        total = report["total"]
        self.assertLess(total["batch"]["calls"],total["full"]["calls"])
        self.assertLess(total["batch"]["calls"],total["delta"]["calls"])
        self.assertEqual(total["batch"]["entries"]["rerank"],total["full"]["entries"]["reassess"])
        self.assertEqual(report["resumed"],len(self.saved))
