import unittest
from copy import deepcopy
from tempfile import TemporaryDirectory
from pathlib import Path

from experiments.incremental.runner import Session, OUT, read_json, write_json, root, build
from experiments.incremental.selector import advance, assess, full
from experiments.incremental.resume import restore
from rl.wire import Rejected


class Incremental(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = Session()
        build(cls.s)

    def test_zero_floor_and_displaced_incumbent(self):
        # Simulate admissible observations, including equal gaps and a leader swap.
        for bases in ([0,0,0],[1,0,0],[0,2,0]):
            state = dict(actions=[[p,0,b,[p]] for p,b in enumerate(bases)],
                         jobs=[[p,list(range(n)),3,0,None] for p,n in enumerate([3,4,5])],
                         history=[],fuel=0)
            while True:
                ref = deepcopy(state)
                full.assess(self.s,ref)
                assess(self.s,state)
                self.assertEqual(state["decision"],ref["decision"])
                a,v,p,i = state["decision"]
                if i is None:
                    break
                self.assertIsNone(state["jobs"][i][-1])
                exact = [3,1,0][p]
                state["jobs"][i][-1] = exact
                state["history"].append([a,v,p,i,exact])

    def test_checkpoint_and_integrity(self):
        saved = read_json(OUT/"saved.json")
        key = next(iter(saved))
        state = deepcopy(saved[key])
        after = advance(self.s,state,1,key)
        self.assertEqual(state,saved[key])
        self.assertEqual(len(after["history"]),9)
        self.assertEqual(advance(self.s,after,39,key),read_json(OUT/"resumed.json")[key])
        with self.assertRaises(Rejected):
            advance(self.s,state,1,"wrong")
        with TemporaryDirectory() as folder:
            path = Path(folder)/"bad.json"
            state["tree"][1] = None
            write_json(path,{key:state})
            with self.assertRaisesRegex(Rejected,"digest"):
                restore(path,root("a12-bundle",{key:saved[key]}),1)

    def test_paired_results(self):
        report = read_json(OUT/"report.json")
        self.assertEqual(report["trials"],3888)
        for cap in ("8","48"):
            for rows in report["budgets"].values():
                self.assertEqual(rows["live"+cap],rows["delta"+cap])
            for field in ("partitions","expanded","states","leaderChanges"):
                self.assertEqual(report["work"]["live"+cap][field],report["work"]["delta"+cap][field])
