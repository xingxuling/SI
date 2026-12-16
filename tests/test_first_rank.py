import unittest
from copy import deepcopy
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from experiments.first_rank.bench import inputs,setup,cold_indices,MODES
from experiments.first_rank.selector import first,measure,OUT,batch
from experiments.rankcache.advance import advance
from experiments.rankcache.resume import restore
from si.bridge import read_json,write_json,root
from rl.wire import Rejected


class FirstRank(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env,cls.receipt,_ = setup()
        cls.policy = cls.env[-1]

    def compare_initial(self,actions,jobs,stop="ambiguous"):
        base = dict(actions=actions,jobs=jobs,history=[],stop=stop,fuel=0,
                    context=dict(pool=list(range(54))))
        a,b = deepcopy(base),deepcopy(base)
        batch.assess(self.env[0],a)
        first(self.policy,b)
        self.assertEqual(a["decision"],b["decision"])
        self.assertEqual(a.get("leader"),b.get("leader"))
        self.assertEqual(b["comparisons"]["swaps"],0)
        self.assertEqual(b["comparisons"]["cold"],2*max(0,len(actions)-1))
        return b

    def test_empty_zero_and_abstain(self):
        for stop in ("budget","ambiguous"):
            self.assertEqual(self.compare_initial([],[],stop)["decision"][0],stop)
        self.assertEqual(self.compare_initial([[0,0,0,[]]],[])["decision"][0],"abstain")
        out = self.compare_initial([[0,0,0,[0]]],[[0,[0,1],3,0,None]])
        self.assertEqual(out["decision"],["pending",0,0,0])

    def test_stable_ties_and_leader_clipping(self):
        self.assertEqual(self.compare_initial([[9,1,1,[]],[2,1,1,[]]],[])["decision"][0],9)
        self.assertEqual(self.compare_initial([[9,0,2,[]],[2,1,2,[]]],[])["decision"][0],2)
        jobs = [[7,[0,1,2,3],3,0,None],[3,[0,1],2,0,None],[3,[2,3],2,0,None]]
        state = self.compare_initial([[7,2,2,[0]],[3,0,0,[1,2]]],jobs)
        self.assertEqual(state["decision"],[7,2,3,1])

    def test_reference_for_odd_and_even_trees(self):
        rand = Random(19)
        for width in range(1,13):
            actions,jobs = [],[]
            for p in rand.sample(range(12),width):
                hits = rand.randrange(4)
                ids = []
                for _ in range(rand.randrange(3)):
                    ids.append(len(jobs))
                    jobs.append([p,[0,1,2],2,rand.randrange(3),None])
                actions.append([p,hits,hits,ids])
            self.compare_initial(actions,jobs)
        self.assertEqual(self.compare_initial([[0,54,54,[]],[1,0,0,[]]],[])["decision"][1],54)
        with self.assertRaises(Rejected):
            first(self.policy,dict(context=dict(pool=list(range(55)))))

    def test_step_budget_and_resume(self):
        saved = {n:read_json(OUT/f"saved{n}.json") for n in (1,8)}
        finals = {n:read_json(OUT/f"resumed{n}.json") for n in saved}
        self.assertTrue(saved[1])
        s,deep,_,policy = self.env
        for key,snap in saved[1].items():
            ctx = snap["context"]
            args = tuple(ctx[k] for k in ("lines","pool","cur","free","left"))
            states = {m:measure(m,*self.env,args)[3] for m in MODES}
            for i in range(49):
                a,b = states["a18"],states["a19"]
                for k in ("history","decision","context","jobs","actions","memo","reuse","leader","partitions"):
                    self.assertEqual(a[k],b[k],(key,i,k))
                self.assertEqual(len(b["history"]),i)
                if i in saved and key in saved[i]:
                    self.assertEqual(b,saved[i][key])
                if i==48 or b["decision"][3] is None:
                    break
                for m,state in states.items():
                    before = deepcopy(state)
                    states[m] = advance(s,deep,policy,state,1,key)
                    self.assertEqual(before,state)
            for n in saved:
                if key in saved[n]:
                    self.assertEqual(states["a19"],finals[n][key])

    def test_cache_mismatch_rejected(self):
        saved = read_json(OUT/"saved1.json")
        key = next(iter(saved))
        state = saved[key]
        s,deep,_,policy = self.env
        with self.assertRaises(Rejected):
            advance(s,deep,policy,dict(state,rankImage="changed"),1,key)
        altered = deepcopy(saved)
        altered[key]["upper"] = None
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"broken.json"
            write_json(path,altered)
            with self.assertRaises(Rejected):
                restore(path,root("a18-bundle",saved),47)

    def test_setup_and_timer_accounting(self):
        report = read_json(OUT/"report.json")
        count = len(list(inputs()))
        self.assertEqual(len(set(cold_indices(count))),100)
        for m in MODES:
            cold,warm = report["cold"][m],report["metrics"][m]
            self.assertEqual(cold["count"],100)
            self.assertEqual(cold["totalNs"],sum(cold["setupNs"].values())+
                             sum(cold["phaseNs"].values())+cold["processAndIoNs"])
            self.assertEqual(cold["totalNs"],cold["first"]["totalNs"]+cold["second"]["totalNs"])
            self.assertEqual(warm["samples"],6*count)
            self.assertEqual(warm["totalNs"],sum(warm["phaseNs"].values()))
            self.assertEqual(warm["withSetupNs"],warm["totalNs"]+
                             sum(sum(w.values()) for w in report["setupNs"]))
