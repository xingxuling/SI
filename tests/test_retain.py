import unittest
from unittest.mock import patch
from experiments.retain import backend
from experiments.retain.backend import load
from experiments.retain.bench import FILE, OUT, PLAN, inputs, timed, baseline
from experiments.retain.failures import CASES
from experiments.retain.resume import restore
from experiments.first_rank.selector import measure
from experiments.rankcache.advance import advance
from si.bridge import read_json, BytecodeLoader
from rl.wire import Rejected


class Retention(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.digest = PLAN["artifact"]
        cls.compiled, _, _ = baseline(FILE, cls.digest)
        cls.loaded, _, _ = load(FILE, cls.digest)

    def test_demand_only_once(self):
        cases = list(inputs())[:20]
        references = [timed("a19", self.compiled, args) for _,args in cases]
        with patch.object(BytecodeLoader, "__init__", side_effect=AssertionError("unexpected generator")), \
             patch.object(backend.tail.bound.lazy, "execution_policy", wraps=backend.tail.bound.lazy.execution_policy) as build:
            env, _, info = load(FILE, self.digest)
            self.assertEqual(info["route"], "retain")
            self.assertIs(env[0].backend, env[1].backend)
            timed("a19", env, next(args for _,args in inputs() if args[-1]==0))
            build.assert_not_called()
            for (_, args), ref in zip(cases,references,strict=True):
                got = timed("a19", env, args)
                self.assertEqual((got["result"],got["cost"]), (ref["result"],ref["cost"]))
            build.assert_called_once()

    def test_failed_verifier_is_not_published(self):
        env, _, _ = load(FILE, self.digest)
        with patch.object(backend.tail.bound.lazy.Verifier, "verify", side_effect=Rejected("BAD", "test")):
            with self.assertRaises(Rejected):
                for _,args in inputs():
                    timed("a19",env,args)
        self.assertIsNone(env[0].backend.policy)

    def test_changed_after_load(self):
        env, _, _ = load(FILE,self.digest)
        with patch.object(backend.tail.bound.lazy,"RL",OUT):
            with self.assertRaises(FileNotFoundError):
                for _,args in inputs():
                    timed("a19",env,args)
        self.assertIsNone(env[0].backend.policy)

    def test_full_cost(self):
        report = read_json(OUT/"report.json")
        for m,w in report["warm"].items():
            setup = sum(t[m]["elapsed"]+t[m]["firstUse"]+sum(t[m]["bindings"]) for t in report["setupNs"])
            self.assertEqual(w["totalNs"]+setup,w["withSetup"]["totalNs"])
            self.assertEqual(w["samples"],report["work"]["states"]*10)
            self.assertEqual(report["sessions"][m]["cold"]["count"],100)

    def test_no_bypass_of_rl_validation(self):
        with patch("si.bridge.baseline",side_effect=Rejected("SI_RL_BASELINE","Bad runtime")):
            with self.assertRaises(Rejected):
                load(FILE,self.digest)

    def test_failure_archive(self):
        evidence = read_json(OUT/"failures.json")
        self.assertEqual(set(CASES),set(evidence["cases"]))
        for name,case in evidence["cases"].items():
            self.assertEqual(case["setup"]["reason"],CASES[name])
            self.assertEqual(case["key"],evidence["direct"]["key"])

    def test_each_step_and_resume(self):
        saves = {n:read_json(OUT/f"saved{n}.json") for n in (1,8)}
        finals = {n:read_json(OUT/f"resumed{n}.json") for n in saves}
        self.assertTrue(saves[1])
        for key,snap in saves[1].items():
            ctx = snap["context"]
            args = tuple(ctx[k] for k in ("lines","pool","cur","free","left"))
            envs = [self.compiled,self.loaded]
            states = [measure("a19",*env,args)[3] for env in envs]
            for i in range(49):
                self.assertEqual(states[0],states[1])
                self.assertEqual(len(states[0]["history"]),i)
                if i in saves and key in saves[i]:
                    self.assertEqual(states[1],saves[i][key])
                if i==48 or states[0]["decision"][3] is None:
                    break
                states = [advance(s,e,rank,state,1,key) for (s,e,_,rank),state in zip(envs,states)]
            for n in saves:
                if key in saves[n]:
                    self.assertEqual(states[1],finals[n][key])

    def test_bad_snapshot_rejected_before_load(self):
        with patch("experiments.retain.resume.load",side_effect=AssertionError("checkpoint accepted")):
            with self.assertRaises(Rejected):
                restore(OUT/"saved1.json","0"*64,47,FILE,self.digest)

    def test_bind_once_per_image(self):
        env, _, _ = load(FILE,self.digest)
        cases = list(inputs())
        with patch.object(backend.tail.bound.Program,"load",wraps=backend.tail.bound.Program.load) as parse:
            timed("a19",env,next(args for _,args in cases if args[-1]==0))
            parse.assert_not_called()
            for _,args in cases:
                timed("a19",env,args)
                if all(x.bind_ns for x in env[:2]):
                    break
            self.assertEqual(parse.call_count,2)
            self.assertTrue(all(x.inner._image is None for x in env[:2]))
            timed("a19",env,args)
            self.assertEqual(parse.call_count,2)

    def test_dynamic_guards_and_fresh_fuel(self):
        env, _, _ = load(FILE,self.digest)
        for executor in (self.compiled[0],env[0]):
            valid = executor.run(["nil"],"floors")
            for args,entry,budget in [(["nil"],"floors",0),([], "floors",1000),
                                      (["nil"],"unknown",1000),([object()],"floors",1000),
                                      (["nil"],"floors",-1)]:
                with self.assertRaises(Rejected) as error:
                    executor.run(args,entry,budget)
                if executor is self.compiled[0]:
                    continue
                with self.assertRaises(Rejected) as ref:
                    self.compiled[0].run(args,entry,budget)
                self.assertEqual(ref.exception.code,error.exception.code)
            self.assertEqual(valid,executor.run(["nil"],"floors",valid["primitiveFuel"]))

    def test_bad_program_is_not_bound(self):
        env, _, _ = load(FILE,self.digest)
        env[0].inner._image["programRoot"] = "0"*64
        with self.assertRaises(Rejected):
            env[0].run(["nil"],"floors")
        self.assertEqual(env[0].bind_ns,0)
        self.assertNotIn("run",vars(env[0].inner))

    def test_private_outputs_and_charges(self):
        (s,e,*_),_,_ = load(FILE,self.digest)
        args = [["cons","nil","nil"]]
        ref = self.compiled[0].run(args,"floors")
        result = s.run(args,"floors")
        self.assertEqual(result,ref)
        result["value"].clear()
        self.assertEqual(s.run(args,"floors",ref["primitiveFuel"]),ref)
        self.assertEqual((s.hits,s.misses,s.counts["floors"]),(1,1,2))
        self.assertFalse(e.cache)
        with self.assertRaises(Rejected):
            s.run(args,"floors",ref["primitiveFuel"]-1)
        self.assertEqual(s.hits,1)
        self.assertFalse(load(FILE,self.digest)[0][0].cache)

    def test_eviction_and_invalid_data(self):
        (s,*_),_,_ = load(FILE,self.digest)
        s.capacity = 1
        first = s.run(["nil"],"floors")
        s.run([["cons","nil","nil"]],"floors")
        self.assertEqual(s.run(["nil"],"floors"),first)
        self.assertEqual((s.hits,s.misses,len(s.cache)),(0,3,1))
        with self.assertRaises(Rejected):
            s.run([("cons","nil","nil")],"floors")
        self.assertEqual(len(s.cache),1)

    def test_cold_memo_and_complex_coverage(self):
        from experiments.retain.bench import select
        report = read_json(OUT/"report.json")
        self.assertEqual(select(),read_json(OUT/"indices.json"))
        for w in report["warm"].values():
            self.assertEqual(w["novel"]["count"],670)
            self.assertEqual(w["repeat"]["count"],670)
        self.assertTrue(all(x["misses"] for x in report["cache"][0]["a24"]))

    def test_all_prices(self):
        expected = [max(0,2*f+h-b) for f in range(13) for h in range(4) for b in range(8)]
        self.assertEqual(backend.prices(),expected)

    def test_bad_price_table_keeps_a23(self):
        with patch.object(backend,"TABLE",FILE):
            env,_,info = load(FILE,self.digest)
        self.assertEqual(info["route"],"memo")
        self.assertEqual(env[0].run(["nil"],"floors"),self.compiled[0].run(["nil"],"floors"))

    def test_retention_pressure(self):
        (s,*_),_,_ = load(FILE,self.digest)
        s.capacity = 1
        costly = [["cons","nil","nil"]]
        s.run(costly,"floors")
        s.run(costly,"floors")
        s.run(["nil"],"floors")
        self.assertEqual(s.skips,1)
        self.assertEqual(s.hits,1)
        self.assertEqual(s.used,sum(v[1] for v in s.cache.values()))
        self.assertGreater(s.priority(100,2,256),s.priority(100,0,256))
        self.assertGreater(s.priority(100,0,256),s.priority(100,0,4096))
        s.clear()
        s.budget = 1
        s.run(costly,"floors")
        self.assertFalse(s.cache)
        self.assertEqual(s.used,0)
