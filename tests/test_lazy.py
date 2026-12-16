import unittest
from unittest.mock import patch
from experiments.lazy import backend
from experiments.lazy.backend import load
from experiments.lazy.bench import FILE, OUT, PLAN, inputs, timed, eager
from experiments.lazy.failures import CASES
from experiments.lazy.resume import restore
from experiments.first_rank.selector import measure
from experiments.rankcache.advance import advance
from si.bridge import read_json, BytecodeLoader
from rl.wire import Rejected


class Lazy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.digest = PLAN["artifact"]
        cls.compiled, _, _ = eager(FILE, cls.digest)
        cls.loaded, _, _ = load(FILE, cls.digest)

    def test_demand_only_once(self):
        with patch.object(BytecodeLoader, "__init__", side_effect=AssertionError("unexpected generator")), \
             patch.object(backend, "execution_policy", wraps=backend.execution_policy) as build:
            env, _, info = load(FILE, self.digest)
            self.assertEqual(info["route"], "lazy")
            self.assertIs(env[0].backend, env[1].backend)
            cases = list(inputs())
            timed("a19", env, cases[0][1])
            build.assert_not_called()
            for _, args in cases[:20]:
                got = timed("a19", env, args)
                ref = timed("a19", self.compiled, args)
                self.assertEqual((got["result"],got["cost"]), (ref["result"],ref["cost"]))
            build.assert_called_once()

    def test_failed_verifier_is_not_published(self):
        env, _, _ = load(FILE, self.digest)
        with patch.object(backend.Verifier, "verify", side_effect=Rejected("BAD", "test")):
            with self.assertRaises(Rejected):
                for _,args in inputs():
                    timed("a19",env,args)
        self.assertIsNone(env[0].backend.policy)

    def test_changed_after_load(self):
        env, _, _ = load(FILE,self.digest)
        with patch.object(backend,"RL",OUT):
            with self.assertRaises(FileNotFoundError):
                for _,args in inputs():
                    timed("a19",env,args)
        self.assertIsNone(env[0].backend.policy)

    def test_full_cost(self):
        report = read_json(OUT/"report.json")
        for m,w in report["warm"].items():
            setup = sum(t[m]["elapsed"]+t[m].get("firstUse",0) for t in report["setupNs"])
            self.assertEqual(w["totalNs"]+setup,w["withSetup"]["totalNs"])
            self.assertEqual(w["samples"],report["work"]["states"]*6)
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
        with patch("experiments.lazy.resume.load",side_effect=AssertionError("checkpoint accepted")):
            with self.assertRaises(Rejected):
                restore(OUT/"saved1.json","0"*64,47,FILE,self.digest)
