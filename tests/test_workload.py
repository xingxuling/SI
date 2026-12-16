import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from experiments.workload.selector import ENGINES,learn,launch,route,resume,old
from experiments.workload.replay import inventory,inputs,OUT,read_json,root
from experiments.workload.resume import restore
from si.bridge import write_json
from rl.wire import Rejected


class Workload(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policy = learn()
        cls.sessions = {k:old.planner(m) for k,m in ENGINES.items()}

    def test_same_pool_and_budget_different_selectors(self):
        # A singleton-only split versus a split with a two-model unresolved group.
        labels = []
        for first in ([0,1,2],[0,0,1]):
            lines = [[v,0] for v in first]
            args = lines,[0,1,2],0,[0,1],2
            label,start,structure,_,_ = launch(self.sessions,self.policy,args)
            self.assertEqual(inventory(args),structure)
            self.assertEqual(start["decision"][0],0)
            labels.append(label)
        self.assertEqual(labels,["full","batch"])

    def test_duplicate_profiles_preserve_branches(self):
        lines = [[v]*4 for v in [0,0,1,1]]
        args = lines,list(range(4)),0,list(range(4)),3
        label,start,structure,_,_ = launch(self.sessions,self.policy,args)
        self.assertEqual(structure,dict(requests=8,distinct=1,partitions=24))
        self.assertEqual(len(start["jobs"]),8)
        self.assertEqual(label,"batch")
        full = ENGINES["full"].begin(self.sessions["full"],*args)
        self.assertEqual(start["jobs"],full["jobs"])
        self.assertEqual(start["decision"],full["decision"])

    def test_inventory_and_same_context_different_structures(self):
        by_size = {}
        for _,args in inputs():
            n = inventory(args)["requests"]
            by_size.setdefault((len(args[1]),args[-1]),set()).add(route(self.policy,n))
        self.assertTrue(any(len(labels)==2 for labels in by_size.values()))

    def test_each_step_and_persisted_resume(self):
        saved = {n:read_json(OUT/f"saved{n}.json") for n in (1,8)}
        finals = {n:read_json(OUT/f"resumed{n}.json") for n in (1,8)}
        self.assertTrue(saved[1])
        self.assertTrue(saved[8].keys()<=saved[1].keys())
        for key,snap in saved[1].items():
            ctx = snap["context"]
            args = tuple(ctx[k] for k in ("lines","pool","cur","free","left"))
            label,state,_,_,_ = launch(self.sessions,self.policy,args)
            refs = {k:m.begin(self.sessions[k],*args) for k,m in ENGINES.items()}
            for i in range(49):
                for ref in refs.values():
                    for field in ("jobs","actions","partitions","history","decision"):
                        self.assertEqual(state[field],ref[field],(key,i,field))
                if i in saved and key in saved[i]:
                    self.assertEqual(state,saved[i][key])
                if i==48 or state["decision"][3] is None:
                    break
                state = resume(self.sessions,self.policy,state,key,1)
                refs = {k:m.advance(self.sessions[k],refs[k],1,key) for k,m in ENGINES.items()}
            for n in saved:
                if key in saved[n]:
                    self.assertEqual(state,finals[n][key])

    def test_corrupted_snapshot_refused(self):
        saved = read_json(OUT/"saved1.json")
        key = next(iter(saved))
        bad = deepcopy(saved)
        bad[key]["context"]["left"] = -1
        with self.assertRaises(Rejected):
            resume(self.sessions,self.policy,bad[key],key,1)
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"bad.json"
            write_json(path,bad)
            with self.assertRaisesRegex(Rejected,"digest"):
                restore(path,root("a15-bundle",saved),47)
