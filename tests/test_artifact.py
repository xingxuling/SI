import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from experiments.artifact.bench import FILE,OUT,inputs,setup,timed,MODES
from experiments.artifact.bundle import generate,load,Backend
from experiments.artifact.failures import CASES
from experiments.artifact.resume import restore
from experiments.first_rank.selector import measure
from experiments.rankcache.advance import advance
from si.bridge import read_json,write_json,sha
from rl.wire import Rejected


class Artifact(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.digest = read_json(OUT/"generation.json")["digest"]
        cls.compiled,cls.policy,_ = setup()
        cls.loaded,_,_ = load(FILE,cls.digest)

    def test_no_compile_on_hit(self):
        args = list(inputs())[4][1]
        ref = timed("a19",self.compiled,args)
        with patch.object(Backend,"compile",side_effect=AssertionError("compiled on hit")):
            env,policy,info = load(FILE,self.digest)
            actual = timed("a19",env,args)
        self.assertEqual(info["route"],"direct")
        self.assertEqual(policy,self.policy)
        self.assertEqual(env[2:],self.compiled[2:])
        self.assertEqual((actual["result"],actual["cost"]),(ref["result"],ref["cost"]))

    def test_build_is_reproducible(self):
        with TemporaryDirectory() as temp:
            path = Path(temp)/"rules.json"
            data = generate(path)
            self.assertEqual(data["digest"],self.digest)
            self.assertEqual(path.read_bytes(),FILE.read_bytes())

    def test_reject_file_modified_after_pin(self):
        with TemporaryDirectory() as temp:
            path = Path(temp)/"changed.json"
            bundle = read_json(FILE)
            bundle["rank"]["order"][1][0] = "smaller"
            write_json(path,bundle)
            before = sha(path)
            env,policy,info = load(path,self.digest)
            self.assertEqual(info["route"],"fallback")
            self.assertEqual(info["reason"],"digest")
            self.assertEqual(policy,self.policy)
            self.assertEqual(env[2:],self.compiled[2:])
            self.assertEqual(sha(path),before)

    def test_dependency_change(self):
        with patch("experiments.artifact.bundle.dependencies",return_value={"different":"revision"}):
            env,policy,info = load(FILE,self.digest)
        self.assertEqual(info["reason"],"dependencies")
        self.assertEqual(info["route"],"fallback")
        self.assertEqual(env[2:],self.compiled[2:])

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
        with patch("experiments.artifact.resume.load",side_effect=AssertionError("checkpoint accepted")):
            with self.assertRaises(Rejected):
                restore(OUT/"saved1.json","0"*64,47,FILE,self.digest)

    def test_session_charges(self):
        report = read_json(OUT/"report.json")
        for mode in MODES:
            totals = report["sessions"][mode]
            generation = report["generation"]["elapsed"] if mode=="a20" else 0
            self.assertGreater(totals["short"]["totalNs"],totals["cold"]["totalNs"])
            for scope in ("cold","short"):
                row = totals[scope]
                self.assertEqual(row["count"],100)
                self.assertEqual(row["totalNs"]+generation,row["withGeneration"]["totalNs"])
            warm = report["warm"][mode]
            self.assertEqual(warm["withGenerationNs"],warm["withSetupNs"]+generation)
            self.assertEqual(warm["totalNs"],sum(warm["phaseNs"].values()))
            self.assertEqual(warm["samples"],6*report["work"]["states"])
