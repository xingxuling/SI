import unittest
from unittest.mock import patch
from experiments.bound import backend
from experiments.bound.backend import load
from experiments.bound.bench import FILE, OUT, PLAN, inputs, timed, baseline
from experiments.bound.failures import CASES
from experiments.bound.resume import restore
from experiments.first_rank.selector import measure
from experiments.rankcache.advance import advance
from si.bridge import read_json, BytecodeLoader
from rl.wire import Rejected


class Bound(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.digest = PLAN["artifact"]
        cls.compiled, _, _ = baseline(FILE, cls.digest)
        cls.loaded, _, _ = load(FILE, cls.digest)

    def test_demand_only_once(self):
        cases = list(inputs())[:20]
        references = [timed("a19", self.compiled, args) for _,args in cases]
        with patch.object(BytecodeLoader, "__init__", side_effect=AssertionError("unexpected generator")), \
             patch.object(backend.lazy, "execution_policy", wraps=backend.lazy.execution_policy) as build:
            env, _, info = load(FILE, self.digest)
            self.assertEqual(info["route"], "bound")
            self.assertIs(env[0].backend, env[1].backend)
            timed("a19", env, cases[0][1])
            build.assert_not_called()
            for (_, args), ref in zip(cases,references,strict=True):
                got = timed("a19", env, args)
                self.assertEqual((got["result"],got["cost"]), (ref["result"],ref["cost"]))
            build.assert_called_once()

    def test_failed_verifier_is_not_published(self):
        env, _, _ = load(FILE, self.digest)
        with patch.object(backend.lazy.Verifier, "verify", side_effect=Rejected("BAD", "test")):
            with self.assertRaises(Rejected):
                for _,args in inputs():
                    timed("a19",env,args)
        self.assertIsNone(env[0].backend.policy)

    def test_changed_after_load(self):
        env, _, _ = load(FILE,self.digest)
        with patch.object(backend.lazy,"RL",OUT):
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
        with patch("experiments.bound.resume.load",side_effect=AssertionError("checkpoint accepted")):
            with self.assertRaises(Rejected):
                restore(OUT/"saved1.json","0"*64,47,FILE,self.digest)

    def test_bind_once_per_image(self):
        env, _, _ = load(FILE,self.digest)
        cases = list(inputs())
        with patch.object(backend.Program,"load",wraps=backend.Program.load) as parse:
            timed("a19",env,cases[0][1])
            parse.assert_not_called()
            for _,args in cases:
                timed("a19",env,args)
                if all(x.bind_ns for x in env[:2]):
                    break
            self.assertEqual(parse.call_count,2)
            self.assertTrue(all(x._image is None for x in env[:2]))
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
        env[0]._image["programRoot"] = "0"*64
        with self.assertRaises(Rejected):
            env[0].run(["nil"],"floors")
        self.assertEqual(env[0].bind_ns,0)
        self.assertNotIn("run",vars(env[0]))
