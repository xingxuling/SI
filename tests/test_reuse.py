import unittest
from copy import deepcopy
from tempfile import TemporaryDirectory
from pathlib import Path
from si.bridge import read_json,write_json,root
from rl.wire import Rejected
from experiments.reuse import deep
from experiments.reuse.selector import measure,compile_table,old,batch,OUT
from experiments.reuse.resume import restore
from experiments.reuse.runner import MODES


class Reuse(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.table,_ = compile_table()
        cls.s = old.planner(batch)
        cls.d = old.planner(deep)

    def test_signature_preserves_multiplicity(self):
        self.assertEqual(deep.signature([(2,1),(3,),(1,2)]),deep.signature([(3,),(1,2)]))
        self.assertNotEqual(deep.signature([(1,1,2)]),deep.signature([(1,3)]))
        self.assertNotEqual(deep.signature([(1,11)]),deep.signature([(1,1,1)]))

    def test_equal_children_count_twice(self):
        # Action zero splits into two pairs; action one resolves each pair.
        lines = [[0,0],[0,1],[1,0],[1,1]]
        state = dict(memo={},reuse=dict(prior=0,local=0,miss=0,duplicates=0))
        args = lines,range(4),0,(0,1),2
        for _ in range(2):
            score,_,work = deep.evaluate(self.d,state,*args)
            self.assertEqual((score,work),(4,4))
        self.assertEqual(state["reuse"],dict(prior=2,local=1,miss=1,duplicates=2))

    def test_every_expansion_and_no_mutation(self):
        saves = {n:read_json(OUT/f"saved{n}.json") for n in (1,8)}
        finals = {n:read_json(OUT/f"resumed{n}.json") for n in saves}
        self.assertTrue(saves[1])
        for key,snap in saves[1].items():
            c = snap["context"]
            args = tuple(c[k] for k in ("lines","pool","cur","free","left"))
            states = {m:measure(m,self.s,self.d,self.table,args)[3] for m in MODES}
            for i in range(49):
                ref = states["a16"]
                for state in states.values():
                    for field in ("jobs","decision","history","partitions","rows","actions","context"):
                        self.assertEqual(ref[field],state[field],(key,i,field))
                    self.assertEqual(len(state["history"]),i)
                if i in saves and key in saves[i]:
                    self.assertEqual(states["reuse"],saves[i][key])
                if i==48 or ref["decision"][3] is None:
                    break
                states["a16"] = batch.advance(self.s,ref,1,key)
                for mode,evaluator in (("copy",None),("reuse",self.d)):
                    prior = states[mode]
                    clone = deepcopy(prior)
                    states[mode] = deep.advance(self.s,evaluator,prior,1,key)
                    self.assertEqual(prior,clone)
            for n in saves:
                if key in saves[n]:
                    self.assertEqual(states["reuse"],finals[n][key])

    def test_resume_integrity(self):
        saved = read_json(OUT/"saved1.json")
        key = next(iter(saved))
        snap = saved[key]
        self.assertEqual(deep.advance(self.s,self.d,snap,0,key),snap)
        for field in ("deepImage","image","contextRoot"):
            with self.assertRaises(Rejected):
                deep.advance(self.s,self.d,dict(snap,**{field:"bad"}),1,key)
        for invalid in (-1,True,0.5):
            with self.assertRaises(Rejected):
                deep.advance(self.s,self.d,snap,invalid,key)
        with TemporaryDirectory() as folder:
            path = Path(folder)/"broken.json"
            write_json(path,{key:dict(snap,memo={"1":0})})
            with self.assertRaises(Rejected):
                restore(path,root("a17-bundle",{key:snap}),1)

    def test_accounting(self):
        data = read_json(OUT/"report.json")
        self.assertEqual(data["fuel"]["copy"],data["fuel"]["a16"])
        self.assertGreater(data["reuse"]["prior"],0)
        self.assertGreater(data["reuse"]["local"],0)
        for metrics in data["metrics"].values():
            self.assertEqual(metrics["totalNs"],sum(metrics["phaseNs"].values()))
            self.assertEqual(metrics["samples"],6*data["states"])
