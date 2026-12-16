import unittest
from unittest.mock import patch
from experiments.storage import backend, rules, resume
from experiments.storage.bench import FILE, OUT, PLAN, MODES, ROUTES, load
from experiments.storage.failures import CASES
from experiments.rankcache.advance import advance
from experiments.first_rank.selector import measure
from si.bridge import read_json
from rl.wire import Rejected


class Storage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.digest = PLAN["artifact"]
        cls.report = read_json(OUT/"report.json")

    def test_choices(self):
        table = backend.choices()
        self.assertEqual(len(table),30)
        for key,value in table.items():
            self.assertEqual(value,rules.expected(*key.split("/")))
        self.assertEqual(set(table.values()),{"raw","zip","evict","recompute"})

    def test_storage_and_pressure(self):
        env,_,_ = load(FILE,self.digest)
        s = env[0]
        s.capacity = 1
        result = dict(artifactRoot="root",primitiveFuel=400)
        s.store(b"a",dict(result,value="ok"))
        s.store(b"b",dict(result,value="x"*600,primitiveFuel=1))
        self.assertEqual((s.deferred,s.skips,len(s.cache)),(1,1,1))
        s.store(b"c",dict(result,value="x"*600,primitiveFuel=10000))
        self.assertEqual((s.raw_count,s.zip_count,s.evictions),(1,1,1))
        self.assertLessEqual(s.peak,s.budget)
        s.clear()
        s.budget = 1
        s.store(b"d",dict(result,value="ok"))
        self.assertFalse(s.cache)

    def test_lossless(self):
        s = load(FILE,self.digest)[0][0]
        for v in ("x","x"*1024,["x","中"*400],["x","\\n","[","]"]):
            key = s.key(backend.raw(v))
            self.assertEqual(s.unpack(key),backend.raw(v))

    def test_budget_and_output_isolation(self):
        args = [["cons","nil","nil"]]
        for m in MODES:
            env,_,info = load(FILE,self.digest,m)
            self.assertEqual(info["route"],ROUTES[m])
            s = env[0]
            ref = s.run(args,"floors")
            fuel = ref["primitiveFuel"]
            ref["value"].clear()
            with self.assertRaises(Rejected):
                s.run(args,"floors",fuel-1)
            self.assertEqual(s.run(args,"floors",fuel)["value"],["cons","z","nil"])
            self.assertEqual(s.counts["floors"],3)
            with self.assertRaises(Rejected):
                s.run([("cons","nil","nil")],"floors")

    def test_invalid_tables_and_base(self):
        with patch.object(backend,"FILE",FILE):
            self.assertEqual(load(FILE,self.digest)[2]["route"],"retain")
        with patch("experiments.retain.backend.TABLE",FILE):
            self.assertEqual(load(FILE,self.digest)[2]["route"],"memo")
        with patch("si.bridge.baseline",side_effect=Rejected("SI_RL_BASELINE","bad")):
            with self.assertRaises(Rejected):
                load(FILE,self.digest)
        self.assertEqual(set(CASES),set(self.report["failures"]))

    def test_stepwise(self):
        groups = {n:read_json(OUT/f"saved{n}.json") for n in (1,8)}
        finals = {n:read_json(OUT/f"resumed{n}.json") for n in groups}
        arms = [load(FILE,self.digest,m)[0] for m in ("a23","a24","a25")]
        for key,snap in groups[1].items():
            args = tuple(snap["context"][k] for k in ("lines","pool","cur","free","left"))
            states = [measure("a19",*env,args)[3] for env in arms]
            for i in range(49):
                self.assertEqual(states[0],states[1])
                self.assertEqual(states[0],states[2])
                if i in groups and key in groups[i]:
                    self.assertEqual(states[2],groups[i][key])
                if i==48 or states[0]["decision"][3] is None:
                    break
                states = [advance(s,e,rank,state,1,key) for (s,e,_,rank),state in zip(arms,states)]
            for n in groups:
                if key in finals[n]:
                    self.assertEqual(states[2],finals[n][key])

    def test_bad_checkpoint(self):
        with self.assertRaises(Rejected):
            resume.restore(OUT/"saved1.json","0"*64,47,FILE,self.digest)

    def test_accounting(self):
        for mode,arm in self.report["arms"].items():
            self.assertEqual(arm["repeat"]["count"],6*self.report["work"]["states"])
            self.assertEqual(len(arm["peaks"]),6)
            self.assertGreater(arm["total"]["totalNs"],arm["first"]["totalNs"]+arm["repeat"]["totalNs"])
            if mode!="a23":
                self.assertTrue(all(0<x["peak"]<=384*1024 for x in arm["cache"]))
        self.assertTrue(all(sum(x[k] for x in self.report["arms"]["a25"]["cache"])>0
                            for k in ("raw","zip","evict","deferred")))
