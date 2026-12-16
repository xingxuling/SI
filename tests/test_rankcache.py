import unittest
from copy import deepcopy
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from experiments.rankcache.runner import MODES,measure,OUT,old,deep,batch,advance,compile_table,compile_rank
from experiments.rankcache.rank import tournament,assess
from experiments.rankcache.resume import restore
from si.bridge import read_json,write_json,root
from rl.wire import Rejected


class RankCache(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policy,_ = compile_rank()
        cls.table,_ = compile_table()
        cls.s,cls.d = old.planner(batch),old.planner(deep)

    def test_deterministic_ties_and_invalidation(self):
        cache = [None]*3
        counts = dict(hits=0,cold=0,invalid=0)
        def pick(rows):
            return tournament(self.policy,rows,cache,counts)[0]
        rows = [[7,5,2],[3,5,2],[2,4,2],[8,3,1]]
        self.assertEqual(pick(rows),7)
        self.assertEqual(pick(deepcopy(rows)),7)
        self.assertEqual(counts,dict(hits=3,cold=3,invalid=0))
        rows[3] = [8,4,1]  # loser changed but parent can still reuse
        self.assertEqual(pick(rows),7)
        self.assertEqual(counts,dict(hits=5,cold=3,invalid=1))
        rows[3] = [8,5,3]  # secondary key beats old winner
        self.assertEqual(pick(rows),8)
        self.assertEqual(counts["invalid"],3)
        rows[3] = [9,5,3]  # equal score, different identity
        self.assertEqual(pick(rows),9)
        self.assertEqual(counts["invalid"],5)

    def test_odd_width_and_changed_inputs(self):
        rand = Random(18)
        for width in range(1,13):
            cache = [None]*(width-1)
            counts = dict(hits=0,cold=0,invalid=0)
            rows = [[i,0,0] for i in range(width)]
            for _ in range(120):
                i = rand.randrange(width)
                rows[i] = [i,rand.randrange(55),rand.randrange(55)]
                self.assertEqual(tournament(self.policy,rows,cache,counts),
                                 max(rows,key=lambda x:x[1:]))

    def test_zero_bound_job_switch_and_changed_leader(self):
        state = dict(actions=[[0,0,0,[0,1]],[1,0,0,[2]]],
                     jobs=[[0,[0,1],2,0,None],[0,[2,3],2,0,None],[1,[0,3],2,0,None]],
                     comparisons=dict(hits=0,cold=0,invalid=0,swaps=0),leader=0,lower=[None],upper=[None])
        assess(self.policy,state)
        self.assertEqual(state["decision"],["pending",0,0,0])
        state["jobs"][0][-1] = 0
        assess(self.policy,state)
        self.assertEqual(state["decision"],["pending",0,0,1])
        state["jobs"][1][-1] = 1
        assess(self.policy,state)
        self.assertEqual(state["decision"],[0,1,1,2])
        state["jobs"][2][-1] = 2
        assess(self.policy,state)
        self.assertEqual(state["decision"],[1,2,None,None])
        self.assertEqual(state["comparisons"]["swaps"],1)

    def test_each_expansion_budget_and_snapshot(self):
        saves = {n:read_json(OUT/f"saved{n}.json") for n in (1,8)}
        finals = {n:read_json(OUT/f"resumed{n}.json") for n in saves}
        self.assertTrue(saves[1])
        for key,snap in saves[1].items():
            ctx = snap["context"]
            args = tuple(ctx[k] for k in ("lines","pool","cur","free","left"))
            states = {m:measure(m,self.s,self.d,self.table,self.policy,args)[3] for m in MODES}
            for i in range(49):
                ref = states["a17"]
                for state in states.values():
                    for k in ("decision","history","jobs","actions","leader","context","partitions","memo","reuse"):
                        self.assertEqual(ref[k],state[k],(i,k))
                    self.assertEqual(len(state["history"]),i)
                if i in saves and key in saves[i]:
                    self.assertEqual(states["cached"],saves[i][key])
                if i==48 or ref["decision"][3] is None:
                    break
                states["a17"] = deep.advance(self.s,self.d,ref,1,key)
                for m in ("fresh","cached"):
                    before = deepcopy(states[m])
                    after = advance(self.s,self.d,self.policy,states[m],1,key)
                    self.assertEqual(before,states[m])
                    states[m] = after
            for n in saves:
                if key in saves[n]:
                    self.assertEqual(states["cached"],finals[n][key])

    def test_snapshot_integrity(self):
        saved = read_json(OUT/"saved1.json")
        key = next(iter(saved))
        snap = saved[key]
        for field in ("rankImage","image","deepImage","contextRoot"):
            with self.assertRaises(Rejected):
                advance(self.s,self.d,self.policy,dict(snap,**{field:"bad"}),1,key)
        with TemporaryDirectory() as folder:
            path = Path(folder)/"corrupt.json"
            bad = deepcopy(saved)
            bad[key]["upper"][0] = None
            write_json(path,bad)
            with self.assertRaises(Rejected):
                restore(path,root("a18-bundle",saved),47)

    def test_accounting(self):
        report = read_json(OUT/"report.json")
        self.assertGreater(report["comparisons"]["hits"],0)
        self.assertGreater(report["comparisons"]["invalid"],0)
        for v in report["metrics"].values():
            self.assertEqual(v["totalNs"],sum(v["phaseNs"].values()))
            self.assertEqual(v["samples"],6*report["states"])
