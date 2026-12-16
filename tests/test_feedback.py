import unittest
from unittest.mock import patch
from experiments.feedback import backend, rules, resume
from experiments.feedback.bench import FILE, OUT, PLAN, MODES, ROUTES, load
from experiments.feedback.failures import CASES
from experiments.rankcache.advance import advance
from experiments.first_rank.selector import measure
from si.bridge import read_json
from rl.wire import Rejected


class Feedback(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.digest = PLAN["artifact"]
        cls.report = read_json(OUT/"report.json")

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
            self.assertEqual(load(FILE,self.digest)[2]["route"],"compact")
        with patch("experiments.retain.backend.TABLE",FILE):
            self.assertEqual(load(FILE,self.digest)[2]["route"],"memo")
        with patch("si.bridge.baseline",side_effect=Rejected("SI_RL_BASELINE","bad")):
            with self.assertRaises(Rejected):
                load(FILE,self.digest)
        self.assertEqual(set(CASES),set(self.report["failures"]))

    def test_stepwise(self):
        groups = {n:read_json(OUT/f"saved{n}.json") for n in (1,8)}
        finals = {n:read_json(OUT/f"resumed{n}.json") for n in groups}
        arms = [load(FILE,self.digest,m)[0] for m in ("a24","a25","a26")]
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


    def test_update_table(self):
        table = backend.updates()
        self.assertEqual(len(table),15)
        for key,value in table.items():
            self.assertEqual(value,rules.expected(*key.split("/")))

    def test_causal_learning(self):
        for m in ("a26","frozen"):
            e = load(FILE,self.digest,m)[0][0]
            with patch.object(backend,"clock",side_effect=[0,10,2000010,2000020,2000030]):
                ref = e.run(["nil"],"floors")
            self.assertEqual(e.changes,0)
            with patch.object(backend,"clock",side_effect=[0,50000]):
                self.assertEqual(e.run(["nil"],"floors"),ref)
            self.assertEqual(e.events["windfall"],1)
            self.assertEqual(max(e.offsets),4 if m=="a26" else 0)
            with patch.object(backend,"clock",side_effect=[0,4000000]):
                self.assertEqual(e.run(["nil"],"floors"),ref)
            self.assertEqual(e.events["loss"],1)
            self.assertEqual(max(e.offsets),0)
            self.assertEqual(e.changes,2 if m=="a26" else 0)
            e.clear()
            self.assertEqual(e.used,backend.RESERVE)
            self.assertFalse(e.cache)
            self.assertEqual(e.states,["neutral"]*24)

    def test_never_reused_victim(self):
        e = load(FILE,self.digest)[0][0]
        e.capacity = 1
        e.run(["nil"],"floors")
        e.run([["cons","nil","nil"]],"floors")
        self.assertEqual(e.evictions,1)
        self.assertEqual(e.events["loss"],1)
        self.assertIn(-4,e.offsets)
        self.assertEqual(e.used,backend.RESERVE+sum(r[1] for r in e.cache.values()))
        e.clear()
        e.budget = backend.RESERVE
        e.run(["nil"],"floors")
        self.assertFalse(e.cache)

    def test_feedback_changes_admission(self):
        # Identical pressure. Only the learned price of the resident differs.
        for mode in ("a26","frozen"):
            e = load(FILE,self.digest,mode)[0][0]
            e.capacity = 1
            result = dict(value="nil",primitiveFuel=32,artifactRoot="test")
            e.admit_timed(b"first",result,1,backend.clock())
            group = e.cache[b"first"][6]
            e.learn(group,"windfall")
            e.admit_timed(b"second",dict(result,primitiveFuel=64),1,backend.clock())
            self.assertEqual(list(e.cache),[b"first"] if mode=="a26" else [b"second"])
            self.assertEqual(e.overrides,int(mode=="a26"))

    def test_accounting(self):
        for mode,arm in self.report["arms"].items():
            self.assertEqual(arm["repeat"]["count"],len(MODES)*self.report["work"]["states"])
            self.assertEqual(len(arm["peaks"]),len(MODES))
            self.assertGreater(arm["total"]["totalNs"],arm["first"]["totalNs"]+arm["repeat"]["totalNs"])
            for pair in arm["cache"]:
                self.assertTrue(all(0<x["peak"]<=384*1024 for x in pair))
                if mode=="a26":
                    self.assertGreater(sum(x["feedback"]["changes"] for x in pair),0)
                    self.assertGreater(sum(x["feedback"]["overrides"] for x in pair),0)
